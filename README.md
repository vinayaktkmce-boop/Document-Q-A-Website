# Document Q&A

Upload 2–3 PDFs, ask questions in a chat, and get answers that come **only** from those PDFs, each with its source
(`Source: <file>.pdf, page N`) and the exact sentence highlighted. If the answer isn't in the PDFs, the app says so
instead of guessing. Chat history is saved and shown in the sidebar.

**Stack:** Python · FastAPI · PyMuPDF · BM25 retrieval · SQLite · plain HTML/JS frontend · any OpenAI-compatible LLM
(Groq, Gemini free tier, or local Ollama).

## How to run

```bash
git clone <your-repo-url> && cd docqa
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                    # then put your own free API key in .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000, click **Upload**, select both PDFs together, and start asking.
`.env` is git-ignored; no API keys are in this repo.

## How I split the PDFs

- **Unit: by page first.** Every PDF is read page by page (PyMuPDF). A chunk never crosses a page boundary, so the page
  number attached to a chunk is always exactly right. This matters because the app must print "page N".
- **Chunk size: up to 800 characters** (~150 words). Small enough that one chunk is about one topic (one table or
  paragraph), so search is precise and the LLM prompt stays small; big enough to keep a heading with its numbers.
- **Overlap: up to 150 characters**, aligned to whole lines/sentences. If a fact sits at the edge of two chunks, it still
  appears whole in at least one.
- **How text is cut inside a page:** the page is split into sentences/lines (table rows stay intact), which are packed
  greedily until the 800-character limit. A single line longer than 800 chars is hard-split.
- **Tracking file name + page:** each chunk is stored as `(filename, page, idx, text)` in SQLite. Retrieved chunks are
  sent to the LLM labelled `[Excerpt 3 | file: X.pdf | page: 2]`, and the LLM must return that file/page with a verbatim
  quote.
- **Retrieval:** BM25 keyword ranking over the chunks (top 6, plus the best chunk of every file so no PDF is ignored).
  No embeddings were needed for small documents, which keeps it free, fast and easy to explain.

### How hallucinations are prevented
1. If no chunk shares any meaningful word with the question, the LLM is never called → "not found".
2. The prompt forbids outside knowledge and requires checking period/entity (Q3 ≠ Q4, Chiller 1 ≠ Chiller 2).
3. The server verifies every cited `file + page` against the chunks that were actually retrieved, and checks the quote
   appears verbatim (for highlighting). An answer claiming `found` with no verifiable source is replaced by "not found".

## Test results (5 questions)

Upload both test PDFs together, then ask:

| # | Question | Screenshot |
|---|----------|------------|
| 1 | What was the total energy consumption of the building in Q3 2026? | `screenshots/q1.png` |
| 2 | Which system used the most energy, and what was its share? | `screenshots/q2.png` |
| 3 | When was Chiller 2 serviced? | `screenshots/q3.png` |
| 4 | What is the capacity of the building's solar panels? | `screenshots/q4.png` |
| 5 | What was the total energy cost for Q4 2026? | `screenshots/q5.png` |

<!-- Replace with ![Q1](screenshots/q1.png) etc. once you have run them. Briefly note which ones were not in the PDFs. -->

## AI tools used
<!-- Be honest, e.g.: Claude for scaffolding/code review; Groq (llama-3.3-70b) as the runtime LLM. -->

## Project layout
```
app/main.py      API (upload, chats, ask)      app/ingest.py    PDF -> page-tagged chunks
app/retrieve.py  BM25 search                   app/llm.py       prompt, JSON parsing, source verification
app/db.py        SQLite                        static/index.html  UI (upload, chat, history, highlights)
```
## Limitations / ideas
Scanned (image-only) PDFs have no text and are reported with a warning (no OCR). Streaming and deployment are not done.
