# Slash

**A native, evidence-driven engineering agent for Claude Code.**
Developed by MST Services · Windows preview **3.0.1**

Slash is a single engineering agent that draws on an indexed library of 832 ECC references. It plans, works, verifies, improves its first draft and requests one fresh independent criticism before delivery. It is not a swarm, a replacement language model or a subscription bypass.

## What Slash does

| Component | Purpose |
| --- | --- |
| Universal engineering agent | Planning, development, debugging, architecture, research and tests, using the active Claude model |
| ECC reference library | 832 indexed references from ECC 2.2.3; references are inert text, not 832 installed agents |
| AntPath | Locally retrieves relevant expertise, maps files/dependencies, groups compatible work and records verification evidence |
| Adaptive router | Advises which model and effort may suit a task; Claude Code controls the actual selection |
| Token governor | Reads available counters from the current host transcript; optional advisory budget; never asserts unmeasured savings |
| Initial Work quality gate | Draft → improve → one fresh read-only critic → resolve findings → verify → deliver |
| Project ledger and learning | Locally stores minimal scoped, evidence-backed observations and reviewed lessons |
| Academy | Synthetic practice and isolated grading; original work in the current subscription session only after authorization |
| Maintenance | Package hashes, project binding, owner-controlled recovery, no unattended security or billing changes |

```text
User request
    ↓
Slash → local scope and evidence → AntPath → implement / answer
    ↓
Verify → Improve → fresh slash-critic → resolve and recheck
    ↓
Deliver verified result → retain eligible project lesson
```

## Requirements

- Windows 11 with Claude Code already installed and signed in; the host must support custom agents and the documented hook events used here.
- Python 3.13 or newer ([official Python downloads](https://www.python.org/downloads/windows/)).
- A folder containing your individual projects. Choose a dedicated projects directory, not your whole user profile, drive or system directory.
- Optional Academy: Ubuntu 24.04 on WSL2 with Python 3, unshare and libseccomp. Tests always refuse unsupported isolation rather than executing candidates on the Windows host. Do not install or configure WSL solely to use the normal agent.

No additional API key, paid connector, package manager or PowerShell launcher is required for Slash's normal runtime. Claude Code model usage still counts toward your own account. Slash will not pay for or enable additional credits.

## Choose the installation format

- **Claude Customize > Plugins > Upload plugin:** download [Slash-3.0.1-Claude-Plugin.zip](https://github.com/MST-Labs/Slash/releases/download/v3.0.1-plugin-preview/Slash-3.0.1-Claude-Plugin.zip), without extracting. This is a true plugin archive with a root manifest. Read [the plugin setup guide](PLUGIN-README.md). Local Windows Claude Code needs Python 3.13 and an explicitly configured Projects folder; Chat/Cowork remain guide-only. An existing standalone Slash stays active and is not migrated.
- **Standalone Windows installation:** download the [verified installer ZIP](https://github.com/MST-Labs/Slash/releases/tag/v3.0.1-preview.1) and follow the instructions below. Do not upload that ZIP to Claude's plugin page.

## Installation (Windows, fresh install only)

1. Download this repository from GitHub using **Code → Download ZIP** and extract it, or clone it with Git. Do not run a downloaded script until you have reviewed the source and confirmed its provenance.
2. Close running Claude Code sessions. Open the extracted folder in File Explorer. In its address bar type `powershell` and press Enter to open PowerShell in that folder. This one-time installation shell is **not** a launcher for Slash.
3. Check Python: type `py -3.13 --version` and press Enter. If unavailable, install Python from the official website or use the verified Python 3.13+ executable.
4. Type the commands below. Replace `C:\Work\Projects` with the real existing folder which contains your projects. The installer will not silently install over an existing Slash or conflicting agent.

```powershell
py -3.13 -B install.py check-source
py -3.13 -B install.py install --projects "C:\Work\Projects"
py -3.13 -B install.py verify
```

Expected results: verified source, installed hooks and definitions, then verified installation. The installation generates machine-specific paths and a private receipt on your computer. It does not import any old project or private memory.

5. To opt one existing project into Slash, type (replace the example path):

```powershell
py -3.13 -B install.py enable "C:\Work\Projects\MyProject"
```

6. Open that project in Claude Code and start a **new session**. It should show `@slash`. Type `/slash:menu` and press Enter. No separate program needs to stay open. The local menu is handled by a hook; some host interfaces display a notice that a hook stopped the message. This is expected, not a model failure.

Existing instructions, model, unrelated hooks, status line and permissions are preserved. Other projects are not automatically opted in. Run the enable command for each new eligible project. See [Claude Code custom agents](https://code.claude.com/docs/en/sub-agents) and [hooks](https://code.claude.com/docs/en/hooks).

## Commands

| Command | What it does |
| --- | --- |
| `/slash` or `/slash:menu` | Opens the overview and 12 menu pages |
| `/slash:menu capabilities` | Reference inventory and lookup |
| `/slash:menu router` | Observed model and routing advisory |
| `/slash:router <task>` | Suggested model/effort, without switching the host |
| `/slash:menu antpath` | Workflow statistics and measured evidence |
| `/slash:menu tokens` | Available host usage counters and advisory budget |
| `/slash:budget 50000` | Set a soft session budget, not a hard usage limit |
| `/slash:budget clear` | Clear the session budget |
| `/slash:menu project` | Current task and acceptance checks |
| `/slash:menu tools` | Local reference inventory; actual MCP access must be checked separately |
| `/slash:menu lessons` | Verified project lessons |
| `/slash:academy` | Practice and training overview |
| `/slash:menu quality` | Improvement and fresh review state |
| `/slash:maintenance` | Verify managed installation |
| `/slash:menu settings` | Host controls and recovery guidance |

Academy authoring is optional. Verify **Usage Credits OFF** and **Fast mode OFF** in your Claude account/session before typing the exact command `/slash:academy authorize included-only`. The grant is short-lived and scoped. It does not alter billing; the host may still consume included usage. Training won't proceed if the isolation or authentication checks fail. Use `/slash:academy train one` for one exercise. Never supply production source or secrets to the synthetic lab.

## Disable and deactivate

Close Claude Code sessions first. Disable each project selected earlier:

```powershell
py -3.13 -B install.py disable "C:\Work\Projects\MyProject"
py -3.13 -B install.py uninstall
```

This deactivates the installed agent, commands, skills and exact Slash hook entries while preserving unrelated settings, the verified runtime and local learning data. It refuses to remove changed definitions or active project defaults. This preview deliberately refuses to overwrite a previously retained installation or receipt; inspect existing files before reinstalling. If an install fails part way through, stop rather than repeatedly running it; retain its receipt and ask for help with the exact error. Do not delete the user's entire Claude configuration folder.

## Testing and privacy

Run the offline test suite with:

```powershell
py -3.13 -B -m unittest discover -s tests -v
```

See [Release verification](RELEASE-VERIFICATION.md) for what has actually been checked, and [Security and limitations](SECURITY.md) for what has not. Slash does not include credentials, user instructions, live records, personal learning databases, chat transcripts or private project code. The local indexed corpus is attributed to ECC and its upstream authors; see [third-party notices](package/slash-runtime/licenses/NOTICE.txt) and accompanying licenses. This is independent of Anthropic and ECC; there is no official affiliation or endorsement.

## License

Slash's original code and documentation are licensed under the [MIT License](LICENSE). Third-party ECC material remains subject to its respective upstream licenses and [notices](package/slash-runtime/licenses/NOTICE.txt).

## Status

This is a **Windows preview**, not a claim of flawless autonomy or guaranteed token savings. Native Claude Code behavior was demonstrated on the original 3.0 foundation, and the portable build passed offline entry-point tests. A real Claude Code model session with this exact portable package on an unrelated user's laptop has not yet been verified. See the release evidence before relying on it in production.
