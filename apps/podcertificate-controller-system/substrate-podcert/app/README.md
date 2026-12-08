# Substrate pod-certificate signer

Signs Kubernetes PodCertificateRequests for the three `*.podcert.ate.dev`
signers (pod identity, service DNS, postgres client certificates) that
Substrate's mTLS identity layer depends on. It holds CA private keys, so it
runs in its own namespace with the pools annotated `prune: disabled`.

The three `*.secret.sops.yaml` files are the durable source of truth for the
signing pools. They were generated offline with the upstream `localca`
implementation from Substrate and encrypted with this repository's SOPS/age
rule. The private keys exist only inside the encrypted `stringData` fields.

## Restore

1. Restore the repository and its `age.key` from protected backups.
2. Reconcile `substrate-podcert`; Flux decrypts and creates the three Secrets
   before the controller can become ready.
3. Keep the encrypted Secret manifests and age private key backed up together,
   with the age key stored separately from source control.

Do not delete or regenerate any pool Secret during ordinary reconciliation or
recovery. Replacing a pool changes its root of trust and strands certificates
issued under the old root. Rotation must retain old and new roots together
through trust propagation and certificate expiry, then remove the old root
deliberately. The current roots expire **2027-12-08**; schedule rotation
before expiry.
