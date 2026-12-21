#!/usr/bin/env bash
set -euo pipefail
umask 077
case "$MIRROR_ROLE" in
    ru) host=92.51.38.155; fingerprint="SHA256:6JaFW/NIMO/Bx6xAB28APUpD0DsVJpS4wQ0zj969sqA" ;;
    com) host=5.181.51.194; fingerprint="SHA256:fU6mP3Xtjt+BW4p+xSS2rulsAw/je7V/BX1Gwe/7ns0" ;;
    *) exit 2 ;;
esac
[[ $PHASE =~ ^(prepare|migrate|activate|media|abort|finish)$ ]]
[[ $GITHUB_SHA =~ ^[[:xdigit:]]{40}$ && $DIGEST =~ ^sha256:[a-f0-9]{64}$ ]]
key=$(mktemp)
trap 'rm -f -- "$key"' EXIT
printf '%s\n' "$MIRROR_KEY" > "$key"
unset MIRROR_KEY
actual=$(ssh-keygen -y -P '' -f "$key" | ssh-keygen -lf - | awk '{print $2}')
[[ $actual == "$fingerprint" ]] || { echo "Unexpected key for $MIRROR_ROLE" >&2; exit 1; }
{
    printf '%s\n' "$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" "$GITHUB_ACTOR" "$GITHUB_TOKEN"
    if [[ $PHASE == finish && $MIRROR_ROLE == com ]]; then
        case "$PEER_CARE" in ok|warning|critical|failed|unknown) ;; *) exit 2 ;; esac
        printf '%s\n' "$PEER_CARE"
    fi
} |
    ssh -F /dev/null -T -i "$key" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=15 \
        -o StrictHostKeyChecking=yes -o UserKnownHostsFile=ops/blog_known_hosts \
        "blog-release@$host" "$PHASE $GITHUB_SHA $DIGEST"
