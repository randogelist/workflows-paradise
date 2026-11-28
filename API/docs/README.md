# Native Swagger UI

The standard Swagger UI renders the five-operation API blueprint directly from
the canonical API/spec/openapi.json file. The documentation lives on Netcup at
the user's existing randogelion.xyz hostname, independently of ChatGPT Sites.

Intended routes:

- GET /docs and /docs/ — Swagger UI.
- GET /openapi.json — canonical OpenAPI bytes.
- GET / — redirect to /docs.

Swagger UI is pinned to swagger-ui-dist 5.36.0. Its JavaScript and CSS load from
jsDelivr; the browser retrieves the specification from the same origin.

The current production OpenAPI contract is a proposal. Deployed DUMMY, Test02,
Test03, and archived smoke APIs use distinct payloads. Submission is disabled
in this inspection UI. Rendering the schema does not activate those operations
or establish runtime compatibility. Existing API handlers and frozen cohorts
must remain unchanged.

Deployment must first observe the current native HTTPS configuration, validate
the exact new configuration, retain its previous bytes, and verify the served
OpenAPI SHA-256. All Lean execution and kernel audits remain Netcup-only; this
documentation change requires neither.

## Native deployment

The authenticated root relay operation DEPLOY_API_DOCS installs the separate
spinal-api-docs-https.service using the existing Caddy executable. It preserves
/etc/caddy/Caddyfile and all API/compiler services. The new frontend serves only
GET/HEAD documentation routes, redirects the site root to /docs, and returns404
for other routes. Exact source files, HTTPS response hashes, trusted TLS, DNS and
service state must match before the relay reports docs_deployment_verified.

A failed first install stops and disables only the new owned documentation unit.
The candidate and failure report remain under /opt/spinal/api-docs. No unrelated
service is disabled. Current deployment status must be read from retained evidence;
source preparation and mock tests alone do not establish availability.
