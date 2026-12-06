# Dashboard icons

The shared Keycloak client component publishes `dashboard.icon` from `KEYCLOAK_DASHBOARD_ICON`.

Homer image entries retain their filenames from [homarr-labs/dashboard-icons](https://github.com/homarr-labs/dashboard-icons/tree/a3b1928ca23eb004d33577c7473474aeb0d58bef), pinned by commit in the client URLs.

Homer Font Awesome entries use the corresponding SVGs from [Font Awesome Free 6.7.2](https://github.com/FortAwesome/Font-Awesome/tree/6.7.2/svgs/solid), licensed under CC BY 4.0 (see `fontawesome-license.txt`). Fill is set to the dashboard blue so standalone images work in both themes. WIP Studio uses the music glyph because it had no Homer entry.

`modelhub.svg` preserves the old Homer custom icon, with its stroke set to dashboard blue. `miru.svg` comes from [Miru 1.10.1](https://github.com/hononeko/miru/blob/1.10.1/web/static/favicon.svg), which had no Homer entry.

The ConfigMap mounts these small static files at `/app/web-dist/icons`; clients use absolute `https://home.mirceanton.com/icons/...` URLs. The dashboard icon keeps its application default. Dagu retains its original public GitHub avatar URL.
