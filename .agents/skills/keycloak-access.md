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

## Resources created by the components

| Component                         | Creates                                                                                                     | Names                                                                  |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `components/keycloak-client`      | `KeycloakClient` + OIDC client Secret                                                                       | client `${APP}`, secret `${APP}-oidc-secret`                           |
| `components/keycloak-access`      | `KeycloakRole` (`access` on client `${APP}`) + `KeycloakRoleMapping` (role → `KEYCLOAK_ACCESS_GROUP`)       | role `${APP}-access`, mapping `${APP}-access-${KEYCLOAK_ACCESS_GROUP}` |
| `components/keycloak-access-flow` | `KeycloakAuthenticationFlow` `${APP}-browser`, patches the client's browser flow and disables direct grants | flow `${APP}-browser`, aliases `${APP}-browser-*`                      |

`KEYCLOAK_CLIENT_ID` defaults to `${APP}`; only set it when the Keycloak client id must differ from the app name.

## Wiring in `app.ks.yaml`

```yaml
spec:
  components:
    - ../../../../components/keycloak-client/
    - ../../../../components/keycloak-access/
    - ../../../../components/keycloak-access-flow/ # list after the other two
  postBuild:
    substitute:
      APP: <app> # also names the Keycloak client and its `access` role
      KEYCLOAK_ACCESS_GROUP: <group> # KeycloakGroup CR in the same namespace
  dependsOn:
    - name: keycloak-operator-config
      namespace: security-system
    - name: keycloak-homelab
      namespace: security-system
```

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

1. **Keycloak login (per app, strongest).** `components/keycloak-access-flow` binds a copy of the browser flow
   (`${APP}-browser`) as the client's browser flow override. After both the SSO-cookie and username/password paths it
   runs `conditional-user-role` for `${APP}.access` and denies users without it. It also disables the direct password
   grant (which skips the browser flow).
2. **Gateway.** `components/oidc` (or a hand-written `SecurityPolicy`) allows only tokens whose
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

- Client `wipstudio`, client role `access` → `wipstudio.access`.
- Group `band` (`apps/band/keycloak-group.yaml`), `KEYCLOAK_ACCESS_GROUP: band` → mapping `wipstudio-access-band`.
- Gateway requires `resource_access.wipstudio.roles: ["access"]` (`apps/band/wipstudio/app/oidc.yaml`).
- The app does **not** set `OPENID_REQUIRED_GROUP`: it is role-gated at Keycloak and the gateway, so `band` membership
  is only how a user gets the role.
- Response for `groups` uses bare names (`full.path: false` on the `groups` client-scope mapper), so a claim value is
  `band`, not `/band`.

## Adding access to a new app (checklist)

1. Add the three components to `app.ks.yaml` in order and set `APP` + `KEYCLOAK_ACCESS_GROUP`.
2. Make the Flux `Kustomization` depend on `keycloak-operator-config` and `keycloak-homelab`.
3. Ensure `apps/<namespace>/keycloak-group.yaml` exists, has the prune-disabled annotation, and is listed in the
   namespace-level `kustomization.yaml`.
4. Gateway: use `components/oidc`, or replicate the `resource_access.<clientId>.roles` check in a hand-written policy.
5. Do not add an app-level group requirement unless the app cannot check roles.
6. Add users to the namespace group in the Keycloak UI.

## Renaming or moving a group

- Update `KEYCLOAK_ACCESS_GROUP` in every app in the namespace and move/rename the `KeycloakGroup`.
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
