# Netcup score experiment API

The authenticated GitHub Actions endpoint controls this fixed Netcup job. GitHub's Actions run ID identifies the CI request. The Netcup service uses one content-bound numerical job ID and keeps its result for read-only observation.

| Operation | Method and repository-relative REST path |
| --- | --- |
| Request a status observation | POST /actions/workflows/netcup-score1081.yml/dispatches with {"ref":"main","inputs":{"operation":"status"}} |
| Start the approved run while the request is enabled | POST /actions/workflows/netcup-score1081.yml/dispatches with {"ref":"main","inputs":{"operation":"start"}} |
| List CI requests and outcomes | GET /actions/workflows/netcup-score1081.yml/runs |
| Fetch the final verified result | GET /contents/API/Docker_adapter/root_admin/score1081/result.json?ref=main with Accept: application/vnd.github.raw+json |

The API base is https://api.github.com/repos/randogelist/workflows-paradise. Normal GitHub repository authentication applies. The status and start dispatch requests use GitHub Actions write permission. An authenticated application can read the final JSON with repository contents read permission. A commit updating the dedicated request file on main also triggers the same workflow. The private Netcup admin credential stays on the designated runner.

The two workers execute fixed stages 1 and 2 concurrently. The binary takes its stage number as its sole variable input. The receipt records a shared monotonic time when both worker PIDs were live. Start and status may be called concurrently by controllers. The content-bound job ID prevents duplicate science submissions. Disabling the request closes numerical submission. Status and the archived result remain available. The numerical tests and decision rules are specified in protocol.md.
