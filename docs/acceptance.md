# Release acceptance checklist

Automated checks run with fictional data. They do not log into real Telegram or Discord accounts.

## Distribution
- [x] Source is public and excludes credentials, sessions, logs and contact databases.
- [x] Reproducible Windows CI build, executable smoke check, checksum.
- [ ] Verify downloaded installer and portable archive on a clean Windows 10/11 account without Python (CI tests installation, uninstallation and the executable with Python removed from PATH on a Windows runner).

## Functional live test (owner + consenting test contacts)
1. Start from a new Relay data directory. Enter your own Telegram API ID/hash and Discord bot token/user ID. Test Discord DM and verify the test appears in the intended account, without channel messages.
2. Sign into Telegram using the local prompts. Confirm device/session in Telegram. Check that list contains known private chats, not groups.
3. Select contact A, leave contact B unchecked, Save, Start. A sends a short text; it must appear once in the verified Discord DM. B sends a text; it must not appear. Confirm your own outgoing Telegram messages and new group messages are not forwarded.
4. Select both A and B, save. A sends a text, B sends later. In Discord reply to A, then B, using native Reply. Both must receive the exact intended reply once. A plain Discord message without Reply must not send anything. Deselect A, then reply to an old A forward; no message should be sent.
5. Send a small harmless attachment and a long/emoji-heavy text from a selected test contact. Verify the file and chunks appear and can be replied to.
6. Stop, close, reopen; the saved filter remains. While stopped, new messages are not forwarded. Start again, disconnect internet temporarily, restore it; the bridge should reconnect without forwarding old history or duplicating replies.
7. Test optional Windows autostart on selected contacts only. Disable it again if undesired.
8. Log out from Relay. Confirm its Telegram session is revoked, local chat/routing catalogs removed and no forwarding runs after restart.

Pass only when the actual received messages and route targets are independently verified. Do not include chat text or tokens in a public report. Record app version, time, expected/observed result and sanitized error description. A failed test is a blocker for declaring a stable release.

## Offline usability checks (v0.4)

- Open Offline demo. Confirm it uses fictional contacts only, the real connection and settings tabs are disabled, and the simulated Start/Stop and filter work.
- In the real Settings tab change language, restart, verify translated labels, error messages, and the status log; switch back if desired.
- When running on real accounts, verify status independently reports active forwarding and connected Discord replies. Simulate a brief Discord interruption and verify reply status recovers or warns without claiming all features are connected.
