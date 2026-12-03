"""PDF -> page-tagged chunks. See README section 'How I split the PDFs'."""
import re
import fitz  # PyMuPDF

CHUNK_SIZE = 800      # max characters per chunk
CHUNK_OVERLAP = 150   # max characters repeated from the end of the previous chunk

_UNIT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def extract_pages(data: bytes):
    """Return [(page_number starting at 1, text), ...]."""
    doc = fitz.open(stream=data, filetype="pdf")
    pages = [(i + 1, p.get_text("text")) for i, p in enumerate(doc)]
    doc.close()
    return pages


def _units(text: str):
    """Split a page into sentence / line units (never crosses a page)."""
    out = []
    for u in _UNIT_SPLIT.split(text):
        u = u.strip()
        if not u:
            continue
        # a single unit longer than the chunk size is hard-split
        while len(u) > CHUNK_SIZE:
            out.append(u[:CHUNK_SIZE])
            u = u[CHUNK_SIZE:]
        out.append(u)
    return out


def chunk_page(text: str, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    chunks, cur, cur_len = [], [], 0
    for u in _units(text):
        if cur and cur_len + len(u) + 1 > size:
            chunks.append("\n".join(cur))
            keep, l = [], 0
            for x in reversed(cur):          # sentence-aligned overlap
                if l + len(x) + 1 > overlap:
                    break
                keep.insert(0, x)
                l += len(x) + 1
            cur, cur_len = keep, l
        cur.append(u)
        cur_len += len(u) + 1
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def chunk_pdf(filename: str, data: bytes):
    """Return (list of dicts {filename, page, idx, text}, page_count, empty_pages)."""
    pages = extract_pages(data)
    out, empty = [], 0
    for page_no, text in pages:
        if not text.strip():
            empty += 1
            continue
        for i, c in enumerate(chunk_page(text)):
            out.append({"filename": filename, "page": page_no, "idx": i, "text": c})
    return out, len(pages), empty
