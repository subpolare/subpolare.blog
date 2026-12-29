#!/usr/bin/env bash
# Run only on a disposable Linux Docker host. All keys exist inside the fixture.
set -euo pipefail

test "$(docker image inspect -f '{{.Config.User}}' ru-tunnel-ci)" = 1000:1000
docker run --rm --network none ru-tunnel-ci ssh -V
docker build -t ru-tunnel-fixture - <<'DOCKERFILE'
FROM ru-tunnel-ci
USER root
RUN apk add --no-cache openssh-server openssh-keygen python3
DOCKERFILE

network=$(docker network create --internal "tunnel-test-$$")
gateway=
client=
cleanup() {
    if [[ -n "$client" ]]; then docker rm -fv "$client" >/dev/null; fi
    if [[ -n "$gateway" ]]; then docker rm -fv "$gateway" >/dev/null; fi
    docker network rm "$network" >/dev/null
}
trap cleanup EXIT

gateway=$(docker run -d --network "$network" --network-alias gateway -v /keys \
    ru-tunnel-fixture sh -ec '
    mkdir -p /run/sshd /db /web
    echo postgres-port > /db/index.html
    echo views-port > /web/index.html
    python3 -m http.server --bind 127.0.0.1 --directory /db 54324 &
    python3 -m http.server --bind 127.0.0.1 --directory /web 8022 &
    ssh-keygen -q -t ed25519 -N "" -f /run/host
    ssh-keygen -q -t ed25519 -N "" -f /keys/ru_tunnel
    echo "gateway $(cat /run/host.pub)" > /keys/known_hosts
    chown -R 1000:1000 /keys
    chmod 700 /keys
    chmod 600 /keys/*
    passwd -d tunnel
    cat > /run/config <<EOF
HostKey /run/host
AuthorizedKeysFile /keys/ru_tunnel.pub
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthenticationMethods publickey
AllowUsers tunnel
MaxSessions 0
AllowTcpForwarding local
PermitOpen 127.0.0.1:54324 127.0.0.1:8022
EOF
    exec /usr/sbin/sshd -D -e -f /run/config
')
for _ in {1..30}; do
    if docker exec "$gateway" netstat -lnt | grep ':22 ' >/dev/null; then break; fi
    sleep 1
done
docker exec "$gateway" netstat -lnt | grep ':22 ' >/dev/null || { docker logs "$gateway"; exit 1; }

# Replace only the target account and host. No production config or credentials are mounted.
command=$(awk '
    /^  ru_tunnel:$/ { section=1 }
    section && /^    command: >-/ { active=1; next }
    active && /^    volumes:/ { exit }
    active { printf "%s ", $0 }
' docker-compose.mirror.yml)
read -r -a args <<< "$command"
[[ ${args[0]} == ssh && ${args[-1]} == subpolare@* ]]
[[ "$command" == *"StrictHostKeyChecking=yes"* && "$command" == *"ExitOnForwardFailure=yes"* ]]
args[-1]=tunnel@gateway
opts=(--network "$network" --volumes-from "$gateway:ro" --read-only --cap-drop ALL
      --security-opt no-new-privileges ru-tunnel-ci)

client=$(docker run -d --network-alias tunnel "${opts[@]}" "${args[@]}")
for _ in {1..15}; do
    if [[ $(docker exec "$gateway" wget -T 2 -qO- http://tunnel:5432/) == postgres-port ]]; then break; fi
    sleep 1
done
docker exec "$gateway" wget -T 2 -qO- http://tunnel:5432/ | grep -x postgres-port ||
    { docker logs "$client"; docker logs "$gateway"; exit 1; }
docker exec "$gateway" wget -T 2 -qO- http://tunnel:8022/ | grep -x views-port

# The first UserKnownHostsFile option wins. An empty trust store must fail closed.
failure=0
output=$(timeout 10 docker run --rm "${opts[@]}" ssh -o UserKnownHostsFile=/dev/null \
    "${args[@]:1}" 2>&1) || failure=$?
[[ $failure == 255 && "$output" == *"Host key verification failed"* ]]
echo "Both forwards passed. Untrusted host rejected."
