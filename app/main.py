import json
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db
from .ingest import chunk_pdf
from .retrieve import search
from .llm import answer

MAX_FILES, MAX_MB = 3, 20
app = FastAPI(title="Document Q&A")
db.init()
STATIC = Path(__file__).parent.parent / "static"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/chats")
def list_chats():
    with db.conn() as c:
        rows = c.execute("SELECT id,title,created FROM chats ORDER BY created DESC").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/chats")
async def create_chat(files: list[UploadFile] = File(...)):
    if not 1 <= len(files) <= MAX_FILES:
        raise HTTPException(400, f"Upload between 1 and {MAX_FILES} PDFs (2-3 recommended).")
    parsed, warnings = [], []
    for f in files:
        if not f.filename.lower().endswith(".pdf"):
            raise HTTPException(400, f"{f.filename} is not a PDF.")
        data = await f.read()
        if len(data) > MAX_MB * 1024 * 1024:
            raise HTTPException(400, f"{f.filename} is larger than {MAX_MB} MB.")
        try:
            chunks, n_pages, empty = chunk_pdf(f.filename, data)
        except Exception:
            raise HTTPException(400, f"Could not read {f.filename}; is it a valid PDF?")
        if not chunks:
            warnings.append(f"{f.filename}: no selectable text found (scanned PDF?). It cannot be searched.")
        elif empty:
            warnings.append(f"{f.filename}: {empty} page(s) had no text and were skipped.")
        parsed.append((f.filename, n_pages, chunks))

    cid = db.new_id()
    title = ", ".join(p[0] for p in parsed)
    with db.conn() as c:
        c.execute("INSERT INTO chats VALUES(?,?,?)", (cid, title, db.now()))
        for name, n_pages, chunks in parsed:
            c.execute("INSERT INTO docs(chat_id,filename,pages) VALUES(?,?,?)", (cid, name, n_pages))
            c.executemany("INSERT INTO chunks(chat_id,filename,page,idx,text) VALUES(?,?,?,?,?)",
                          [(cid, x["filename"], x["page"], x["idx"], x["text"]) for x in chunks])
    return {"id": cid, "title": title, "warnings": warnings}


@app.get("/api/chats/{cid}")
def get_chat(cid: str):
    with db.conn() as c:
        chat = c.execute("SELECT * FROM chats WHERE id=?", (cid,)).fetchone()
        if not chat:
            raise HTTPException(404, "Chat not found")
        docs = [dict(r) for r in c.execute("SELECT filename,pages FROM docs WHERE chat_id=?", (cid,))]
        msgs = [dict(r) for r in c.execute("SELECT role,content,found,sources FROM messages WHERE chat_id=? ORDER BY id", (cid,))]
    for m in msgs:
        m["sources"] = json.loads(m["sources"] or "[]")
    return {"id": cid, "title": chat["title"], "docs": docs, "messages": msgs}


@app.delete("/api/chats/{cid}")
def delete_chat(cid: str):
    with db.conn() as c:
        for t in ("messages", "chunks", "docs"):
            c.execute(f"DELETE FROM {t} WHERE chat_id=?", (cid,))
        c.execute("DELETE FROM chats WHERE id=?", (cid,))
    return {"ok": True}


class Ask(BaseModel):
    question: str


@app.post("/api/chats/{cid}/ask")
def ask(cid: str, body: Ask):
    q = body.question.strip()
    if not q:
        raise HTTPException(400, "Empty question")
    with db.conn() as c:
        if not c.execute("SELECT 1 FROM chats WHERE id=?", (cid,)).fetchone():
            raise HTTPException(404, "Chat not found")
        chunks = [dict(r) for r in c.execute("SELECT filename,page,idx,text FROM chunks WHERE chat_id=?", (cid,))]
    try:
        res = answer(q, search(chunks, q))
    except Exception as e:
        raise HTTPException(502, f"The AI service failed: {e}")
    with db.conn() as c:
        c.execute("INSERT INTO messages(chat_id,role,content,found,sources,created) VALUES(?,?,?,?,?,?)",
                  (cid, "user", q, None, None, db.now()))
        c.execute("INSERT INTO messages(chat_id,role,content,found,sources,created) VALUES(?,?,?,?,?,?)",
                  (cid, "assistant", res["answer"], int(res["found"]), json.dumps(res["sources"]), db.now()))
    return res


app.mount("/static", StaticFiles(directory=STATIC), name="static")
