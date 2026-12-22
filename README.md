<p align="center"><img src="assets/relay.svg" width="84" alt="Relay logo"></p>
<h1 align="center">Relay</h1>
<p align="center">Your selected Telegram chats, inside a private Discord DM.</p>
<p align="center">
  <a href="https://github.com/ritretto/relay-desktop/releases"><img src="https://img.shields.io/github/v/release/ritretto/relay-desktop?include_prereleases&label=Windows%20preview&color=758cf8" alt="Release"></a>
  <a href="https://github.com/ritretto/relay-desktop/actions/workflows/windows.yml"><img src="https://github.com/ritretto/relay-desktop/actions/workflows/windows.yml/badge.svg" alt="Build and tests"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-249cdd" alt="Windows">
</p>
<p align="center"><a href="https://github.com/ritretto/relay-desktop/releases">Download for Windows</a> · <a href="README.ru.md">Русская инструкция</a> · <a href="CHANGELOG.md">Changelog</a></p>

Relay is a personal desktop utility for forwarding new Telegram private messages into **your own** Discord bot DM, and replying to the original Telegram sender with Discord's native Reply. It runs locally, without a hosted relay server.

![Relay architecture](assets/architecture.svg)

## Features

- Native Russian-language Windows GUI: credentials, Telegram login, filter, start/stop and event log.
- Opt-in chat selection: the initial filter allows no chats. Unselected chats and groups/channels are ignored.
- Reply routing by the message you answered, not the last person to write. Deselecting a chat also disables its reply route.
- Local data directory, masked key fields, and short, actionable error messages.
- Optional opening at Windows login; forwarding still requires a deliberate start.
- A downloadable executable built and smoke-tested on a clean GitHub-hosted Windows runner.

## Getting started

1. In [Releases](https://github.com/ritretto/relay-desktop/releases), download `Relay-Windows.zip`. Extract it and open `Relay.exe`.
2. Create your Telegram app credentials at [my.telegram.org/apps](https://my.telegram.org/apps).
3. In the [Discord Developer Portal](https://discord.com/developers/applications), create a bot and add it to a small private server you share with it. Administrator access is not required. Allow DMs from members of that server.
4. Enable Discord Developer Mode and copy **your own User ID**. Enter your API ID, API Hash, bot token and User ID in Relay. Use the clearly labeled Telegram login button and enter codes only in the local prompt.
5. Select private chats to forward and save. Click Start. The Test Discord button sends a test DM only after confirmation.

To reply, use the native **Reply** action on a forwarded message. Ordinary text in the bot DM is not forwarded. Use **Stop** to end forwarding.

> **Preview release.** Automated tests and executable self-checks passed on Windows. Full GUI login and delivery with live Telegram and Discord accounts are not yet verified. The executable is unsigned; check the SHA-256 in Releases. Never disable system security to run it.

## Privacy

- Only new incoming private messages are handled. Groups, channels, your outgoing messages, service accounts, protected and disappearing messages are excluded.
- Relay may transfer selected text and supported attachments to Discord; use it only on your own accounts, with respect for the other participants' privacy.
- Credentials and session files are stored locally under `%LOCALAPPDATA%/RelayBridge`, without encryption by Relay. Do not share that folder, upload it to GitHub, or paste credentials into issues.
- The event log contains statuses, not message bodies. Run only one bridge for the same account at a time.
- Do not use Relay to monitor someone else's account. See [security guidance](SECURITY.md).

## Development

Built with Python 3.11+, Tkinter, Telethon, httpx, discord.py and SQLite. The desktop entry point is `relay_app.pyw`.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m unittest discover -v
.venv\Scripts\python relay_app.pyw
```

The [Windows workflow](.github/workflows/windows.yml) builds the EXE using PyInstaller, runs the offline smoke test, and packages the release with checksums. The tests use mocked Telegram/Discord events and isolated databases.

The separate [HTML design concept](demo/index.html) uses fictional data and simulated controls only; it is not a screenshot of the Windows program or a live connection.
