# Substrate runtime

The runtime uses the dedicated `kagent-snapshots` Garage bucket, with a scoped
read/write key in the `Kagent Substrate Snapshot Storage` 1Password item.
Both storage clients use `us-east-1` and path-style S3 access. The atelet chart
has a literal endpoint; the control-plane plugin gets it from the Secret. Keep
these settings consistent. The Streamarr Harness stores snapshots under
`s3://kagent-snapshots/kagent/`.

The credential provider's cluster-wide Secret binding is removed. Its Role in
`ai` grants access only to explicitly named agent credential Secrets.

The kagent API uses insecure authentication. Its UI has no HTTPRoute and ingress
policies admit only the UI, the controller itself, and Substrate egress to the
controller. Port-forward access remains available to Kubernetes-authorized
operators. Do not expose either service without configuring authentication.

The Kubernetes service-account issuer and CNPG CA are environment-specific. The
database README describes CA distribution and rotation. Snapshot credentials
and database DSNs are injected as environment variables and require a rollout
after rotation. The signing pools are SOPS-encrypted; retain the age key and
follow the identity directories' rotation instructions.
