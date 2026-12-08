# Substrate pod-certificate identity

The three `*.secret.sops.yaml` files are the durable source of truth for the
signing pools consumed by `substrate-podcert`. They were generated offline with
the upstream `localca` implementation from Substrate `v1.0.0` and encrypted
with this repository's SOPS/age rule before being retained here. The private
keys exist only inside the encrypted `stringData` fields in this directory.

## Restore

1. Restore the repository and its `age.key` from protected backups.
2. Reconcile `kagent-identity`; Flux decrypts and creates the three Secrets
   before the controller can become ready.
3. Keep the encrypted Secret manifests and age private key backed up together,
   with the age key stored separately from source control.

Do not delete or regenerate any pool Secret during ordinary reconciliation or
recovery. Replacing a pool changes its root of trust and strands certificates
issued under the old root. Rotation must retain old and new roots together
through trust propagation and certificate expiry, then remove the old root
deliberately. Upstream generates these roots with a one-year validity, so
schedule rotation before expiry.

The controller chart is pinned to upstream `substrate-podcert` `1.0.0`.
