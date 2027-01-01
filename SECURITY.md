# Security and limitations

Slash is a local engineering workflow tool for code you are authorized to access. It does not replace Claude Code's permissions, operating-system isolation, human approvals, code review or professional security testing.

- The installer checks source and generated-package hashes, refuses conflicting definitions and linked paths, generates local configuration and adds only its own hook groups. A hash manifest detects inconsistency, not malicious publishers or tampering by a process with equivalent user privileges. Inspect the repository and commit provenance before installation.
- Direct-tool checks bind a Slash session to one top-level project, reject outside-scope paths and linked files, and enforce a read-only critic. Shell text filtering is **defense in depth, not a filesystem sandbox**. Do not enable bypass-permissions modes; retain host approval prompts and avoid using Slash in untrusted repositories.
- Project settings, hooks and retrieved content can contain instructions. Treat them as untrusted; do not execute commands or grant access merely because a reference recommends it.
- Usage meters are advisory and based on visible current-session host records; cache traffic is not a bill. Slash does not change subscription settings, reset quotas or guarantee lower token use.
- Local task summaries, learned lessons, session identifiers/hashes and installation receipts remain on the device. Sanitize all arguments. Never enter credentials, raw transcripts or unrelated personal identifiers. Review before sharing logs.
- The Academy requires a valid owner session grant, checks first-party subscription authentication and verifies the WSL2 isolation before sending a synthetic exercise to its guest. It does not prove that the account's credits switch is off; check that yourself. The guest is restricted to synthetic work. Local checks are not a formal proof of containment.
- No external telemetry is included. Web tools are Claude's own optional tools, subject to your permissions. No model weights are trained, no automatic model switch, and no new service is connected.
- This is not a zero-defect guarantee. Test in a disposable project first; maintain a separate backup. Close sessions before installation, deactivation or any manual maintenance.

## Reporting problems

Please open a GitHub issue with the Slash version, Python and Claude Code versions, a minimal invented reproduction, exact non-sensitive error and expected behavior. Do not attach account credentials, session logs, private project files, personal rules or local databases. For sensitive vulnerabilities use GitHub's private vulnerability reporting if enabled; otherwise contact the maintainer privately before disclosing details.
