# Archived Netcup connectivity observer

The provider has retired the connectivity workflow. The observer source and request preserve the bounded checks and host identity used by the historical jobs. The results describe the services and ports at each observation time.

- [Run 45730297532](https://github.com/randogelist/workflows-paradise/actions/runs/45730297532) checked the designated runner and its service and loopback endpoints. Its [receipt](last-observation.json) records the source revision and request identity.
- [Run 45738246284](https://github.com/randogelist/workflows-paradise/actions/runs/45738246284) recorded HTTP 200 and matching health identities for the dummy API and binary store. The [health observation](../dummy_lab/last-health-observation.json) describes that run.

The [pinned observer guide](https://github.com/randogelist/workflows-paradise/blob/b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555/API/Docker_adapter/recovery/README.md) documents the original probes and the limits of their evidence.
