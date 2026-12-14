# Bundled ingress image: stock Caddy + the rate-limit module (the one Caddy's
# own module docs list as http.handlers.rate_limit; not in core), so the
# bundled proxy matches the reference nginx vhost's per-IP DCR rate limit.
# Official two-stage xcaddy pattern. Everything is pinned: both image digests,
# the module commit, and security-patched transitive modules. Bump and scan them
# together, deliberately.
FROM caddy:2.11.9-builder@sha256:409a9e515de42fb07fda78ac23b0c37f75d6a039858c399cad3de5c1c97eeeeb AS builder

# Pin the patched standard library as well as the builder image: its bundled
# Go may lag security releases. Go verifies the downloaded toolchain.
ENV GOTOOLCHAIN=go1.26.12

RUN apk upgrade --no-cache \
    && xcaddy build v2.11.9 \
    --with github.com/mholt/caddy-ratelimit@16aecbbcb8ca \
    --replace golang.org/x/crypto=golang.org/x/crypto@v0.58.0 \
    --replace golang.org/x/net=golang.org/x/net@v0.62.0 \
    --replace golang.org/x/text=golang.org/x/text@v0.43.0 \
    --replace github.com/go-jose/go-jose/v4=github.com/go-jose/go-jose/v4@v4.1.7 \
    --replace github.com/klauspost/compress=github.com/klauspost/compress@v1.20.2 \
    --replace google.golang.org/grpc=google.golang.org/grpc@v1.83.2

FROM caddy:2.11.9@sha256:ba5419d52b77fc3e52d78418342ed27f009d9d36dbae790d12a5dfbbde1b4ab7

RUN apk upgrade --no-cache

COPY --from=builder /usr/bin/caddy /usr/bin/caddy

LABEL org.opencontainers.image.version="v2.11.9"
