# Admin and deployment guide

## Choose the store

For a private demonstration, run `py -3 demo.py` on Windows or `python3 demo.py` on Linux. The launcher listens on loopback. The default folder `.screening` holds the SQLite workflow store, journals and source indexes. Set `SCREENING_HOME` to change it. Stop the demo and any watcher before copying the entire directory for backup or upgrade. Restore to a separate empty directory and point the launcher there.

The Compose installation starts a separate PostgreSQL workflow database. Moving v0.4.0 SQLite history into PostgreSQL would require a validated transfer. Preserve the SQLite copy for historical access. Both editions use a local SQLite FTS5 index for candidate retrieval.

## Start Compose

Use a host with Docker Engine, Compose v2 with `--wait` support, Python 3.11+ for admin scripts and encrypted persistent storage. Reserve TCP 80 and 443. Use Linux containers on Docker Desktop. Run commands from the repository root. On Windows, substitute `py -3` for `python` when needed.

1. Prepare encrypted host volumes for the database, index, proxy certificates and secrets. Keep backups on separately protected storage. Provision a DNS hostname that resolves to Caddy. Set `FOLIO_HOST` to the hostname alone in the environment or a private `.env` file, for example `FOLIO_HOST=screen.example.org`. The default `localhost` uses Caddy's local CA. Trust the verified CA on test clients, or configure your organisation's certificate in Caddy. Use an approved public certificate or internal PKI for deployment.
2. Run the setup below. The secret generator creates three independent random values and leaves existing files intact. Protect the host folder with owner-only access. On Windows restrict the NTFS ACL to the operator and container service. The individual files must be readable by the container users. For managed environments substitute secret-manager file mounts at the same paths.
3. Open the configured HTTPS URL. Sign in as **admin** with the value in `secrets/bootstrap_password`. Store this credential securely. Set up a named administrator, verify access and disable the original account from the new account if required. Changing the bootstrap file after setup does not reset an existing password.

```sh
python deploy/init_secrets.py
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps -a
docker compose logs --tail 50 migrate app
```

PostgreSQL 16 initializes the owner and application roles on a new volume. The one-shot migration service runs numbered SQL files, records their SHA-256 checksums, seeds policies, bootstraps the first admin and installs grants. A zero exit for this service is expected. The app verifies installed migrations and uses the limited `folio_app` role. Pending or changed migration files block startup. Never edit an applied migration. Add a new numbered file, test on a restored copy, take a paired backup, stop writes and redeploy with `docker compose up -d --build --wait`. For rollback restore the previous code and its paired backup.

Only the proxy publishes host ports. The app runs as UID 10001 with a read-only root, temporary storage and a writable index volume. Keep one app replica and one worker. Writes use an advisory transaction lock. Caddy replaces the client address header before forwarding. Keep the app port private. The internal Compose network carries plain HTTP and database traffic on one host. Use authenticated encrypted transport for external database or proxy links.

## Operate and supervise

- Check `GET /health` over HTTPS. An available workflow database and readable index return `status=ok` and the release version. A dependency failure returns 503. Check remote provider status independently under **Admin → Provider settings**. Check the worker by monitoring pending rows, last monitoring runs and logs.
- Start with fictional data. After licence review, load the sanctions collection with `docker compose exec app screening refresh --collection sanctions`. For broader PEP coverage select `default`. Schedule that same command with `exec -T` through the host scheduler, or run `screening watch --hours 24` under supervision with the same index mount. Pass the chosen collection explicitly. Ensure a successful publication and check **Admin → Data coverage**. See the [provider guide](providers-trade-monitoring.md).
- In **Admin → Users and case approval**, create distinct analyst, reviewer and auditor accounts. Disable leavers, review existing admin access and set approval for new cases. **Threshold policies** records the author, reason and effective time. **Trade rules** starts empty. Enter reviewed sources, jurisdiction categories and effective context before relying on coverage.
- Gather service errors and health alerts. Keep access logs and HTTP body capture disabled. Limit log access and review diagnostics for sensitive values before sharing them. Investigate partial provider coverage, failed refreshes and abnormal login volumes.

## Back up and restore together

Schedule a maintenance window. Suspend independent refreshes and admin commands. Record the image, release tag, hostname, configuration and secret-manager references separately. The example uses the default project name `folio`. Use a fresh restricted backup directory each time.

```sh
python deploy/backup.py backup backups/release-a --project folio
```

The helper stops the app and proxy, dumps PostgreSQL in custom format, archives the whole index volume including pinned generations, records SHA-256 checksums and starts the services again. Confirm the manifest was written and health returned. Encrypt the backup immediately and keep a protected copy of the manifest separately. Checksums detect corruption. Restore only trusted archives.

Use the same release on an isolated recovery host with free proxy ports, a new project name, empty volumes and separately provisioned secrets. First build the image. Never run both recovered and original monitoring workers against live providers during a drill.

```sh
python deploy/init_secrets.py
docker compose -p folio-recovery build app
python deploy/backup.py restore backups/release-a --project folio-recovery
docker compose -p folio-recovery up -d --wait
docker compose -p folio-recovery ps -a
```

The helper rejects the original project, existing containers, non-empty destination stores, unsafe tar entries and checksum mismatches. It clears restored browser sessions and in-flight OIDC flows. Use a restored account to sign in. Compare source release, audit count, linked case membership and a downloaded archived report against the original. Verify monitoring and batch progress before switching traffic. If recovery fails, retain the original installation and diagnose the failed copy before repeating in a fresh project.

## OIDC sign-in

Register an application with an OIDC provider supporting discovery, authorization code, S256 PKCE, signed RS256 ID tokens and the `openid` scope. For Entra ID choose a tenant-specific issuer from its discovery document. Use the exact issuer and a fixed registered callback of `https://<FOLIO_HOST>/login/oidc/callback`. Set `FOLIO_OIDC_ISSUER` and `FOLIO_OIDC_CLIENT_ID` for Compose. Use a client supporting PKCE with no secret or `client_secret_post`. The application accepts one issuer. Verify a tenant's requirements before onboarding.

For a confidential client, mount the secret as a file. This example also demonstrates an optional yente key. Remove either unused secret, including its environment and mount entries. Save locally as `compose.override.yaml`, outside tracked configuration. Supply the actual files through the operator's secret store.

```yaml
services:
  app:
    environment:
      FOLIO_OIDC_SECRET_FILE: /run/secrets/oidc_client
      OPENSANCTIONS_API_KEY_FILE: /run/secrets/yente_key
    secrets:
      - oidc_client
      - yente_key
secrets:
  oidc_client:
    file: ./secrets/oidc_client
  yente_key:
    file: ./secrets/yente_key
```

1. Recreate services after configuring the issuer. Provision a named local user and role. For SSO users, keep a unique random local password in controlled custody. Local authentication stays enabled. Apply MFA and conditional access at the provider and control fallback access separately.
2. Obtain the verified, case-sensitive `sub` for this issuer and client from a trusted administrator. Bind it using `docker compose run --rm migrate screening bind-oidc analyst01 "verified-subject"`. The mapping is unique per issuer and subject. Email, display name and token role claims never confer rights.
3. Use **Sign in with your organisation**. Check the assigned role and audit event. Disable the account to revoke its sessions. Signing out clears the Folio session. Manage upstream sessions with the identity provider.

For SAML, configure a managed identity broker as the service provider for the corporate SAML IdP. Validate signed assertions, entity ID, audience, destination, time bounds and certificate rollover at the broker. Map a persistent subject to a stable OIDC subject, expose a dedicated OIDC client and follow the binding process above. This path requires broker configuration and integration testing. [OIDC Core](https://openid.net/specs/openid-connect-core-1_0.html)

## Retention and encryption at rest

Under **Admin → Data retention** select 1–3,650 days. The hourly worker removes up to 50 old unstarted uploads per pass (30 days by default) and clears original cells for completed batches after the job and its latest search have passed the configured age (90 days). Expired sessions and sign-in state are also removed. Review change and cleanup events in the audit log.

Normalised identities, search results, decisions, reports, monitoring data, audit events and index files can still contain personal data. Define separate authorised disposal, backup expiry and legal-hold processes before handling sensitive data. Automatic evidence deletion, legal holds and locked storage are outside this release.

Folio depends on storage-layer encryption. Use BitLocker for the Windows host and verify the Docker virtual disk location, or LUKS or managed encrypted disks for Linux. Encrypt database data and WAL, index, temporary space, snapshots, logs and exports. Use separate backup keys, restrict key access and rehearse key recovery. Volume encryption protects offline media. It does not prevent disclosure through a running privileged session.

[Security checks and optional signed checkpoints](security.md) · [PostgreSQL backup documentation](https://www.postgresql.org/docs/16/backup-dump.html) · [Caddy HTTPS](https://caddyserver.com/docs/automatic-https)
