#!/usr/bin/bash
# Install as /usr/local/libexec/blog-deploy. This controller runs as root.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin
base=/srv/subpolare.blog
config=/etc/blog-deploy
state=/var/lib/blog-deploy
compose_file=$config/compose.yml
registry=ghcr.io/subpolare/subpolare.blog
rollback_prefix=blog-local/rollback
auth=
recovery_revision=
recovery_image=

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

dkr() {
    /usr/bin/env -i HOME=/root PATH=/usr/bin:/bin /usr/bin/timeout 180s \
        /usr/bin/docker --host unix:///var/run/docker.sock "$@"
}

compose() {
    local image=$1
    shift
    /usr/bin/env -i HOME=/root PATH=/usr/bin:/bin BLOG_RELEASE_IMAGE="$image" \
        /usr/bin/timeout 300s /usr/bin/docker --host unix:///var/run/docker.sock \
        compose --project-directory "$base" --env-file "$base/.env" \
        -p subpolareblog -f "$compose_file" "$@"
}

repo() {
    /usr/sbin/runuser -u subpolare -- /usr/bin/env -i HOME=/home/subpolare PATH=/usr/bin:/bin \
        GIT_TERMINAL_PROMPT=0 /usr/bin/timeout 40s /usr/bin/git -C "$base" \
        -c core.hooksPath=/dev/null "$@"
}

validate_revision() {
    local revision=$1
    repo diff --quiet HEAD "$revision" -- \
        .env secrets runtime pgdata certificates acme etc/nginx \
        docker-compose.production.yml docker-compose.mirror.yml ||
        fail 'The release changes protected server configuration or state'
    [[ $(repo cat-file -t "$revision:frontend/static") == tree ]] ||
        fail 'Invalid static files directory'
    repo ls-tree -r "$revision" -- frontend/static |
        /usr/bin/awk '$1 != "100644" && $1 != "100755" { invalid=1 } END { exit invalid }' ||
        fail 'Unexpected file type in the static files directory'
}

healthy() {
    local response
    for ((attempt=0; attempt<24; attempt++)); do
        if response=$(/usr/bin/curl -fsS --noproxy '*' --max-time 5 \
            -H "Host: subpolare.$role" http://127.0.0.1:8022/_mirror/health) &&
            printf '%s' "$response" | /usr/bin/python3 -I -c \
                'import json,sys; h=json.load(sys.stdin); assert h["ready"] and h["region"]==sys.argv[1]' "$role" 2>/dev/null; then
            return 0
        fi
        /usr/bin/sleep 3
    done
    return 1
}

verify_services() {
    local ref=$1 mode=${2:-healthy} id expected service actual
    expected=$(dkr image inspect -f '{{.Id}}' "$ref") || return 1
    for service in "${services[@]}"; do
        id=$(compose "$ref" ps --all -q "$service") || return 1
        if [[ $mode == recovery ]]; then
            # Compose recreates missing services. A different image requires operator review.
            [[ -n $id ]] || continue
            actual=$(dkr inspect -f '{{.Image}}' "$id") || return 1
            [[ $actual == "$expected" ]] || return 1
            continue
        fi
        [[ -n $id ]] || return 1
        actual=$(dkr inspect -f '{{.Image}} {{.State.Running}} {{.RestartCount}}' "$id") || return 1
        [[ $actual == "$expected true 0" ]] || return 1
    done
}

switch_release() {
    local revision=$1 image=$2
    # nginx and the application also serve files from this checkout.
    (umask 022; repo reset --keep "$revision" >/dev/null) || return 1
    [[ $(repo rev-parse HEAD) == "$revision" ]] || return 1
    compose "$image" up -d --no-deps --no-build --pull never "${services[@]}" || return 1
    healthy && verify_services "$image"
}

finish() {
    local result=$?
    trap - EXIT
    if [[ -n $recovery_revision ]]; then
        if switch_release "$recovery_revision" "$recovery_image"; then
            printf '%s\n' 'Previous application and static files restored' >&2
        else
            printf '%s\n' 'Automatic recovery requires operator attention' >&2
            result=1
        fi
    fi
    if [[ -n $auth ]]; then
        /usr/bin/rm -rf -- "$auth"
    fi
    exit "$result"
}

guard_migrations() {
    compose "$1" run --rm --no-deps -T --pull never blog_app \
        python3 manage.py shell -c "$(<"$config/check-migrations.py")"
}

migrate_com() {
    # The owner credentials are inherited by the one-off container, never put in argv or logs.
    /usr/bin/python3 -I - "$1" "$base" "$compose_file" <<'PY'
import os
from pathlib import Path
import subprocess
import sys

image, root, compose_file = sys.argv[1:]
home = Path(root)
try:
    credentials = dict(line.split("=", 1) for line in (home / "secrets/database.env").read_text().splitlines() if "=" in line)
    env = {"HOME": "/root", "PATH": "/usr/bin:/bin", "BLOG_RELEASE_IMAGE": image}
    env.update({name: credentials[name] for name in ("POSTGRES_USER", "POSTGRES_PASSWORD")})
    result = subprocess.run([
        "/usr/bin/docker", "--host", "unix:///var/run/docker.sock", "compose", "-p", "subpolareblog",
        "--project-directory", root, "--env-file", str(home / ".env"), "-f", compose_file,
        "run", "--rm", "--no-deps", "-T", "--pull", "never",
        "-e", "POSTGRES_USER", "-e", "POSTGRES_PASSWORD",
        "blog_app",
        "python3", "manage.py", "migrate", "--noinput",
    ], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, check=False)
except (OSError, KeyError, subprocess.TimeoutExpired):
    raise SystemExit("Blog mirror migration failed to start or timed out") from None
if result.returncode:
    raise SystemExit("Blog mirror migration failed; inspect the database locally")
PY
}

[[ $# == 1 && $EUID == 0 ]] || fail 'Administrative controller arguments required'
operation=$1
case "$operation" in --ci|--check|--rollback) ;; *) fail 'Invalid controller operation' ;; esac
[[ -d $state && -f $compose_file && -f $base/.env && -f $config/check-migrations.py ]] ||
    fail 'Deployment files are missing'
install_state=$(/usr/bin/stat -c '%u:%a' "$state" "$config" "$compose_file" "$config/role" "$config/check-migrations.py")
[[ $install_state == $'0:700\n0:700\n0:600\n0:600\n0:600' ]] ||
    fail 'Unexpected ownership or mode for deployment files'
IFS= read -r role < "$config/role"
case "$role" in
    ru) services=(blog_app blog_previews blog_maintenance blog_media_sync) ;;
    com) services=(blog_app blog_maintenance blog_views_sync) ;;
    *) fail 'Unknown server role' ;;
esac
branch=$(repo branch --show-current)
checkout_status=$(repo status --porcelain)
[[ $branch == main && -z $checkout_status ]] || fail 'Unexpected blog checkout state'

if [[ $operation == --check ]]; then
    compose "$rollback_prefix:check" config --quiet
    printf 'Restricted blog deployment is ready for %s\n' "$role"
    exit 0
fi
exec 9>"$state/lock"
/usr/bin/flock -w 30 9 || fail 'Another deployment phase is running'
trap finish EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

previous_revision=
previous_image=
if [[ -f $state/previous ]]; then
    read -r previous_revision previous_image < "$state/previous"
    [[ $previous_revision =~ ^[0-9a-f]{40}$ && $previous_image =~ ^blog-local/rollback:[0-9a-f]{64}$ ]] ||
        fail 'Invalid stored rollback state'
fi

if [[ $operation == --rollback ]]; then
    [[ -n $previous_image ]] || fail 'No recorded previous release'
    revision=$previous_revision
    image=$previous_image
else
    IFS= read -r -t 10 -n 180 command || fail 'Missing release request'
    [[ $command =~ ^(prepare|activate|migrate|media|abort)\ ([0-9a-f]{40})\ (sha256:[0-9a-f]{64})$ ]] ||
        fail 'Invalid release request'
    phase=${BASH_REMATCH[1]} revision=${BASH_REMATCH[2]} digest=${BASH_REMATCH[3]}
    image=$registry@$digest
    case "$role/$phase" in
        */prepare|*/activate|com/migrate|ru/media|*/abort) ;;
        *) fail 'Phase not allowed for this mirror' ;;
    esac
    IFS= read -r -t 10 -n 40 attempt || fail 'Missing workflow attempt'
    IFS= read -r -t 10 -n 81 actor && IFS= read -r -t 10 -n 8193 token ||
        fail 'Missing registry credentials'
    [[ $actor =~ ^[a-zA-Z0-9_-]{1,70}(\[bot\])?$ && ${#token} -gt 0 && ${#token} -le 8192 ]] ||
        fail 'Invalid registry credentials'
    printf '%s\n' "$token" | /usr/bin/python3 -I /etc/blog-deploy/verify-release.py \
        "$attempt" "$revision" "$digest" "$role" "$phase" || fail 'Release phase rejected by GitHub verification'
    if [[ $phase == prepare ]]; then
        repo fetch --quiet origin refs/heads/main:refs/remotes/origin/main
        [[ $(repo rev-parse refs/remotes/origin/main) == "$revision" ]] ||
            fail 'Commit is not current main'
        repo merge-base --is-ancestor HEAD "$revision" || fail 'Release is not a fast-forward'
        validate_revision "$revision"
        auth=$(/usr/bin/mktemp -d "$state/auth.XXXXXXXX")
        printf '%s' "$token" | dkr --config "$auth" login ghcr.io -u "$actor" --password-stdin >/dev/null
        unset token
        dkr --config "$auth" pull "$image" >/dev/null
        [[ $(dkr image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image") == "$revision" ]] ||
            fail 'Image revision does not match the release commit'
        compose "$image" config --quiet
        /usr/bin/rm -f -- "$state/activated"
        printf '%s %s\n' "$revision" "$digest" > "$state/prepared.next"
        /usr/bin/mv -f -- "$state/prepared.next" "$state/prepared"
        printf 'Prepared blog mirror %s\n' "$role"
        exit 0
    fi
    [[ "$(<"$state/prepared")" == "$revision $digest" ]] || fail 'Release has not been prepared'
    if [[ $phase == abort ]]; then
        # A release may compensate only its own completed switch.
        [[ -f $state/activated && $(<"$state/activated") == "$revision $digest" ]] || exit 0
        [[ $(repo rev-parse HEAD) == "$revision" ]] && verify_services "$image" recovery ||
            fail 'Active version changed; operator recovery required'
        [[ -n $previous_image && -n $previous_revision ]] || fail 'Previous release unavailable'
        validate_revision "$previous_revision"
        [[ $(dkr image inspect -f '{{.Id}}' "$previous_image") == "sha256:${previous_image##*:}" ]] ||
            fail 'Rollback image identity changed'
        switch_release "$previous_revision" "$previous_image" || fail 'Mirror recovery requires operator attention'
        /usr/bin/rm -f -- "$state/activated"
        printf 'Recovered previous release on %s\n' "$role"
        exit 0
    fi
    validate_revision "$revision"
    if [[ $phase == migrate ]]; then
        guard_migrations "$image"
        migrate_com "$image"
        printf '%s\n' 'COM migration verified'
        exit 0
    fi
    if [[ $phase == media ]]; then
        [[ $(repo rev-parse HEAD) == "$revision" ]] && verify_services "$image" ||
            fail 'Media sync requires the expected active release'
        compose "$image" exec -T blog_media_sync python3 manage.py mirror_media_sync --once
        exit 0
    fi
    repo merge-base --is-ancestor HEAD "$revision" || fail 'Release is not a fast-forward'
    if [[ $role == ru ]]; then
        guard_migrations "$image"
    fi
fi

validate_revision "$revision"
compose "$image" config --quiet
target_id=$(dkr image inspect -f '{{.Id}}' "$image")
[[ $target_id =~ ^sha256:[0-9a-f]{64}$ ]] || fail 'Unrecognized release image'
if [[ $operation == --rollback ]]; then
    [[ $target_id == "sha256:${image##*:}" ]] || fail 'Stored rollback image changed'
fi
old_revision=$(repo rev-parse HEAD)
old_id=$(dkr inspect -f '{{.Image}}' blog_app)
[[ $old_id =~ ^sha256:[0-9a-f]{64}$ ]] || fail 'Unexpected running blog image'
[[ $(dkr image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$old_id") == "$old_revision" ]] ||
    fail 'Running application and static checkout revisions differ'
if [[ $operation == --rollback ]]; then
    verify_services "$old_id" recovery || fail 'Current service images differ from the recorded application'
else
    verify_services "$old_id" || fail 'The current blog services do not share a stable rollback image'
fi
if [[ $old_revision == "$revision" && $old_id == "$target_id" ]]; then
    healthy || fail 'Current blog mirror did not pass its health check'
    printf 'Blog mirror %s already serves this release\n' "$role"
    exit 0
fi
old_tag=$rollback_prefix:${old_id#sha256:}
dkr tag "$old_id" "$old_tag"
recovery_revision=$old_revision
recovery_image=$old_tag
switch_release "$revision" "$image" || fail 'Blog mirror did not pass its post-release checks'
printf '%s %s\n' "$old_revision" "$old_tag" > "$state/previous.next"
/usr/bin/mv -f -- "$state/previous.next" "$state/previous"
if [[ $operation == --ci ]]; then
    printf '%s %s\n' "$revision" "$digest" > "$state/activated.next"
    /usr/bin/mv -f -- "$state/activated.next" "$state/activated"
else
    /usr/bin/rm -f -- "$state/activated"
fi
recovery_revision=
if [[ -n $previous_image && $previous_image != "$old_tag" && $previous_image != "$image" ]]; then
    dkr image rm "$previous_image" >/dev/null || true
fi
printf 'Verified %s at %s (%s)\n' "$role" "$revision" "$target_id"
