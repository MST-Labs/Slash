# Changelog

## 3.0.1-plugin-preview - direct Claude upload

- Added deterministic plugin packaging with a root manifest, icon, scoped engineer/critic, six skills, seven commands and eleven hooks.
- Reuses the canonical runtime; uses independent local configuration/data and refuses coexistence with an active standalone engine rather than writing global settings.
- Added 18 offline plugin checks, including real subprocess menu routing, synthetic native reviewer receipt, archive hashes, cross-project and owner-only guards, and existing-install refusal.


## 3.0.1-preview — first portable public candidate

- Replaced machine-specific configuration with an explicit projects directory, native interpreter path and generated installation metadata.
- Consolidated project hashing/identity and hook-context formatting, removing duplicate function bodies.
- Combined the two Academy guest code fragments into a normal module; no unresolved guest globals.
- Generated the search index from one authoritative 832-record registry.
- Removed the obsolete separate launch entry point and old measured trial data from the public package; no AMR or external launcher.
- Added safe linked-file refusal and an explicit critic read-only guard.
- Hardened receipt writes, hash checks and fresh-install/uninstall validation.
- Added self-contained Windows tests that install into temporary simulated profiles, exercise all menu pages through dispatch, check conflicts and remove exact hook entries.
- Kept private installation, original development archives and local lesson databases outside the release.
