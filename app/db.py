import os, sqlite3, json, uuid, time

DB_PATH = os.getenv("DB_PATH", "data/app.db")


def conn():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, title TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, filename TEXT, pages INTEGER);
        CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, filename TEXT, page INTEGER, idx INTEGER, text TEXT);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, role TEXT, content TEXT, found INTEGER, sources TEXT, created REAL);
        CREATE INDEX IF NOT EXISTS ix_chunks_chat ON chunks(chat_id);
        CREATE INDEX IF NOT EXISTS ix_msgs_chat ON messages(chat_id);
        """)


def new_id():
    return uuid.uuid4().hex[:12]


def now():
    return time.time()
