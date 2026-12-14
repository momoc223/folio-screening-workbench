# Security review and release checks

## Scope

This is a code and configuration review with targeted tests against the portfolio application. An independent penetration test, operational risk assessment and certification remain outside scope. The [administration guide](deployment.md) covers backup, encryption at rest, secrets, retention, TLS and identity setup.

| Area | Implemented and checked | Residual concern |
|---|---|---|
| Access | Server-side roles on HTML and API operations, active-account checks, reviewer separation and session revocation on access changes. Tests cover auditor restrictions, self-approval and shared-case decisions. | Use distinct accounts. A local administrator can change roles and configure approval for future cases. |
| Credentials | New passwords require 15–256 characters. Argon2id hashes use individual salts. Five failed attempts lock a known account for five minutes. A separate limit allows 40 attempts per client per five-minute window. | Existing hashes remain valid. Multiple users behind one address can share a limit. Add central MFA, abuse monitoring and upstream rate controls. |
| Sessions | Opaque random tokens with server-side SHA-256 digests and eight-hour expiry. Sign-out deletes the session. HttpOnly, SameSite Strict and Secure in Compose. | Local HTTP is for loopback demonstration. Protect browser and operating-system access. There is no separate idle timeout. |
| CSRF | POSTs check origin and Fetch Metadata. Cross-site forms and untrusted origins are rejected. In deployment mode a missing origin requires same-origin metadata or a custom header from a non-browser client. Tests cover missing and hostile origins, Secure cookies and HSTS. | Preserve browser headers and the exact public origin. Do not add permissive CORS. |
| UI and uploads | Jinja auto-escaping, bound SQL parameters, typed validation, upload checks and spreadsheet formula protections. CSP restricts content to the application origin. No framing, MIME sniffing or referrer disclosure. Caddy limits requests to 16 MB. | Restrict exports and secure any locally downloaded files. |
| Identity | A local HTTP identity service exercised discovery, authorization code, S256 PKCE and RSA signature verification. Six scenarios include a valid subject, wrong issuer, bad audience, expired token, incorrect nonce and unmapped subject. Callback replay was rejected. | Real tenants and SAML brokers need integration tests. Keep `FOLIO_OIDC_TEST_LOOPBACK` unset outside tests. |
| Provider data | The selected yente service receives query fields. Demo and vendor simulations run locally. The service URL is operator-configured and redirects are disabled. Provider errors omit upstream bodies. | Approve outbound destinations, licence terms and permitted data transfers. Keep credentials out of URLs. |
| Database | Separate PostgreSQL owner and runtime role. Row mutation triggers protect historical evidence. Runtime grants restrict writes. Signed audit checkpoints are optional. | Database owners and host operators have privileged access. Encrypt volumes and protect backups separately. |
| Dependencies | `pip-audit` checked all 40 pinned Linux Python 3.12 runtime packages. It reported zero known vulnerabilities at review time. | This covers published advisories available to the scanner. Scan images, OS packages and refreshed dependencies separately. Pins lack artifact hashes. |

## Authentication for API clients

Use a dedicated named account with the least required role. Over HTTPS send a form-encoded `POST /login` with `username` and `password`. A successful login sets a session cookie and responds with a redirect. Retain the cookie in a protected session and send it on subsequent requests. Non-browser clients without an Origin header should include `X-Folio-Request: 1` on every POST including sign-in and logout. The header provides CSRF protection only. Submit JSON to `/api/v1/search` and end the session with `POST /logout`. Avoid HTTP tracing with real credentials or subjects.

The public readiness check and OpenAPI definition expose service metadata. Restrict network access at the proxy as appropriate. Caddy overwrites `X-Folio-Client` in Compose. Enable `FOLIO_CADDY_PROXY=1` only when the application is reachable exclusively through that trusted proxy. A direct installation should use the peer address.

## Verification record

Linux with Python 3.12 passed 145 automated tests. A second run passed 39 selected tests against PostgreSQL 16.2 with isolated schemas. The latter are a subset. A native PostgreSQL drill ran migrations and granted the runtime role, then created a search, linked case and PDF using that role. A custom dump restored into a second database contained one search, two case members and one report.

Compose configuration and Caddy syntax were validated. The full container stack, paired backup helper, live TLS certificate issuance, Windows runners, managed encryption and external identity providers still need environment-specific execution. The CI definition installs and tests on Windows and Ubuntu with Python 3.11 and 3.12, replays the guard and runs the demo startup probe. The Linux deployment job starts Compose, checks local HTTPS and exercises the paired restore. Its test client accepts a local certificate for that isolated check. The automated suite emits a Starlette deprecation warning about its HTTP test client.

Repeat the deployment dependency scan in a tooling environment with `pip-audit --disable-pip --no-deps -r deploy/requirements-linux-py312.txt`. For a PostgreSQL test run install `.[test,deploy]`, set libpq connection variables to a disposable, empty database with schema creation rights, then set `FOLIO_TEST_POSTGRES=1` and run the following from the root in a POSIX shell.

```sh
python -m pytest -q tests/test_phase4*.py tests/test_phase5.py tests/test_oidc.py tests/test_phase2_web.py
```

## Optional signed checkpoints

A separate operator can read the audit rows in ID order, chain each canonical row into a running SHA-256 digest and sign the count, final ID, digest and timestamp with Ed25519. This operates on demand. Database writes do not require a signing key. The verification test permits later additions and rejects an altered prefix and a different public key.

Run from a restricted operator environment with read access to the intended workflow database. Set `SCREENING_HOME` for SQLite or `FOLIO_DATABASE_BACKEND=postgres` and libpq variables for PostgreSQL. Use externally provisioned PEM keys in a restricted location. The signing command accepts an unencrypted Ed25519 private PEM, so mount it only for the operation. Keep the public key and dated checkpoints independently protected, outside the database and repository.

```sh
python -m screener.checkpoint sign /secure/signing.pem /archive/audit-001.json
python -m screener.checkpoint verify /secure/public.pem /archive/audit-001.json
```

Verify the most recent trusted checkpoint before signing the next and after restoration. Investigate verification failures before issuing a replacement. Changes before the first signature or beyond the latest checkpoint have no external anchor. Key compromise, replay of an older valid checkpoint and replacement of the trusted public key are operator risks.

[OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) · [Password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
