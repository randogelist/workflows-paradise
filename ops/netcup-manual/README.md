# User-mediated Netcup bootstrap

1. Review exact provider commit and this directory.
2. On Windows, authenticate GitHub CLI (private repository), clone
   workflows-paradise, fetch main and check out the exact commit.
3. Run stage-provider.ps1 -Revision <full-sha>. It uses your SSH client
   with interactive authentication and strict known-host verification.
   Review host identity using the provider console before first trust.
   It transfers only configuration source, checks SHA-256 on Netcup
   and prints the root-private staged directory.
4. In your own Netcup SSH session, cd to the printed path. Review the
   exact staged files and invoke install-api-loopback.sh and
   build-leaner.sh with the same full revision. Run only on Netcup.
   The API script intentionally fails closed without the manager.
   The image script needs installed Docker, curl, zstd, tar and python3.
   Install missing host packages only through normal reviewed admin
   procedures; no automatic host package modification is performed.
5. Share only non-secret receipts and errors. Do not paste tokens,
   root passwords, private keys or receipt signing keys into chat.

The Dockerfile.binary-archive and archive-binary.sh are for later
verified library payloads, not empty dummy proofs. See provider protocol.
The example compose configuration is not an admission or deployment.
No public TLS configuration is applied at this stage.

If the installer reports existing service, partial credentials or a failed
smoke, preserve its diagnostics and reconcile explicitly; do not overwrite
an unrelated unit or blindly rerun. Root-private staged tar files may be
removed by the administrator after a matching deployment receipt.

The Leaner Dockerfile now provisions Git and CA certificates during the
initial administrator-run Netcup image build. Actual installed package
versions and image ID are recorded; this first package resolution is not
a fully reproducible pre-pinned OS package set. No package installation
or network access during ordinary Leaner work.
