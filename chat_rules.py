"""Private local catalog and per-account forwarding preferences."""
import sqlite3


class ChatRules:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS active(id INTEGER PRIMARY KEY CHECK(id=1), account INTEGER)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS chats(
                account INTEGER, peer INTEGER, name TEXT, username TEXT,
                PRIMARY KEY(account,peer))""")
            self.db.execute("CREATE TABLE IF NOT EXISTS modes(account INTEGER PRIMARY KEY, mode TEXT NOT NULL)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS selected(
                account INTEGER, peer INTEGER, PRIMARY KEY(account,peer))""")

    def bind(self, account):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO active VALUES(1,?)", (account,))

    def active(self):
        row = self.db.execute("SELECT account FROM active WHERE id=1").fetchone()
        return row[0] if row else None

    def catalog(self, account, rows):
        with self.db:
            self.db.executemany("""INSERT INTO chats VALUES(?,?,?,?)
                ON CONFLICT(account,peer) DO UPDATE SET name=excluded.name, username=excluded.username
                WHERE name!=excluded.name OR username!=excluded.username""",
                                ((account, peer, name, username) for peer, name, username in rows))

    def permissions(self, account, peer):
        row = self.db.execute("""SELECT COALESCE((SELECT mode FROM modes WHERE account=?),'only'),
            EXISTS(SELECT 1 FROM selected WHERE account=? AND peer=?)""", (account, account, peer)).fetchone()
        return row[0] == "all" or (row[0] == "only" and bool(row[1]))

    def snapshot(self, account):
        self.db.execute("BEGIN")
        try:
            mode = self.db.execute("SELECT mode FROM modes WHERE account=?", (account,)).fetchone()
            chosen = {row[0] for row in self.db.execute("SELECT peer FROM selected WHERE account=?", (account,))}
            rows = list(self.db.execute("SELECT peer,name,username FROM chats WHERE account=?", (account,)))
            return (mode[0] if mode else "only", chosen, sorted(rows, key=lambda r: (r[1].casefold(), r[0])))
        finally:
            self.db.rollback()

    def save(self, account, mode, chosen):
        if mode not in ("all", "only"):
            raise ValueError("Invalid mode")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.active() != account:
                raise ValueError("Telegram account changed")
            self.db.execute("INSERT OR REPLACE INTO modes VALUES(?,?)", (account, mode))
            self.db.execute("DELETE FROM selected WHERE account=?", (account,))
            self.db.executemany("""INSERT OR IGNORE INTO selected
                SELECT account,peer FROM chats WHERE account=? AND peer=?""",
                                ((account, peer) for peer in chosen))

    def close(self):
        self.db.close()
