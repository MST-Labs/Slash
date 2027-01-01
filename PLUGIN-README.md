# Slash Native for Claude — upload edition

This is the actual Claude plugin format, separate from the existing Windows installer. It includes a real plugin manifest, native engineer and critic agents, commands, skills, eleven hook events, the canonical Slash runtime, ECC reference index, and upstream notices.

## Upload the ZIP

1. Open [Claude Customize](https://claude.ai/customize), then Plugins.
2. Choose Add > Upload plugin, and select **Slash-3.0.1-Claude-Plugin.zip** without extracting it. The .claude-plugin/plugin.json manifest is at the ZIP root.
3. Review the components and enable it if you trust them. This is a local engineering plugin, not a hosted service. Restart Claude Code signed in with the same account (v2.1.273+ supports account sync; the preview targets 2.1.358 or newer for its hook interfaces).

## Existing standalone Slash users

Do not replace your working installation. Slash Native uses a separate scoped name, and its dispatcher is inert for normal and standalone agents. It refuses to activate its own engine where a standalone Slash installation or hooks already exist. Continue selecting the existing @slash in local Claude Code and use /slash:menu. This is not a migration installer. No project defaults, global settings, permanent rules, billing settings or status line are modified.

## First-time users on Windows

Install Python 3.13 (including the Windows py launcher) if not already present. No external API or paid add-on is required. In Claude Code, use /plugin > Installed > Slash Native > Configure and choose your dedicated Projects folder. It must contain individual projects, be separate from the home, Claude configuration, AppData and plugin files, and must not be a junction. This setting becomes the explicit project boundary. Select the main agent slash-native:engineer in a new local session for an individual project. The terminal alternative is claude --agent slash-native:engineer; no custom launcher needed. Wait for the session hook's SLASH NATIVE READY message. Without it, do not start engineering work. The first valid session writes a configuration and private data under %LOCALAPPDATA%\MST Services\SlashPlugin; these are not uploaded or synchronized by Slash. Changing the projects root requires a reviewed migration, not an automatic overwrite.

Type /slash-native:menu for the 12-page local control menu. Other commands: /slash-native:router, /slash-native:budget, /slash-native:project, /slash-native:maintenance, /slash-native:academy. The runtime keeps the standalone version's bounded native review, isolated Academy prerequisites, explicit included-only approval, evidence-ledger and token-meter limits. Python must be available to the hook process; if py cannot launch, the agent must remain unavailable rather than pretend to work. A separate local runtime requires Windows; Chat and Cowork are guide-only in this release. Uploading the package won't switch models, spend money or enable autonomous background training. Normal Claude model usage still applies. Never grant extra credits based on a plugin message.

## Verification and limits

The plugin is generated from the canonical installer sources and checked using the installed Claude Code plugin validator and offline tests. See release verification notes for actual results; a local schema validator is not proof of Claude account-side upload acceptance, real model behavior or another user's computer compatibility. The local scope/tool guards are defense in depth, not an OS sandbox. The plugin cannot enforce a provider quota, guarantee token savings, or train Claude weights. 832 references are indexed documentation, not installed or connected services.

Read [official plugin guidance](https://support.claude.com/en/articles/13837440-use-plugins-in-claude) and [the manifest reference](https://code.claude.com/docs/en/plugins/manifest-reference). To remove, use Claude Customize > Plugins > Slash Native > Remove; restart Code. Removing the plugin does not delete the fixed local SlashPlugin data folder or touch the standalone installation.

MIT for original code; see LICENSE and slash-runtime/licenses.
