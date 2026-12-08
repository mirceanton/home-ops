# kagent database stage

This stage creates a dedicated CNPG database in
`ai`, with 5Gi data and 2Gi WAL volumes, and uses the existing
`Garage HomeOps Backups Key` backup item and `home-ops-cnpg` bucket. The shared
component restores an existing backup under that name, or seeds a new one.
Backups of the bootstrap-only database must not be mistaken for completed
application setup.

## Credentials and bootstrap

The 1Password item `Kagent PostgreSQL` holds four independently generated,
non-empty password fields `kagent_owner_password`, `kagent_readwrite_password`,
`substrate_owner_password`, and `substrate_readwrite_password`. Do not store
passwords in Git. ESO generates application URIs with percent-encoded
passwords. The kagent Secrets are in `ai`; this assumes the future kagent chart
will also be installed in `ai`. Substrate Secrets are in `ate-system`.

The setup Job uses the CNPG-generated superuser Secret, verifies CNPG TLS, and
runs the unmodified upstream v1.0.1 and v1.0.0 SQL from a generated ConfigMap,
using psql `\getenv` and one transaction per project. Passwords are not placed
in process arguments or intentionally printed; psql output is suppressed and
the session disables PostgreSQL statement/error-statement logging. The SQL rejects incompatible
existing role attributes or schema ownership instead of replacing them. Review
database audit extensions, proxies, and logging configuration before enabling
this: they can bypass session logging settings and capture expanded SQL,
including passwords.
Restrict access to the setup Secret, Job, and database administrator Secret.

Flux waits for the Job before the substrate-secrets stage; future kagent and
Substrate releases must depend on the appropriate stages. Verify readiness and
that both upstream schemas exist before enabling either client. A successful
Flux build is not proof of connectivity or successful SQL execution.

## CA and chart integration

Both clients use `verify-full` with `/run/postgres-ca/ca.crt`. The hostname
`kagent-postgres-rw.ai.svc` must match the CNPG server certificate. For the
kagent controller mount only the `ca.crt` key of `kagent-postgres-ca` at
`/run/postgres-ca`, using the chart's controller volumes and volumeMounts.
Never mount or copy the generated CA's private key into an application pod.

Substrate 1.0.0 does not expose a CA mount value. Add the following to the
future Substrate HelmRelease (not this database stage):

```yaml
postRenderers:
  - kustomize:
      patches:
        - target:
            group: apps
            version: v1
            kind: Deployment
            name: ate-api-server
          patch: |
            apiVersion: apps/v1
            kind: Deployment
            metadata:
              name: ate-api-server
            spec:
              template:
                spec:
                  containers:
                    - name: ate-api-server
                      volumeMounts:
                        - name: postgres-ca
                          mountPath: /run/postgres-ca
                          readOnly: true
                  volumes:
                    - name: postgres-ca
                      secret:
                        secretName: substrate-postgres-ca
                        items:
                          - key: ca.crt
                            path: ca.crt
```

The chart's rendered Deployment and container names were checked for 1.0.0.
The patch and actual client TLS behavior still need an integration test. The
`server_ca_pem` field in `Kagent PostgreSQL` must contain the **public** CA
certificate copied from the `ca.crt` key of `ai/kagent-postgres-ca` after CNPG
starts. The `ate-system` ExternalSecret mirrors only that public field. Check
the certificate fingerprint out of band and refresh this field during CA
rotation, including any required overlap; otherwise connections fail closed.
This manual CA distribution is not an automated rotation solution.

## Rotation and limitations

ESO updates the setup and consumer Secrets independently; updating passwords
is **not atomic** with PostgreSQL or across namespaces and may interrupt
connections. Coordinate a maintenance window: stop consumers, update the
1Password fields, wait until all ESO Secrets have refreshed, then change the
setup Job pod-template metadata in Git to force Flux to recreate the Job and
wait for it to complete before restarting consumers. No password rotation
should be considered complete until both setup transactions succeed. The Job
does not automatically rerun on secret changes. Do not delete database roles,
schemas, or data to resolve conflicts.

The component does not install pgvector, which kagent long-term memory requires.
The setup Job and verified TLS connections were tested on the home cluster.
Test backup and restore before relying on them for disaster recovery.
