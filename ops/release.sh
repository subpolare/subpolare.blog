#!/usr/bin/env bash
set -euo pipefail
umask 077
key=$(mktemp)
trap 'rm -f "$key"' EXIT
printf '%s\n' "$BLOG_DEPLOY_KEY" > "$key"
unset BLOG_DEPLOY_KEY
ssh-keygen -y -f "$key" | ssh-keygen -lf - | cut -d ' ' -f2 | grep -Fx SHA256:s4E0ESgR6leIXWF98WcGkggaTtjwOSujOzPB4dAU7NM
ru=92.51.38.155
com=5.181.51.194
remote() {
    ssh -T -i "$key" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=15 \
        -o StrictHostKeyChecking=yes -o UserKnownHostsFile=ops/blog_known_hosts \
        "subpolare@$1" "$2 $GITHUB_SHA $DIGEST"
}
for host in "$com" "$ru"; do
    printf '%s\n%s\n' "$GITHUB_ACTOR" "$REGISTRY_TOKEN" | remote "$host" prepare
done
unset REGISTRY_TOKEN
remote "$com" migrate
remote "$ru" activate
remote "$com" activate
remote "$ru" media
for region in ru com; do
    site="https://subpolare.$region"
    curl -fsS --retry 4 --max-time 15 -b "mirror=$region" "$site/_mirror/health" |
        jq -e --arg region "$region" '.region == $region and .ready and .readable and .replication_fresh and .media_fresh'
    curl -fsS --max-time 20 -b "mirror=$region" "$site/" -o /dev/null
done
