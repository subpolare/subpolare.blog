FROM alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e

RUN apk add --no-cache openssh-client-default \
    && addgroup -g 1000 tunnel \
    && adduser -D -u 1000 -G tunnel tunnel

USER 1000:1000
# Production Compose supplies the complete ssh command, including the executable.
CMD ["ssh", "-V"]
