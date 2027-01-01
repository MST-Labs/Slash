# Release verification

This report distinguishes actually completed tests from claims.

| Gate | Result |
| --- | --- |
| Original 3.0 foundation | 28 Python modules compiled; original 55/55 regression checks passed; all 53 managed file hashes matched the installed runtime |
| Portable release | 62/62 unit/integration checks passed on Windows with Python 3.13 (temporary clean profiles; no Claude model calls) |
| Static analysis | Ruff F/E9 checks passed; 32 Python files compiled; no identical production function bodies or identical staged files remained in the structural scan |
| GitHub Actions | Both independent public Windows runs passed on the first published commit; workflow subsequently pins newer official Node 24 actions to avoid the deprecation warning |
| Clean-profile installer | Fresh install, all 12 local menu pages through the real dispatcher, scope denial, project opt-in/out, deactivation, unrelated settings preservation and conflicting-install refusal |
| WSL2 Academy | Attested existing isolated guest; loopback-only, network socket syscalls denied, empty tmpfs, uid 65534, seccomp; an invented authored evaluation produced the expected result |
| Test provenance | Review/receipt fixtures emulate host events and do not claim a real independent model was invoked in the portable test |
| Native host | Original personal 3.0 foundation had a real engineering and independent reviewer trial; this exact portable package has not been tested with a second person's live model/session |
| Token savings | Not established for this portable build; meter counts cache-inclusive traffic and may be partial |
| Cost | No added provider purchases, model calls or paid dependencies were used in these release tests |

The repository intentionally excludes previous experiments, private receipts, user-specific rules, installation paths, credentials, conversation transcripts, learning databases and earlier release archives.

Privacy scan found no actual personal paths in the source; four Windows path examples in ECC references are upstream illustrative placeholders, not user data. The local variant comparison and benchmark receipts are excluded.

Passing tests are evidence for their covered behavior, not a promise of perfect software. Run the documented checks and test a new disposable project before adopting the agent for important work.
