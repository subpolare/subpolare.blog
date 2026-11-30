#!/usr/bin/env bash
# Installed outside the checkout as an SSH forced command for the release key.
set -euo pipefail
umask 077
cd /srv/subpolare.blog
[[ $(pwd -P) == /srv/subpolare.blog && $(id -un) == subpolare ]]
role=$1
case "$role" in
    ru) file=docker-compose.production.yml; services=(blog_app blog_previews blog_maintenance blog_media_sync);;
    com) file=docker-compose.mirror.yml; services=(blog_app blog_maintenance blog_views_sync);;
    *) exit 2;;
esac
read -r phase sha digest extra <<< "${SSH_ORIGINAL_COMMAND:-}"
[[ -z $extra && $sha =~ ^[0-9a-f]{40}$ && $digest =~ ^sha256:[0-9a-f]{64}$ ]]
state=.git/blog-release
exec 9>"$state/lock"
flock -w 30 9
[[ $(git branch --show-current) == main && -z $(git status --porcelain) ]]
image="ghcr.io/subpolare/subpolare.blog@$digest"
compose=(docker compose -p subpolareblog -f "$file")
if [[ $phase == prepare ]]; then
    git fetch --quiet origin refs/heads/main:refs/remotes/origin/main
    [[ $(git rev-parse origin/main) == "$sha" ]]
    git merge-base --is-ancestor HEAD "$sha"
    read -r actor
    [[ $actor =~ ^[a-zA-Z0-9_-]+(\[bot\])?$ ]]
    auth=$(mktemp -d)
    trap 'rm -rf -- "$auth"' EXIT
    docker --config "$auth" login ghcr.io --username "$actor" --password-stdin
    docker --config "$auth" pull "$image"
    [[ $(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image") == "$sha" ]]
    git diff --quiet HEAD "$sha" -- etc/nginx/subpolare.com.conf etc/nginx/start-mirror.sh || touch "$state/nginx-changed"
    printf '%s %s\n' "$sha" "$digest" > "$state/prepared"
    exit 0
fi
[[ $(cat "$state/prepared") == "$sha $digest" ]]
case "$role/$phase" in
    com/migrate|ru/activate|com/activate) ;;
    ru/media) "${compose[@]}" exec -T blog_media_sync python3 manage.py mirror_media_sync --once; exit;;
    *) exit 2;;
esac
# Static files in the checkout are also served by nginx.
(umask 022; git merge --ff-only "$sha")
[[ $(git rev-parse HEAD) == "$sha" ]]
docker tag "$image" subpolareblog-blog_app:latest
if [[ $phase == migrate ]]; then
    "${compose[@]}" run --rm --no-deps -T blog_app python3 manage.py shell -c "$(cat ops/check-release-migrations.py)"
    python3 utils/mirror-db-owner.py migrate --noinput
    exit 0
fi
if [[ $role == ru ]]; then
    "${compose[@]}" run --rm --no-deps -T blog_app python3 manage.py shell -c "$(cat ops/check-release-migrations.py)"
fi
"${compose[@]}" up -d --no-deps --no-build --pull never "${services[@]}"
if [[ $role == com && -e $state/nginx-changed ]]; then
    "${compose[@]}" run --rm --no-deps -T nginx nginx -t
    "${compose[@]}" up -d --no-deps --force-recreate nginx
    rm "$state/nginx-changed"
fi
url=http://127.0.0.1:8022/_mirror/health
curl -fsS --retry 24 --retry-delay 3 --retry-all-errors --max-time 5 -H "Host: subpolare.$role" "$url" |
    python3 -c 'import json,sys; h=json.load(sys.stdin); assert h["ready"] and h["region"]==sys.argv[1]' "$role"
expected=$(docker image inspect -f '{{.Id}}' "$image")
for service in "${services[@]}"; do
    id=$("${compose[@]}" ps -q "$service")
    [[ $(docker inspect -f '{{.Image}} {{.State.Running}} {{.RestartCount}}' "$id") == "$expected true 0" ]]
done
