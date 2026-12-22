# Security and privacy

Relay is intended only for personal accounts with authorized access. Do not use it for surveillance or to bypass content restrictions. Be aware that forwarded messages leave Telegram and are stored by Discord under its own terms.

- Never share Telegram authorization codes, the API hash, Discord bot token, or Telegram session files.
- Data is local to the Windows user in `%LOCALAPPDATA%/RelayBridge`. API credentials use Windows DPAPI for the current user. Telegram authorization sessions and route/catalog databases remain sensitive, unencrypted local files; protect your Windows account.
- If a token or session is exposed, revoke that token/session using the provider's official account controls.
- Download the archive from the official repository's Releases and compare its SHA-256 with the provided checksum. The preview is unsigned and is not a production security audit.
- The software skips protected, disappearing and known service messages; no filter is a substitute for informed consent or careful chat selection.

Report defects with a redacted description of the error. Do not include private messages, screenshots with secrets, or configuration/session files in a public issue. For potentially sensitive vulnerabilities, avoid posting exploit details publicly.
