ARG BASE_IMAGE=spinal/leaner:4.33.0-7c9b9b3b172319cf42356771d7ddb2086aaef26f
FROM ${BASE_IMAGE} AS tools
USER root
RUN apt-get update && apt-get install -y --no-install-recommends curl python3 build-essential && rm -rf /var/lib/apt/lists/*
RUN install -d -m 0755 -o 10000 -g 10000 /opt/mathlib /opt/mathlib-home /opt/spinal-mathlib-env \
    && install -d -m 0755 -o 0 -g 0 /opt/spinal-mathlib-build /opt/spinal-mathlib-bench
COPY --chmod=0644 --chown=0:0 profile-lock.json provision.sh /opt/spinal-mathlib-build/
RUN chmod 0755 /opt/spinal-mathlib-build /opt/spinal-mathlib-bench \
    && chmod 0644 /opt/spinal-mathlib-build/profile-lock.json /opt/spinal-mathlib-build/provision.sh
FROM tools AS hydrate
USER 10000:10000
ENV HOME=/opt/mathlib-home MATHLIB_CACHE_DIR=/opt/mathlib-home/download-cache
WORKDIR /opt/mathlib
RUN test -x /opt/spinal-mathlib-build \
    && test -r /opt/spinal-mathlib-build/provision.sh \
    && test -r /opt/spinal-mathlib-build/profile-lock.json \
    && test -w /opt/mathlib && test -w /opt/mathlib-home && test -w /opt/spinal-mathlib-env \
    && echo MATHLIB_HYDRATION_PERMISSIONS_PASS
RUN /bin/bash /opt/spinal-mathlib-build/provision.sh
FROM tools AS runtime
COPY --from=hydrate --chown=10000:10000 /opt/mathlib/ /opt/mathlib/
COPY --from=hydrate --chown=10000:10000 /opt/spinal-mathlib-env/ /opt/spinal-mathlib-env/
COPY --chmod=0644 --chown=0:0 direct-lean.sh ProbeNarrow.lean ProbeFull.lean /opt/spinal-mathlib-bench/
RUN chmod 0755 /opt/spinal-mathlib-bench /opt/spinal-mathlib-env /opt/mathlib \
    && chmod 0644 /opt/spinal-mathlib-bench/direct-lean.sh /opt/spinal-mathlib-bench/ProbeNarrow.lean /opt/spinal-mathlib-bench/ProbeFull.lean
ENV HOME=/tmp
WORKDIR /opt/mathlib
USER 10000:10000
RUN test -x /opt/spinal-mathlib-bench \
    && test -r /opt/spinal-mathlib-bench/direct-lean.sh \
    && test -r /opt/spinal-mathlib-bench/ProbeNarrow.lean \
    && test -r /opt/spinal-mathlib-bench/ProbeFull.lean \
    && test -r /opt/spinal-mathlib-env/LEAN_PATH \
    && test -r /opt/mathlib/.lake/build/lib/lean/Mathlib.olean \
    && echo MATHLIB_RUNTIME_PERMISSIONS_PASS
CMD ["/usr/bin/sleep","infinity"]
