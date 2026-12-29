# COM tunnel image

The COM mirror uses `ru_tunnel:5432` for replication and `ru_tunnel:8022`
for views and reactions. The container runs a single SSH client as UID/GID
1000. All connection settings and the read-only key mount come from Compose.
The image has no application code, key material or server configuration.

## Build and test

The [image workflow](../../.github/workflows/ru-tunnel.yml) builds from stdin
with an empty context. A disposable SSH server on an internal Docker network
accepts the test key and forwards to two different loopback listeners. The
test also checks that the client rejects an unknown host. On a disposable
Linux Docker host, from the project root, run

```bash
docker build --pull --platform linux/amd64 --provenance=false -t ru-tunnel-ci - < ops/tunnel/Dockerfile
bash ops/tunnel/test.sh
```

Only pushes to main publish the tested client. The tag is
`ghcr.io/subpolare/subpolare.blog:ru-tunnel-<full commit SHA>`. Keep the
digest from the successful publish job and the previous working digest.
Review and refresh the pinned Alpine base and rebuild for SSH security updates.

## Install or recover on COM

Application releases leave this service alone. The protected checkout file
`docker-compose.mirror.yml` contains a legacy image name. Running an
unqualified Compose update from that file can undo the pin. During bootstrap
or recovery, preserve both the application image placeholder and the tunnel
pin in the administrator-owned `/etc/blog-deploy/compose.yml`.

1. Wait for the application release to finish. Check both mirror health
   endpoints, current subscription worker, table readiness and view delivery.
   Verify the digest, revision and `ru_tunnel` image title against the successful
   workflow. Pull by digest and keep a locally available, tested fallback.
2. Run the new image and fallback in turn with distinct temporary names on
   `subpolareblog_default`. Reuse the installed SSH command, UID/GID 1000 and
   read-only keys. Never publish ports or give a probe the `ru_tunnel` alias.
   From COM, check PostgreSQL protocol readiness on 5432 and the RU response
   from `/_mirror/health` on 8022 through each probe. Remove only the probes.
3. Hold the controller lock `/var/lib/blog-deploy/lock`. Stop if a release is
   pending or the working configuration changed. Back up the installed file
   privately. Replace only `services.ru_tunnel.image` with
   `ghcr.io/subpolare/subpolare.blog@sha256:<64 hex digits>`. Validate Compose
   before atomic installation and preserve root ownership and mode 0600.
4. Use the same project directory, environment file, project name, installed
   Compose file and current `BLOG_RELEASE_IMAGE` as the release controller.
   The service operation is `up -d --no-deps --no-build --pull never ru_tunnel`.
   Run `/usr/local/libexec/blog-deploy --check` and repeat both port tests through
   the service name. Verify fresh subscription traffic after the cutover,
   successful view delivery, mirror health, restart count and unchanged peer IDs.
5. On failure, restore the saved configuration with the tested fallback image,
   run the same single-service operation and repeat the checks. An old running
   container alone does not establish that its image can be recreated. Leave
   database volumes, replication slots and counters untouched.
