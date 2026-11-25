# Metadata resolver candidate

See ../../../provider/THEOREM_REGISTRY_PROTOCOL.md. This increment supplies
pure catalog/digest/dependency-lock validation with synthetic test fixtures.
No persistent service, actual package ingestion, ACL authentication, query
transport or mounting is implemented. The caller must authenticate catalog,
actual package bytes and evidence, verify dependency completeness and grant
scope for all transitive objects. No real theorem entries or proof evidence.
Static review only; no Lean/Lake/kernel execution.
