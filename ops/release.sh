#!/usr/bin/env bash
set -euo pipefail
umask 077
ru_key=$(mktemp)
com_key=$(mktemp)
trap 'rm -f -- "$ru_key" "$com_key" "$ru_key.pub" "$com_key.pub"' EXIT
printf '%s\n' "$BLOG_DEPLOY_RU_KEY" > "$ru_key"
printf '%s\n' "$BLOG_DEPLOY_COM_KEY" > "$com_key"
unset BLOG_DEPLOY_RU_KEY BLOG_DEPLOY_COM_KEY
ru_expected='SHA256:6JaFW/NIMO/Bx6xAB28APUpD0DsVJpS4wQ0zj969sqA'
com_expected='SHA256:fU6mP3Xtjt+BW4p+xSS2rulsAw/je7V/BX1Gwe/7ns0'
key_role() {
    local identity
    if ! ssh-keygen -y -P '' -f "$1" > "$1.pub" 2>/dev/null; then
        printf '%s' unreadable
        return
    fi
    identity=$(ssh-keygen -lf "$1.pub" | awk '{print $2}')
    rm -f -- "$1.pub"
    case "$identity" in
        "$ru_expected") printf '%s' RU ;;
        "$com_expected") printf '%s' COM ;;
        *) printf '%s' unrelated ;;
    esac
}
ru_identity=$(key_role "$ru_key")
com_identity=$(key_role "$com_key")
# Match the two distinct keys by fingerprint before sending either to a host.
case "$ru_identity/$com_identity" in
    RU/COM) ;;
    COM/RU)
        first_key=$ru_key
        ru_key=$com_key
        com_key=$first_key
        printf '%s\n' 'Using the keys by fingerprint because the repository secret labels are reversed'
        ;;
    *)
        printf 'Blog deploy key pairing: RU secret=%s; COM secret=%s\n' "$ru_identity" "$com_identity" >&2
        exit 1
        ;;
esac
printf '%s\n' 'Both deployment key fingerprints match their mirrors'
remote() {
    local host key
    case "$1" in
        ru) host=92.51.38.155; key=$ru_key ;;
        com) host=5.181.51.194; key=$com_key ;;
        *) return 2 ;;
    esac
    local command="$2 $GITHUB_SHA $DIGEST"
    if [[ $2 == check ]]; then command=check; fi
    ssh -F /dev/null -T -i "$key" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=15 \
        -o StrictHostKeyChecking=yes -o UserKnownHostsFile=ops/blog_known_hosts \
        "blog-release@$host" "$command"
}
for role in com ru; do
    remote "$role" check
    printf '%s\n%s\n' "$GITHUB_ACTOR" "$REGISTRY_TOKEN" | remote "$role" prepare
done
unset REGISTRY_TOKEN
remote com migrate
restore_mirrors() {
    local status=$?
    trap - EXIT
    if (( status != 0 )); then
        for role in com ru; do
            remote "$role" abort || printf 'Operator recovery required for %s\n' "$role" >&2
        done
    fi
    exit "$status"
}
trap restore_mirrors EXIT
remote ru activate
remote com activate
remote ru media
for region in ru com; do
    site="https://subpolare.$region"
    curl -fsS --retry 4 --max-time 15 -b "mirror=$region" "$site/_mirror/health" |
        jq -e --arg region "$region" '.region == $region and .ready and .readable and .replication_fresh and .media_fresh'
    curl -fsS --max-time 20 -b "mirror=$region" "$site/" -o /dev/null
done
