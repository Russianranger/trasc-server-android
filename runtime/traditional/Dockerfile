# Debian ARM64 bookworm-slim, image created 2026-11-23.
FROM debian@sha256:2c7d65beae867ab7d97e2dac88cd42dc17224fe1bc8e763c350bc2ce34962a1f
ENV DEBIAN_FRONTEND=noninteractive
# This is a separate Traditional build/runtime image. Custom runtime-v1 is unchanged.
# Historical InRelease files retain Debian's signatures after their freshness window.
# Only the three fixed-date repositories participate in dependency resolution.
RUN rm -f /etc/apt/sources.list /etc/apt/sources.list.d/debian.sources \
 && printf '%s\n' \
    'deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg check-valid-until=no] http://snapshot.debian.org/archive/debian/20261201T000000Z/ bookworm main' \
    'deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg check-valid-until=no] http://snapshot.debian.org/archive/debian/20261201T000000Z/ bookworm-updates main' \
    'deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261201T000000Z/ bookworm-security main' \
    > /etc/apt/sources.list
RUN printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d && chmod +x /usr/sbin/policy-rc.d \
 && apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates python3 mariadb-server mariadb-client git curl cmake ninja-build \
    build-essential pkg-config binutils file openssl luajit \
    libboost-dev libboost-system-dev libboost-filesystem-dev libboost-program-options-dev \
    libcereal-dev rapidjson-dev libfmt-dev libglm-dev libluajit-5.1-dev \
    librecast-dev libuv1-dev libmariadb-dev libmariadb-dev-compat \
    libssl-dev libsodium-dev libperl-dev libjson-perl libdbi-perl libdbd-mysql-perl \
    zlib1g-dev uuid-dev libcurl4-openssl-dev libmbedtls-dev \
    tar gzip unzip zip xz-utils procps \
 && openssl list -providers -provider default -provider legacy \
 && test -f /usr/lib/aarch64-linux-gnu/ossl-modules/legacy.so \
 && apt-get clean && rm -rf /var/lib/apt/lists/* /var/lib/mysql/* /var/log/* \
 && mkdir -p /work /opt/trasc /tmp /var/lib/mysql \
 && printf '{"format":1,"architecture":"arm64","distribution":"debian-bookworm","runtime":"traditional-1.0","profile":"traditional","build_adapter":1}\n' > /etc/trasc-runtime.json \
 && dpkg-query -W > /etc/trasc-packages.txt
WORKDIR /work
CMD ["/bin/bash"]
