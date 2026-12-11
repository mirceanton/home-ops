# Navidrome music curator

Ports the music curation part of the Hermes `homelab` persona. Browse the
library, use listening history for inspiration, and build playlists against the
existing Navidrome MCP account. Search and playlist reads run freely. Playlist
creation and edits require approval in the Kagent UI; whole-playlist deletion
has no tool grant. The Navidrome MCP's configured account owns created playlists
and sees its own listening history.

The agent runs `qwen3.8-flash` through AgentGateway. Its JWT grants only the
listed Navidrome tools. Role names use upstream MCP names; the agent allowlist
uses the `navidrome_` prefix added by the gateway. The artist-image sweep is a
separate filesystem job and still runs in Hermes.

To smoke-test in the Kagent UI, ask for a short playlist draft from existing
tracks. Asking to save it should pause for approval on creation, then again
before adding the tracks. If reads are denied after initial deployment, check
role mappings before refreshing `kagent-navidrome-token`: the first token can
be minted before Keycloak has applied the roles.
