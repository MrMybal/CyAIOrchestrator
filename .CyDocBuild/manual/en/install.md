---
id: install
title: Installation & lifecycle
description: Install, start, update and close the application.
section: Getting started
parent: start
order: 1
revision: 2
---


1. Download the Windows installer from the project’s GitHub Releases and run it. For portable versions, keep the entire directory including _internal.
2. Ensure Microsoft Edge WebView2 is available. Open CyAI from its shortcut. English is the default unless a language was already saved.
3. Configure a connector or install a local engine and model. Large model weights and optional runtimes are downloaded separately.

Closing the desktop window hides it in the Windows notification area. Double-click its tray icon to reopen it. Quit stops the service started by that instance, with confirmation when work is active. A separately started service remains independent. Closing a browser tab does not stop the service or its missions.

Application data is separate from program files. Stop work and create a backup before updating; back up project folders separately. Install the new version and check the sidebar version. The Windows executable is currently unsigned.

```callout
{"type": "info", "title": "Keep in mind", "body": "Source mode requires Python 3.11+. Start with python -m cyai, or python -m cyai.desktop for the desktop window. The default service address is http://127.0.0.1:8766. A changed port also changes client URLs."}
```


## CyInstaller updates {#updates}

Starting with 0.2.67, managed desktop installations use CyInstaller for update checks, signatures, downloads, replacement and rollback. Open **Settings → Windows application** or **Check for updates** in the tray menu. Opening the CyInstaller window lets you continue working until you accept an update. Active missions still require a normal close decision; stopping them does not undo their effects. Drafts are saved before closing.

For an existing legacy/portable installation, close the old application and run the first offline CyInstaller setup in the separate suggested **CyAIOrchestrator-CyInstaller** directory. Back up configuration and projects first. The old program directory is not removed automatically; the existing configuration pointer and external data locations remain in use. Do not select an occupied destination. A missing engine or installation receipt requires setup/repair; the application does not fall back to its old updater.

A managed launch calls startup, confirms after the interface and local service are ready, and checks automatically at the configured interval. An explicit check ignores that interval. A failed check remains an error. Development builds disable automatic checks. Signed CyInstaller update metadata is separate from Windows Authenticode signing: the EXE is still not Authenticode-signed. Online updates require a signed application release to have been published; local packaging alone does not make a release available online.

## Related chapters {#related}

- [Downloads & optional components](doc:downloads)
- [History, exports & backups](doc:backups)
- [Settings, language & folders](doc:settings)
