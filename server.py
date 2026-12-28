"""Tiny search server over TDS transcripts. Uses only Python's standard library."""
import glob
import json
import os
import re
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOKEN = os.environ.get("TOKEN", "change-me")
PORT = int(os.environ.get("PORT", 8000))
BASE = os.environ.get("RENDER_EXTERNAL_URL", f"http://localhost:{PORT}") + "/" + TOKEN

# Words students use -> other ways the lecturer (or auto captions) may say them.
# Add to this list every time a test question fails.
SYNONYMS = {
    "google cloud": ["gcp", "cloud run"],
    "vercel": ["versel", "worcel"],
    "llm": ["language model", "gpt"],
    "embeddings": ["embedding", "vector"],
    "scrape": ["scraping", "scraper", "crawl"],
    "docker": ["container", "podman", "dockerfile"],
    "github actions": ["workflow", "ci cd"],
    "rag": ["retrieval augmented"],
    "api": ["fastapi", "endpoint"],
}
STOP = set("""a an the is are was do does did they them show shows how to of in on at for and or
where which what when who why can could i we you my me it this that there with from about
video videos lecture lectures course tds explain explained explains use using used find""".split())

db = sqlite3.connect(":memory:", check_same_thread=False)
lock = threading.Lock()
db.execute("CREATE VIRTUAL TABLE chunks USING fts5("
           "vid UNINDEXED, start UNINDEXED, title, body, tokenize='porter unicode61')")

# Cut each video into 90-second pieces that overlap by 45 seconds
for path in glob.glob("transcripts/*.json"):
    with open(path, encoding="utf-8") as f:
        video = json.load(f)
    segments = video["segments"]
    if not segments:
        continue
    for start in range(0, segments[-1][0] + 1, 45):
        text = " ".join(t for s, t in segments if start <= s < start + 90)
        if text:
            db.execute("INSERT INTO chunks VALUES (?,?,?,?)",
                       (video["id"], start, video["title"], text))


def build_query(question):
    q = question.lower()
    words = [w for w in re.findall(r"[a-z0-9]+", q) if w not in STOP and len(w) > 1]
    terms = list(words)
    terms += [f"{a} {b}" for a, b in zip(words, words[1:])]  # phrases score extra
    for key, others in SYNONYMS.items():
        if re.search(rf"\b{key}\b", q):
            terms += [key] + others
    return " OR ".join(f'"{t}"' for t in dict.fromkeys(terms))


def search(question):
    query = build_query(question)
    if not query:
        return []
    with lock:
        rows = db.execute(
            "SELECT vid, start FROM chunks WHERE chunks MATCH ? "
            "ORDER BY bm25(chunks, 0, 0, 3.0, 1.0) LIMIT 100", (query,)).fetchall()
    picked = []
    for vid, start in rows:
        same = [s for v, s in picked if v == vid]
        # spread the 5 guesses: max 2 per video, at least 5 minutes apart
        if len(same) >= 2 or any(abs(s - start) < 300 for s in same):
            continue
        picked.append((vid, start))
        if len(picked) == 5:
            break
    return [f"https://www.youtube.com/watch?v={v}&t={s}s" for v, s in picked]


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, kind):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            self.send(200, "ok", "text/plain")
        elif url.path == f"/{TOKEN}/skill":
            with open("SKILL.md", encoding="utf-8") as f:
                self.send(200, f.read().replace("{BASE}", BASE), "text/markdown")
        elif url.path == f"/{TOKEN}/search":
            question = parse_qs(url.query).get("q", [""])[0].strip()
            answer = {"question": question, "links": search(question)}
            self.send(200, json.dumps(answer), "application/json")
        else:
            self.send(404, "not found", "text/plain")


ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
