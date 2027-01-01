---
name: start
description: Explain how to activate Slash Native, its actual capabilities, and safe coexistence with a prior Slash installation.
disable-model-invocation: true
---
# Slash Native — start here

This plugin provides Slash's engineering agent and fresh critic, five companion workflow skills, and the same local runtime as the Windows preview. The full runtime requires a local Windows Claude Code session with Python 3.13 and a configured dedicated Projects folder. Chat can explain these workflows, but cannot run the local engine, its menu, or its Academy. Never invent tokens, grades, hook status or verification.

If the owner already installed standalone Slash, do not install over it or switch the default agent. In a new configured project session, select the existing @slash and type /slash:menu. The new plugin has its own namespaced commands and will not activate its second engine on that computer.

For a new installation: in Claude Code open /plugin, select Installed, choose Slash Native, then Configure. Select a dedicated parent of individual projects, not the user home or system folder. Open a new local project session and select the main agent slash-native:engineer (the plugin-scoped agent, not a worker). Confirm the real hook's SLASH NATIVE READY message. Type /slash-native:menu. If the hook is missing or fails, stop and check Python, plugin configuration, scope and host support. See the included README. No paid services, API keys, model routing overrides or automatic installations.
