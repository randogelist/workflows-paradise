# Preserved provider v1.15 tree

`provider-v1.15/` is the complete original repository tree from commit
`311d5609f3b3bc31024cc275308d38d3f58a1209`, including every source,
schema, template, workflow and historical state record. Its tree object is
`733722200b3b8ed815f9e6a82b98f688398216de`; no original file was rewritten.
See [SNAPSHOT.json](SNAPSHOT.json).

This nested copy is reference-only. Historical installers and staging scripts
assume their original Git root. To use a historical release, use a separate
checkout of its original exact commit and its original authorization/profile;
do not execute the scripts from this nested snapshot.

The nested `.github/workflows` is inactive. The old root relay, deployment and
observation workflows are retired from the current provider layout. This does
not stop or alter any installed Netcup service, migrate active leases, or claim
compatibility with the new joint profile. New runtime integration remains pending.

Read the current [adapter boundary](../README.md) and [API specification](../../spec/README.md)
for new work. Older exact pins keep their original content and semantics.
