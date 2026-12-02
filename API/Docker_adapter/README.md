# Archived Netcup Docker adapter

The provider has retired the Netcup runner. This directory preserves the adapter sources, request formats, test profiles and evidence from the earlier deployment. For the current execution policy, see the [provider overview](../../README.md).

| Historical component | What its record establishes |
| --- | --- |
| [Recovery observer](recovery/README.md) | The host and service observations recorded during a particular run |
| [Dummy lab](dummy_lab/README.md) | Simulated compiler checks, storage and test-branch publication |
| [Test02](lean_lab/last-test02-e2e.json) | Real Lean compilation, binary storage, import and publication for the recorded test |
| [Test03 setup](parallel_lab/last-setup.json) | Six worker registrations at the recorded revisions |
| [Test03 execution](parallel_run/last-e2e.json) | Concurrent compiler execution and results for the recorded cohort |
| [Root administration](root_admin/README.md) | The historical relay and the scope of its retained receipts |
| [Testboke publisher](testboke_publisher/README.md) | How the historical worker published the dummy lab's results |

## Theorem-binary format

A **Theorem-binary** records the exact formal statements, their combined Lean source file and the binary compiled from that file. Each designated declaration is identified by its fully qualified name and Lean type, including universe parameters, binders, hypotheses and conclusion. Its manifest records the pinned environment and artifact identities. Build and publication each require their own evidence.

The [adapter design at the last operational revision](https://github.com/randogelist/workflows-paradise/blob/b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555/API/Docker_adapter/README.md) and the [provider v1.15 snapshot](legacy/README.md) preserve the earlier deployment details.
