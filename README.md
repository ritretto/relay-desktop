# Relay
A Windows GUI for a personal Telegram-to-Discord bridge. No terminal required for the built executable.

## Quick start
1. Download and extract Relay-Windows.zip from [Releases](https://github.com/ritretto/relay-desktop/releases), then open Relay.exe.
2. Create Telegram API credentials at https://my.telegram.org/apps and a Discord application/bot at https://discord.com/developers/applications. Invite the bot to a small private server you share with it, and allow direct messages from server members.
3. In Discord enable Developer Mode, copy your own User ID, and paste your bot token, User ID, Telegram API ID and hash into the Connection tab.
4. Choose Save, then Sign into Telegram. Enter your own Telegram phone, login code and 2FA password in the local app prompts only.
5. Select the private chats you want, save the filter, then Start. A separate Test Discord button sends a test DM only after confirmation.
6. Reply to a forwarded message using Discord's native Reply. Ordinary unthreaded messages are not sent back. Stop before closing the app.

The interface is in Russian. The initial filter allows no chats. Messages are not copied from history; groups, channels, service, protected and self-destructing messages are excluded. Incoming messages may be forwarded to Discord only while the bridge is running. The app keeps credentials and session files in %LOCALAPPDATA%/RelayBridge, outside the repository. Tokens and Telegram sessions are sensitive; never share or commit them. The user is responsible for observing the privacy and terms of both platforms. Do not use this tool to monitor someone else's account.

## Source
Python 3.11+, Tkinter, Telethon, httpx, discord.py, SQLite. `relay_app.pyw` is the entry point. Dependencies in requirements.txt. The Windows GitHub Actions workflow builds a GUI executable with PyInstaller and uploads an artifact; create a release with the tested executable. Local manual source development: install dependencies in a virtual environment, then run python relay_app.pyw.

`demo/index.html` is a standalone interactive visual concept, with fictional contacts, fake metrics and browser-local settings. It does not connect to messaging accounts. The Windows application is the actual relay interface, not that simulation.

No live account test is performed by the build workflow. Development uses unit tests and a GUI smoke test; validate on your own accounts before publishing or making production claims.


[Russian instructions](README.ru.md).

Windows preview: the source and executable are experimental. The desktop interface has been tested offline, but the end-to-end GUI login and delivery flow has not yet been verified against live accounts.
