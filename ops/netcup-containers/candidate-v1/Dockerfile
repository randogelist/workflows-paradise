# Thin wrapper layer only; select an administrator-reviewed digest-pinned base.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
COPY --chown=0:0 --chmod=0555 worker.sh /opt/spinal/worker.sh
COPY --chown=0:0 --chmod=0555 pack-native.py /opt/spinal/pack-native.py
ENV SPINAL_TOOLCHAIN=leanprover/lean4:v4.33.0
USER 10001:10001
WORKDIR /work
ENTRYPOINT ["/bin/sh", "/opt/spinal/worker.sh"]
CMD ["idle"]
