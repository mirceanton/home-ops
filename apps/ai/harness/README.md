# A2A Harness (retired)

This directory is retained for recovery and is no longer included in `apps/ai/kustomization.yaml`.
Flux prunes the application and its Keycloak configuration when the parent reconciles. The
Harness-backed Firefly and Navidrome per-user MCP routes are also retired; Hermes continues to
use its separate service-account routes and credentials.

The database cluster, its backup configuration and the credential, session, VAPID and
ClickHouse passwords have been purged from the cluster. Backups in object storage, the
attachments bucket, the 1Password items and the ClickHouse usage data were not deleted.
The `harness_usage` ClickHouse user remains, with logins disabled, as the definer of the
usage materialized views.

The A2A gateway authorization policy remains fail-closed: it only permits the retired Harness
client, rather than opening access to Kagent's insecure A2A endpoint.
