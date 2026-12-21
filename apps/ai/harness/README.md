# A2A Harness (retired)

This directory is retained for recovery and is no longer included in `apps/ai/kustomization.yaml`.
Flux prunes the application and its Keycloak configuration when the parent reconciles. The
Harness-backed Firefly and Navidrome per-user MCP routes are also retired; Hermes continues to
use its separate service-account routes and credentials.

The database cluster, database, backup configuration, scheduled backups, backup credentials,
and connected-app credential encryption key are protected from Flux pruning by their existing
annotations. They remain in the cluster and require a separate, deliberate data-retention
decision. The object storage bucket and ClickHouse usage data are not deleted by this change.
The ClickHouse usage identity is retained because historical materialized views may depend on it.

The A2A gateway authorization policy remains fail-closed: it only permits the retired Harness
client, rather than opening access to Kagent's insecure A2A endpoint.
