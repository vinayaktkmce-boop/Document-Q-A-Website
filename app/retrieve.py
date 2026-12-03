import re
from rank_bm25 import BM25Okapi

STOP = set("""a an the of in on at to for from by with and or is are was were be been what which who when where how
much many did does do this that these those it its as than then there their about into over under during total""".split())


def tok(s: str):
    return re.findall(r"[a-z0-9]+", s.lower())


def keywords(s: str):
    return [t for t in tok(s) if t not in STOP]


def search(chunks, question, top_k=6):
    """chunks: list of dicts with filename/page/text. Returns best chunks (BM25),
    guaranteeing the best hit of every uploaded file is included."""
    q = keywords(question) or tok(question)
    if not chunks or not q:
        return []
    bm = BM25Okapi([tok(c["text"]) for c in chunks])
    scores = bm.get_scores(q)
    ranked = []
    for c, s in zip(chunks, scores):
        words = set(tok(c["text"]))
        overlap = sum(1 for t in set(q) if t in words)
        if overlap == 0:
            continue                       # no query word at all -> irrelevant
        ranked.append((s + 0.01 * overlap, c))
    ranked.sort(key=lambda x: x[0], reverse=True)
    picked = [c for _, c in ranked[:top_k]]
    seen_files = {c["filename"] for c in picked}
    for _, c in ranked:                    # best chunk of each remaining file
        if c["filename"] not in seen_files:
            picked.append(c)
            seen_files.add(c["filename"])
    return picked
