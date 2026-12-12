# Ubuntu 24.04 with everything xv6 needs. In the repo folder:
#   docker build -t xv6 docker
#   docker run -it --rm -v "${PWD}:/xv6" xv6
#
# Docker Hub refuses Iranian IP addresses, so the base image comes from an
# Iranian mirror of Docker Hub. The sha256 digest pins the official
# ubuntu:24.04 image, so a mirror cannot hand you anything else. If this
# mirror is down, use another one:
#   docker build --build-arg BASE=registry.docker.ir/library/ubuntu:24.04 -t xv6 docker
#
# Ctrl-p is also Docker's detach key, so inside docker run -it xv6's Ctrl-p
# (process list) arrives only with the next key press. Press Ctrl-p, then Enter.
ARG BASE=docker.iranserver.com/library/ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
FROM ${BASE}
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      git build-essential gcc-riscv64-linux-gnu binutils-riscv64-linux-gnu \
      qemu-system-misc gdb-multiarch perl bc python3 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory '*'
WORKDIR /xv6
CMD ["bash"]
