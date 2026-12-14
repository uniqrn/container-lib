# container-lib

Minimal `scratch`-based multi-architecture (`linux/amd64`, `linux/arm64`) container images containing prebuilt shared libraries and extensions (for `COPY --from` or Kubernetes Image Volumes), published to GitHub Container Registry (`ghcr.io/uniqrn/lib/*`) and Docker Hub (`docker.io/uniqrn/lib-*`).

## Images

| Library | Image (GHCR) | Upstream |
| :--- | :--- | :--- |
| [pg-parquet](./pg-parquet/) | `ghcr.io/uniqrn/lib/pg-parquet` | [CrunchyData/pg_parquet](https://github.com/CrunchyData/pg_parquet) |
| [zlib-ng](./zlib-ng/) | `ghcr.io/uniqrn/lib/zlibng` | [zlib-ng/zlib-ng](https://github.com/zlib-ng/zlib-ng) |

## License

Copyright 2026 Unicorn Research Ltd.

The build definitions, Dockerfiles, scripts, and workflows in this repository are licensed under the [Apache License, Version 2.0](./LICENSE).

Each distributed library remains subject to its respective upstream copyright and license. See each subdirectory's `README.md` for details.
