ARG BASE_IMAGE
FROM ${BASE_IMAGE} AS tools
USER root
RUN apt-get update && apt-get install -y --no-install-recommends curl python3 build-essential && rm -rf /var/lib/apt/lists/*
RUN install -d -m 0755 -o 10000 -g 10000 /opt/mathlib /opt/mathlib-home /opt/spinal-mathlib-env
COPY --chmod=0644 --chown=0:0 profile-lock.json provision.sh /opt/spinal-mathlib-build/
FROM tools AS hydrate
USER 10000:10000
ENV HOME=/opt/mathlib-home MATHLIB_CACHE_DIR=/opt/mathlib-home/download-cache
WORKDIR /opt/mathlib
RUN /bin/bash /opt/spinal-mathlib-build/provision.sh
FROM tools AS runtime
COPY --from=hydrate --chown=10000:10000 /opt/mathlib/ /opt/mathlib/
COPY --from=hydrate --chown=10000:10000 /opt/spinal-mathlib-env/ /opt/spinal-mathlib-env/
COPY --chmod=0644 --chown=0:0 direct-lean.sh ProbeNarrow.lean ProbeFull.lean /opt/spinal-mathlib-bench/
ENV HOME=/tmp
WORKDIR /opt/mathlib
USER 10000:10000
CMD ["/usr/bin/sleep","infinity"]
