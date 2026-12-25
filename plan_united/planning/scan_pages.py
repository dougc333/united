"""Planning scan: read every unique non-directory page once and record what is really on it.

    python scan_pages.py            # resumes; writes scan.db beside this file

The existing router (united/rsi/data/corpus.db) calls a page "native_tables" when it has two ruled lines, so
flyers and newsletters land there. This scan asks PyMuPDF for actual grids and measures how much text they hold.
Reads corpus.db and the PDFs; changes neither.
"""
import contextlib, io, re, signal, sqlite3, time, unicodedata
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
import pymupdf

UNITED = Path("/Users/dc/united")
CORPUS = UNITED / "rsi/data/corpus.db"
OUT = Path(__file__).with_name("scan.db")
COLS = "rel_path,page_num,words,chars,bad_chars,script,img_frac,big_img_frac,widgets,drawings,grids,grid_words,grid_area,text_cols,font_sizes,error,secs"

class Slow(Exception): pass
def _alarm(*_): raise Slow()

def script_of(text):
    c = Counter()
    for ch in text[:4000]:
        if ch.isalpha():
            n = unicodedata.name(ch, "?").split()[0]
            c[{"CJK": "CJK", "HIRAGANA": "CJK", "KATAKANA": "CJK"}.get(n, n)] += 1
    return c.most_common(1)[0][0] if c else ""

def bad(text):
    return sum(1 for ch in text if ch == "\ufffd" or "\ue000" <= ch <= "\uf8ff" and ch not in "\uf0b7\uf0a7\uf0d8\uf076\uf0fc" or (ord(ch) < 32 and ch not in "\n\t\r"))

def text_columns(words, width):
    """2 when there is an empty vertical gutter near the middle with plenty of words on both sides."""
    if len(words) < 60: return 1
    best = None
    for g in range(int(width * .35), int(width * .65), 4):
        cross = sum(1 for w in words if w[0] < g < w[2])
        if best is None or cross < best[0]: best = (cross, g)
    left = sum(1 for w in words if w[2] <= best[1]); right = len(words) - left - best[0]
    return 2 if best[0] <= len(words) * .01 and min(left, right) > len(words) * .25 else 1

def one(page, drawings):
    words = page.get_text("words"); text = " ".join(w[4] for w in words)
    area = abs(page.rect) or 1
    imgs = [abs(pymupdf.Rect(i["bbox"]) & page.rect) / area for i in page.get_image_info()]
    grids = gw = 0; ga = 0.0
    if 2 <= drawings <= 3000 and len(words) >= 10:
        with contextlib.redirect_stdout(io.StringIO()):
            tabs = page.find_tables(strategy="lines_strict").tables
        for t in tabs:
            cells = [c for r in t.extract() for c in r]
            full = sum(1 for c in cells if c and c.strip())
            if t.row_count >= 2 and t.col_count >= 2 and full >= 4 and full >= .4 * len(cells):
                grids += 1; ga += abs(pymupdf.Rect(t.bbox)) / area
                gw += sum(len(c.split()) for c in cells if c)
    sizes = {round(s["size"]) for b in page.get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()}
    return (len(words), len(text), bad(text), script_of(text), round(min(1, sum(imgs)), 3), round(max(imgs, default=0), 3),
            sum(1 for _ in page.widgets()), drawings, grids, gw, round(min(1, ga), 3), text_columns(words, page.rect.width), len(sizes))

def doc(job):
    rel, pages = job; out = []
    signal.signal(signal.SIGALRM, _alarm)
    try: pdf = pymupdf.open(UNITED / rel)
    except Exception as e:
        return [(rel, p, *[None] * 13, f"open: {e}"[:200], 0) for p, _ in pages]
    for p, dr in pages:
        t = time.time(); signal.alarm(20)
        try: row = (rel, p, *one(pdf[p - 1], dr or 0), None, round(time.time() - t, 2))
        except Slow: row = (rel, p, *[None] * 13, "over 20 s", 20)
        except Exception as e: row = (rel, p, *[None] * 13, f"{type(e).__name__}: {e}"[:200], round(time.time() - t, 2))
        finally: signal.alarm(0)
        out.append(row)
    return out

if __name__ == "__main__":
    pymupdf.TOOLS.mupdf_display_errors(False)
    src = sqlite3.connect(f"file:{CORPUS}?mode=ro", uri=True)
    db = sqlite3.connect(OUT)
    db.execute(f"create table if not exists pages({COLS}, primary key(rel_path,page_num))")
    done = {r[0] for r in db.execute("select distinct rel_path from pages")}
    jobs = {}
    for rel, p, d in src.execute("select rel_path,page_num,cdrawings from canonical_pages where route_category<>'provider_directory' order by rel_path,page_num"):
        if rel not in done: jobs.setdefault(rel, []).append((p, d))
    for rel, pages in jobs.items():  # drug lists are tables on every page: one page in ten is enough to confirm it
        if len(pages) > 20 and re.search(r"pdl|formular|findadrug|/pharmacy/", rel.lower()): jobs[rel] = pages[::10]
    jobs = sorted(jobs.items(), key=lambda j: -len(j[1])); total = sum(len(j[1]) for j in jobs)
    print(len(jobs), "documents", total, "pages", flush=True); n = 0; t0 = time.time()
    with Pool(8) as pool:
        for rows in pool.imap_unordered(doc, jobs):
            db.executemany(f"insert or replace into pages values({','.join('?' * 17)})", rows); db.commit(); n += len(rows)
            if n % 50 < len(rows): print(n, "/", total, round(time.time() - t0), "s", flush=True)
