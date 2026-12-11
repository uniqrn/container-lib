FROM mirror.gcr.io/buildpack-deps:trixie@sha256:e7fa9e45c297f7b752fb6337df32cd744f354b3d7494195e151ece03fdb7e3e8 AS builder
ARG VERSION=2.3.3

WORKDIR /build
RUN mkdir -p /built/lib/
RUN git clone --depth 1 -b "$VERSION" https://github.com/zlib-ng/zlib-ng.git .
RUN ./configure --zlib-compat
RUN make -j"$(nproc)"
RUN make test
RUN cp -L libz.so.1 /built/libz.so.1 \
    && chmod 0444 /built/libz.so.1
RUN ln -s ../libz.so.1 /built/lib/libz.so.1
RUN ldd /built/libz.so.1 \
    && readelf -d /built/libz.so.1 \
    && readelf -V /built/libz.so.1

FROM scratch
LABEL maintainer="Unicorn Research Ltd."
LABEL org.opencontainers.image.licenses="Zlib"
LABEL org.opencontainers.image.source="https://github.com/zlib-ng/zlib-ng"
COPY --from=builder /built/ /
