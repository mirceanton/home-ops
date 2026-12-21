# Forgejo (retired)

This directory is retained for recovery and is no longer included in `apps/development/kustomization.yaml`.
Flux prunes the application, Keycloak configuration, and VolSync jobs when the parent reconciles.

The Forgejo repositories and SQLite database live on the `forgejo` PVC, which the VolSync
component protects from Flux pruning. The remote backup repository is not deleted by this
change, but scheduled backups stop. Retaining or deleting the PVC and backups requires a
separate data-retention decision.
