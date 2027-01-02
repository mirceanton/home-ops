# Skill: Keycloak App Access Control

How an app's users are granted access through Keycloak, which moving parts enforce it, and what to change when
adding, renaming or removing an app or a group.

## Mental model

**Access is a client role, not a group.** Each app has a client role `access` on its own Keycloak client. A
`KeycloakGroup` (one per namespace) is only the thing that _grants_ that role to its members. Never write a
group-membership check into an app or gateway policy when a role check is possible — the group is the grant path,
not the requirement.

```text
User ──member──▶ KeycloakGroup (e.g. `band`, `media`, `tools`)
                     │  KeycloakRoleMapping
                     ▼
       client role `access` on client `<app>` (e.g. `wipstudio.access`)
                     │  effective roles in the access token
                     ▼
   allowed: per-app Keycloak browser flow + gateway authorization
```

Group membership is expanded into the user's effective roles by Keycloak, so the `resource_access.<clientId>.roles`
claim already reflects groups. Group and role are two views of the same grant; the role is the one to check.

## Realm and operator references

- Current realm: `ClusterKeycloakRealm` **`homelab-utils`** → Keycloak realm `Homelab` on the utils Keycloak
  (`https://auth.home.mirceanton.com`). The old NAS realm is the cluster-scoped `homelab` resource, kept until it is
  decommissioned.
- `clusterRealmRef.name`, `clientRef.name` and `groupRef.name` are names of **Kubernetes CRs**: cluster-scoped for
  the realm, namespace-local for clients/roles/groups. They are not Keycloak display names.
- Group references are namespace-local, which is why the `KeycloakGroup` lives next to the app in
  `apps/<namespace>/keycloak-group.yaml`.

## The `keycloak-client` Helm chart

Each app gets its Keycloak resources from the `keycloak-client` chart in
[mirceanton/helm-charts](https://github.com/mirceanton/helm-charts/tree/main/charts/keycloak-client), in its own release
`<app>-keycloak`. `nameOverride: <app>` sets the base name of everything below.

| Values              | Creates                                                                                 | Names                                                |
| ------------------- | --------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| always              | `KeycloakClient` + OIDC client Secret                                                   | client `<app>`, secret `<app>-oidc-secret`           |
| `access.enabled`    | `KeycloakRole` (`access` on the client) + `KeycloakRoleMapping` (role → `access.group`) | role `<app>-access`, mapping `<app>-access-<group>`  |
| `loginFlow.enabled` | `KeycloakAuthenticationFlow`, bound to the client; direct grants are turned off         | flow `<app>-browser`, aliases `<app>-browser-*`      |
| `gateway.enabled`   | `Backend`, `BackendTLSPolicy` and a `SecurityPolicy` with login and role check          | `<app>-keycloak`, `<app>-keycloak-tls`, `<app>-oidc` |

Only set `client.id` when the Keycloak client id must differ from the app name. `access.users` grants the role to single
`KeycloakUser` resources instead of, or next to, a group.

## Wiring

Add `app/keycloak-client.helm-release.yaml` and list it in `app/kustomization.yaml`:

```yaml
---
# yaml-language-server: $schema=https://k8s-schemas.mirceanton.com/helm.toolkit.fluxcd.io/helmrelease_v2.json
apiVersion: helm.toolkit.fluxcd.io/v2
kind: HelmRelease
metadata:
  name: <app>-keycloak
spec:
  interval: 10m
  chart:
    kind: OCIRepository
    spec:
      url: oci://ghcr.io/mirceanton/helm-charts/keycloak-client
      ref:
        tag: <version> # same as the other apps
      layerSelector:
        mediaType: application/vnd.cncf.helm.chart.content.v1.tar+gzip
        operation: copy
  driftDetection:
    mode: enabled

  values:
    nameOverride: <app> # also names the Keycloak client and its Secret
    app:
      host: <hostname> # only if it isn't <app>.home.mirceanton.com
    client:
      name: <display name>
      description: <short description>
      redirectPaths: [/auth/callback] # the app's own callback; leave out if only the gateway logs in
    dashboard:
      enabled: true
      icon: <icon URL>
    access:
      enabled: true
      group: <group> # KeycloakGroup CR in the same namespace
    loginFlow:
      enabled: true
    gateway:
      enabled: true # only if the app has no login of its own
```

If both the gateway and the app log in, list both callbacks in `client.redirectPaths` (see WIP Studio below).

In `app.ks.yaml`, depend on the realm:

```yaml
spec:
  dependsOn:
    - name: keycloak-homelab
      namespace: security-system
```

Deleting the release, or one of its resources, also deletes the counterpart in Keycloak, including the client and its
secret.

## The namespace group

One `KeycloakGroup` per namespace, at `apps/<namespace>/keycloak-group.yaml`, included in the namespace-level
`apps/<namespace>/kustomization.yaml`. Do not put the group in the app's own kustomization.

```yaml
apiVersion: keycloak.hostzero.com/v1beta1
kind: KeycloakGroup
metadata:
  annotations:
    kustomize.toolkit.fluxcd.io/prune: disabled
  name: <namespace> # same name as the namespace, e.g. band
spec:
  clusterRealmRef:
    name: homelab-utils
  name: <namespace>
  definition: {}
```

The operator only creates the group. Users are assigned in the Keycloak UI. The `prune: disabled` annotation
preserves the group and its memberships if Flux ownership moves (same CR name).

## Enforcement layers

1. **Keycloak login (per app, strongest).** `loginFlow.enabled` binds a copy of the browser flow
   (`<app>-browser`) as the client's browser flow override. After both the SSO-cookie and username/password paths it
   runs `conditional-user-role` for `<clientId>.access` and denies users without it. It also disables the direct password
   grant (which skips the browser flow).
2. **Gateway.** `gateway.enabled` creates a `SecurityPolicy` that allows only tokens whose
   `resource_access.<clientId>.roles` contains `access`:

   ```yaml
   authorization:
     defaultAction: Deny
     rules:
       - name: <app>-access
         action: Allow
         principal:
           jwt:
             provider: keycloak
             claims:
               - name: resource_access.<clientId>.roles
                 valueType: StringArray
                 values: ["access"]
   ```

3. **App-level (only when the app cannot check roles).** Apps that cannot authorize on a token role — Grafana,
   Home Assistant — check the `groups` claim instead (e.g. `OPENID_REQUIRED_GROUP`). For those apps group membership
   _is_ the effective requirement. Apps that can be role-gated at the gateway should not also require a group.

Removing a user from a group (or removing the role) does not revoke existing app sessions; it takes effect on the
next login (and on access-token expiry at the gateway).

## Worked example: WIP Studio (`apps/band/wipstudio`)

- Both the gateway and the app log in with the same client, so `client.redirectPaths` lists both callbacks.
- Client `wipstudio`, client role `access` → `wipstudio.access`.
- Group `band` (`apps/band/keycloak-group.yaml`), `access.group: band` → mapping `wipstudio-access-band`.
- Gateway requires `resource_access.wipstudio.roles: ["access"]` (`gateway.enabled`).
- The app does **not** set `OPENID_REQUIRED_GROUP`: it is role-gated at Keycloak and the gateway, so `band` membership
  is only how a user gets the role.
- Response for `groups` uses bare names (`full.path: false` on the `groups` client-scope mapper), so a claim value is
  `band`, not `/band`.

## Adding access to a new app (checklist)

1. Add `app/keycloak-client.helm-release.yaml` with `access` and `loginFlow` enabled, and list it in
   `app/kustomization.yaml`.
2. Make the Flux `Kustomization` depend on `keycloak-homelab`.
3. Ensure `apps/<namespace>/keycloak-group.yaml` exists, has the prune-disabled annotation, and is listed in the
   namespace-level `kustomization.yaml`.
4. Gateway: set `gateway.enabled` if the app has no login of its own. Use `gateway.route.sectionName` to protect a single
   route rule (see `apps/finance/firefly`).
5. Do not add an app-level group requirement unless the app cannot check roles.
6. Add users to the namespace group in the Keycloak UI.

## Renaming or moving a group

- Update `access.group` in every app in the namespace and move/rename the `KeycloakGroup`.
- Changing `spec.name` creates a different Keycloak group: **memberships are not carried over**. Re-add users
  afterwards. The prune annotation only protects a CR whose Kubernetes name stays the same.

## Inspecting the wiring

```bash
kubectl get keycloakclient,keycloakrole,keycloakrolemapping,keycloakgroup -A
kubectl get keycloakauthenticationflow -A
```

To confirm what a user receives, decode their access token and look for `resource_access.<clientId>.roles` (should
contain `access`) and `groups` (bare group names). A missing `resource_access` block means the client's default
scopes do not include `roles`; a missing `groups` claim means the `groups` scope is not assigned to the client.
