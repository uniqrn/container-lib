FROM rust:trixie AS builder

ARG PG_PARQUET_VERSION=0.6.2

RUN git clone --depth 1 \
    --branch "v${PG_PARQUET_VERSION}" \
    https://github.com/CrunchyData/pg_parquet.git \
    /build/pg_parquet

WORKDIR /build/pg_parquet
RUN cargo install --locked cargo-pgrx@0.19.3

RUN install -d /etc/apt/keyrings \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        -o /etc/apt/keyrings/pgdg.asc \
    && echo "deb [signed-by=/etc/apt/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-server-dev-19 \
        clang \
        libclang-dev \
    && rm -rf /var/lib/apt/lists/*

ENV PG_CONFIG=/usr/lib/postgresql/19/bin/pg_config

RUN cargo pgrx init --pg19 "$PG_CONFIG"

RUN cargo pgrx package \
    --pg-config "$PG_CONFIG" \
    --no-default-features \
    --features pg19 \
    --cargo=--locked \
    --out-dir /built

# NOTE respect dynamic_library_path
RUN sed -i '/^module_pathname/s|\$libdir/||' \
    /built/usr/share/postgresql/19/extension/pg_parquet.control


FROM scratch
LABEL maintainer="Unicorn Research Ltd."
COPY --from=builder /built/usr/lib/postgresql/19/lib/ /lib/
COPY --from=builder /built/usr/share/postgresql/19/ /share/
