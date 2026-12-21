FROM mirror.gcr.io/buildpack-deps:trixie@sha256:e7fa9e45c297f7b752fb6337df32cd744f354b3d7494195e151ece03fdb7e3e8 AS builder

ARG VERSION=1.3.4

RUN git clone --depth 1 \
    --branch "v${VERSION}" \
    https://github.com/theory/pgtap.git \
    /build/pgtap

RUN install -d /etc/apt/keyrings \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        -o /etc/apt/keyrings/pgdg.asc \
    && echo "deb [signed-by=/etc/apt/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-server-dev-19 \
        patch \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build/pgtap
ENV PG_CONFIG=/usr/lib/postgresql/19/bin/pg_config

RUN env -u VERSION make PG_CONFIG="$PG_CONFIG" \
    && env -u VERSION make PG_CONFIG="$PG_CONFIG" DESTDIR=/built install \
    && test -f /built/usr/share/postgresql/19/extension/pgtap.control \
    && test -f "/built/usr/share/postgresql/19/extension/pgtap--${VERSION}.sql"

FROM scratch
LABEL maintainer="Unicorn Research Ltd."
COPY --from=builder /built/usr/share/postgresql/19/ /share/
