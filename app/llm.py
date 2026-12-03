import os, re, json
import httpx

SYSTEM = """You are a document question-answering assistant.
You may use ONLY the numbered EXCERPTS provided. Each excerpt is labelled with its file name and page number.

Rules:
1. If the excerpts do not contain the answer, set "found" to false. Never guess, never use outside knowledge.
2. Check that the period, year, entity and unit in the excerpt match the question exactly (e.g. Q3 is not Q4, 2025 is not 2026,
   Chiller 1 is not Chiller 2). If the documents only contain a DIFFERENT period/entity, set "found" to false and say
   what the documents do contain instead.
3. Simple arithmetic is allowed only when every input number is explicitly stated in the excerpts; show the inputs.
4. Every claim must be backed by a source: the file name, the page number, and a "quote" copied EXACTLY (verbatim, one or
   two sentences/lines) from that excerpt.
5. Reply with JSON only, no markdown fences, in this shape:
{"found": true|false, "answer": "<short, direct answer>", "sources": [{"file": "<file name>", "page": <int>, "quote": "<verbatim text>"}]}
When found is false, "answer" must clearly say the information is not in the uploaded PDFs (optionally mention related info
that IS there), and "sources" must be []."""


def _parse(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _norm(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def ask_llm(question: str, chunks):
    base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
    key = os.getenv("LLM_API_KEY", "")
    ctx = "\n\n".join(f"[Excerpt {i+1} | file: {c['filename']} | page: {c['page']}]\n{c['text']}"
                      for i, c in enumerate(chunks))
    body = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"EXCERPTS:\n{ctx}\n\nQUESTION: {question}"},
        ],
    }
    r = httpx.post(f"{base}/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {key}"}, timeout=90)
    r.raise_for_status()
    return _parse(r.json()["choices"][0]["message"]["content"])


NOT_FOUND = "I couldn't find this in the uploaded PDFs."


def answer(question: str, chunks):
    """Returns {found, answer, sources:[{file,page,quote,context}]}. Sources are verified
    against the retrieved chunks so a made-up file/page can never be shown."""
    if not chunks:
        return {"found": False, "answer": NOT_FOUND + " None of the documents mention the terms in your question.",
                "sources": []}
    data = ask_llm(question, chunks)
    if not data.get("found"):
        return {"found": False, "answer": data.get("answer") or NOT_FOUND, "sources": []}

    verified, seen = [], set()
    for s in data.get("sources", []):
        try:
            f, p = s.get("file"), int(s.get("page"))
        except Exception:
            continue
        cands = [c for c in chunks if c["filename"] == f and c["page"] == p]
        if not cands or (f, p) in seen:
            continue
        q = _norm(s.get("quote", ""))
        hit = next((c for c in cands if q and q in _norm(c["text"])), None)
        seen.add((f, p))
        verified.append({"file": f, "page": p,
                         "quote": s["quote"] if hit else None,
                         "context": (hit or cands[0])["text"]})
    if not verified:  # claimed an answer but cited nothing we can verify -> refuse
        return {"found": False, "answer": NOT_FOUND, "sources": []}
    return {"found": True, "answer": data["answer"], "sources": verified}
