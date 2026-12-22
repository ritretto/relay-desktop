<p align="center"><img src="assets/relay.svg" width="84" alt="Relay logo"></p>
<h1 align="center">Relay</h1>
<p align="center">Your selected Telegram chats, inside a private Discord DM.</p>
<p align="center">
  <a href="https://github.com/ritretto/relay-desktop/releases"><img src="https://img.shields.io/github/v/release/ritretto/relay-desktop?include_prereleases&label=Windows%20preview&color=758cf8" alt="Release"></a>
  <a href="https://github.com/ritretto/relay-desktop/actions/workflows/windows.yml"><img src="https://github.com/ritretto/relay-desktop/actions/workflows/windows.yml/badge.svg" alt="Build and tests"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-249cdd" alt="Windows">
</p>
<p align="center"><a href="https://github.com/ritretto/relay-desktop/releases">Download for Windows</a> · <a href="README.ru.md">Русская инструкция</a> · <a href="CHANGELOG.md">Changelog</a></p>

Relay is a personal desktop utility for forwarding new Telegram private messages into **your own** Discord bot DM, and replying to the original Telegram sender with Discord's native Reply. It runs locally, without a hosted relay server. It retries transient connection failures with a capped backoff; it does not replay history missed while offline.

![Relay architecture](assets/architecture.svg)

## Features

- Native Russian/English Windows GUI: credentials, Telegram login, filter, start/stop and event log.
- Opt-in chat selection: the initial filter allows no chats. Unselected chats and groups/channels are ignored.
- Reply routing by the message you answered, not the last person to write. Deselecting a chat also disables its reply route.
- Windows DPAPI-protected API credentials, masked key fields, clear error messages, and local account logout.
- Optional Windows login launch: automatic forwarding is separate, opt-in, and limited to selected chats.
- A portable executable and per-user installer built and smoke-tested on a clean GitHub-hosted Windows runner.

## Try without an account

Click **Offline demo** in the real Windows app (or the installer’s Relay offline demo Start menu entry). It opens a separate temporary workspace of fictional chats and simulated events. No login, network forwarding, or changes to your real settings. To switch the live interface to English, choose **English** in Settings and restart. Both manuals are included in downloads.

## Getting started

1. In [Releases](https://github.com/ritretto/relay-desktop/releases), download `Relay-Setup-x64.exe` (per-user installer, no admin required), or extract portable `Relay-Windows.zip` and open `Relay.exe`.
2. Create your Telegram app credentials at [my.telegram.org/apps](https://my.telegram.org/apps).
3. In the [Discord Developer Portal](https://discord.com/developers/applications), create a bot and add it to a small private server you share with it. Administrator access is not required. Allow DMs from members of that server.
4. Enable Discord Developer Mode and copy **your own User ID**. Enter your API ID, API Hash, bot token and User ID in Relay. Use the clearly labeled Telegram login button and enter codes only in the local prompt.
5. Select private chats to forward and save. Click Start. The Test Discord button sends a test DM only after confirmation.

To reply, use the native **Reply** action on a forwarded message. Ordinary text in the bot DM is not forwarded. Use **Stop** to end forwarding.

> **Preview release.** Automated tests and executable self-checks passed on Windows. Full GUI login and delivery with live Telegram and Discord accounts are not yet verified. The executable is unsigned; check the SHA-256 in Releases. Never disable system security to run it.

## Privacy

- Only new incoming private messages are handled. Groups, channels, your outgoing messages, service accounts, protected and disappearing messages are excluded.
- Relay may transfer selected text and supported attachments to Discord; use it only on your own accounts, with respect for the other participants' privacy.
- API credentials are protected using Windows DPAPI for the current Windows user. Telegram session and SQLite metadata remain local under `%LOCALAPPDATA%/RelayBridge` and are not encrypted by Relay. Do not share that folder, upload it to GitHub, or paste credentials into issues.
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

Before upgrading, stop and close Relay. Your saved configuration remains in the local data directory; save credentials once in v0.3 to migrate encrypted storage. Before uninstalling, log out of Telegram in Relay if you want to revoke the session. Uninstall removes application files, not account data. See the [full acceptance checklist](docs/acceptance.md).

If Telegram logout fails, revoke the Relay session in Telegram's Devices settings, then use Relay's local session reset. Local reset alone does not revoke a server-side session.
