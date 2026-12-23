# Changelog

## v0.4.2 — filter layout hotfix

- Move Save filter above the chat list; selection status appears above the table, so the list can shrink without hiding critical controls.
- Add packaged GUI geometry regressions at minimum window size in both Russian and English.


## v0.4.1 — Windows keyboard hotfix

- Ctrl+C, Ctrl+V, Ctrl+X and Ctrl+A use physical Windows virtual-key codes with Cyrillic keysym fallback, including the account fields, search, log and login dialogs.
- Added shortcut tests and an executable selection self-check.


## v0.4.0 — portfolio and usability preview

- Russian and English interface, including status, errors and activity log; local language choice.
- Offline demonstration with fictional contacts and simulated activity, separate temporary storage and disabled network controls.
- Separate Discord reply-connection state; forwarding stops on Telegram account mismatch.
- Scrollable connection and settings pages; both-language guides in Windows packages.
- Added localization, account mismatch and offline demo self-checks.

## 0.3.0 — Windows preview
- Per-user Windows installer plus portable ZIP, install/launch/uninstall CI smoke checks.
- Current-user DPAPI credential encryption and verified migration from previous plaintext configuration.
- Safe local account logout and credential reset, explicit selected-only automatic forwarding opt-in.
- Reconnect supervisor for transient failures, cancelable setup, and simulated first-login tests.
- Default-deny forwarding configuration and stronger release acceptance checklist.
- Live integration still needs owner-side validation.

## 0.2.0 — Windows preview
- Clearer setup hints, masked key visibility toggle, improved errors and status log.
- Settings tab for opening Relay at Windows login and locating local data.
- Safe window close and improved start/stop lifecycle.
- Re-check chat selection during delivery and before sending a reply.
- Branded app icon, bilingual documentation and CI-built downloadable Windows ZIP with SHA-256 checksum.
- Live service integration remains to be verified with consenting test accounts.

## 0.1.0 — Windows preview
- Initial desktop GUI, selective private-chat forwarding, native Discord reply mapping and local config.
- Offline unit tests and executable smoke test.
