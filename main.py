from __future__ import annotations

import argparse
import math
import re
import sqlite3
import time
from collections import Counter
from urllib.parse import urlparse, urljoin

import requests
from bs4 import BeautifulSoup
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from urllib.robotparser import RobotFileParser

DB_PATH = "dipendra_search.db"
USER_AGENT = "DipendraSearchBot/0.1 (+local learning project)"
STOP_WORDS = set("""
the and for that with this from you your are was were will have has had
but not can our their they them his her its into about than then when where
what which who how why a an of to in on at by is it as be or if we i he she
do does did
""".split())

app = FastAPI(title="Dipendra Search", docs_url=None, redoc_url=None)


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                content TEXT NOT NULL,
                crawled_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.commit()


def tokenize(text: str) -> list[str]:
    return [
        word for word in re.findall(r"[a-zA-Z0-9]{2,}", text.lower())
        if word not in STOP_WORDS
    ]


def robots_for(url: str):
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = RobotFileParser()
    parser.set_url(robots_url)
    try:
        parser.read()
        return parser
    except Exception:
        # Fail closed: skip a site if its robots.txt cannot be checked.
        return None


def crawl_site(start_url: str, max_pages: int = 20) -> int:
    start_url = start_url.strip()
    parsed_start = urlparse(start_url)
    if parsed_start.scheme not in ("http", "https") or not parsed_start.netloc:
        raise ValueError("Provide a complete http:// or https:// URL.")

    host = parsed_start.netloc.lower()
    robots = robots_for(start_url)
    if robots is None:
        print("Could not read robots.txt; skipping this site.")
        return 0

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    queue, seen = [start_url], set()
    saved = 0

    while queue and saved < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)

        parsed = urlparse(url)
        if parsed.netloc.lower() != host or parsed.scheme not in ("http", "https"):
            continue
        if not robots.can_fetch(USER_AGENT, url):
            continue

        try:
            response = session.get(url, timeout=12)
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"Skipped {url}: {exc}")
            continue

        if "text/html" not in response.headers.get("content-type", "").lower():
            continue

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()

        title = (soup.title.get_text(" ", strip=True) if soup.title else url)[:300]
        desc_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        description = (desc_tag.get("content", "") if desc_tag else "")[:600]
        content = " ".join(soup.get_text(" ", strip=True).split())[:100000]

        if len(content) > 80:
            with connect() as db:
                db.execute("""
                    INSERT INTO pages(url, title, description, content)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(url) DO UPDATE SET
                      title=excluded.title,
                      description=excluded.description,
                      content=excluded.content,
                      crawled_at=CURRENT_TIMESTAMP
                """, (url, title, description, content))
                db.commit()
            saved += 1
            print(f"[{saved}/{max_pages}] Indexed: {title}")

        for link in soup.find_all("a", href=True):
            next_url = urljoin(url, link["href"]).split("#", 1)[0]
            p = urlparse(next_url)
            if p.scheme in ("http", "https") and p.netloc.lower() == host:
                if next_url not in seen and next_url not in queue:
                    queue.append(next_url)

        time.sleep(1.5)

    return saved


def search_pages(query: str, limit: int = 10):
    terms = tokenize(query)
    if not terms:
        return []

    with connect() as db:
        rows = db.execute(
            "SELECT url, title, description, content FROM pages"
        ).fetchall()

    if not rows:
        return []

    documents = []
    for row in rows:
        words = tokenize(f"{row['title']} {row['description']} {row['content']}")
        documents.append((row, Counter(words), len(words)))

    total_docs = len(documents)
    avg_len = sum(length for _, _, length in documents) / max(total_docs, 1)
    df = {
        term: sum(1 for _, counts, _ in documents if counts.get(term, 0))
        for term in set(terms)
    }

    ranked = []
    for row, counts, doc_len in documents:
        score = 0.0
        for term in terms:
            tf = counts.get(term, 0)
            if not tf:
                continue
            idf = math.log(1 + (total_docs - df[term] + 0.5) / (df[term] + 0.5))
            k1, b = 1.5, 0.75
            denom = tf + k1 * (1 - b + b * doc_len / max(avg_len, 1))
            score += idf * (tf * (k1 + 1)) / denom
            if term in row["title"].lower():
                score += 1.5

        if score > 0:
            snippet = row["description"] or row["content"]
            ranked.append((score, {
                "title": row["title"],
                "url": row["url"],
                "snippet": snippet[:260].strip()
            }))

    ranked.sort(key=lambda item: item[0], reverse=True)
    return [result for _, result in ranked[:limit]]


def search_web(query: str, limit: int = 10):
    """Use DuckDuckGo's public HTML results as a free web-search fallback."""
    query = (query or "").strip()[:200]
    if not query: return []
    try:
        response = requests.get("https://html.duckduckgo.com/html/", params={"q": query}, headers={"User-Agent": "Mozilla/5.0 (compatible; DipendraSearch/1.0)"}, timeout=12)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        results = []
        for item in soup.select(".result"):
            link = item.select_one("a.result__a")
            snippet = item.select_one(".result__snippet")
            if not link or not link.get("href"): continue
            href = link["href"]
            if href.startswith("//"): href = "https:" + href
            if not href.startswith(("http://", "https://")): continue
            results.append({"title": link.get_text(" ", strip=True)[:300], "url": href, "snippet": snippet.get_text(" ", strip=True)[:500] if snippet else "Public web result"})
            if len(results) >= max(1, min(limit, 20)): break
        return results
    except requests.RequestException as exc:
        print(f"Web search unavailable: {exc}")
        return []

@app.on_event("startup")
def startup():
    init_db()


@app.get("/", response_class=HTMLResponse)
def home():
    return HTML


@app.get("/api/search")
def api_search(q: str = Query(default="", max_length=200)):
    web_results = search_web(q)
    results = web_results or search_pages(q)
    return {"query": q, "results": results, "mode": "web" if web_results else "local"}


@app.get("/search", response_class=HTMLResponse)
def search_page(q: str = ""):
    safe_q = (q or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    results = search_web(q) or search_pages(q)
    cards = ""
    for result in results:
        title = result["title"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        url = result["url"].replace("&", "&amp;").replace('"', "&quot;")
        snippet = result["snippet"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        cards += (
            f'<article class="result"><a class="result-title" href="{url}" '
            f'target="_blank" rel="noopener noreferrer">{title}</a>'
            f'<div class="url">{url}</div><p>{snippet}</p></article>'
        )
    if not cards:
        cards = '<p class="empty">No results available right now. Please try another search.</p>'
    return HTML.replace("<!-- RESULTS -->", f'<p class="count">Web results (with local index fallback)</p>{cards}').replace(
        'value=""', f'value="{safe_q}"'
    )


HTML = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dipendra Search</title>
<style>
:root{font-family:Arial,Helvetica,sans-serif;color:#202124;background:#fff}
*{box-sizing:border-box}body{margin:0;min-height:100vh}
header{height:58px;display:flex;justify-content:flex-end;align-items:center;gap:20px;padding:0 28px;font-size:13px}
header a{color:#333;text-decoration:none}header a:hover{text-decoration:underline}
main{max-width:760px;margin:100px auto 40px;padding:0 22px;text-align:center}
.logo{font-size:clamp(42px,8vw,68px);font-weight:600;letter-spacing:-4px;margin-bottom:28px}
.logo span:nth-child(1),.logo span:nth-child(4){color:#4285f4}
.logo span:nth-child(2),.logo span:nth-child(6){color:#ea4335}
.logo span:nth-child(3){color:#fbbc05}
.logo span:nth-child(5){color:#34a853}
.logo span:nth-child(7){color:#4285f4}
.logo span:nth-child(8){color:#ea4335}
.searchbox{height:48px;border:1px solid #dfe1e5;border-radius:28px;display:flex;align-items:center;padding:0 16px;box-shadow:0 1px 6px #00000012}
.searchbox:hover,.searchbox:focus-within{box-shadow:0 1px 8px #00000028;border-color:transparent}
.searchbox input{border:0;outline:0;flex:1;font-size:16px;min-width:0}
.magnify{color:#9aa0a6;margin-right:12px;font-size:19px}
.buttons{margin-top:28px;display:flex;justify-content:center;gap:12px}
button{background:#f8f9fa;border:1px solid #f8f9fa;border-radius:4px;padding:10px 16px;color:#3c4043;cursor:pointer;font-size:14px}
button:hover{border-color:#dadce0;box-shadow:0 1px 1px #00000010}
.tagline{font-size:13px;color:#5f6368;margin-top:24px}
.results{max-width:680px;margin:65px auto 0;text-align:left}
.count{font-size:13px;color:#70757a;margin-bottom:24px}.result{margin-bottom:27px}
.result-title{font-size:20px;color:#1a0dab;text-decoration:none}.result-title:hover{text-decoration:underline}
.url{font-size:13px;color:#188038;margin-top:4px;overflow-wrap:anywhere}
.result p{font-size:14px;line-height:1.5;color:#4d5156;margin:6px 0}
.empty{font-size:14px;color:#5f6368}
footer{position:fixed;bottom:0;background:#f2f2f2;color:#70757a;padding:15px 25px;width:100%;font-size:13px}
@media(max-width:600px){main{margin-top:75px}.results{margin-top:48px}.buttons{flex-wrap:wrap}header{padding:0 18px}}
</style>
</head>
<body>
<header><a href="#" title="About Dipendra Search">About</a><a href="#" title="Search project">Project</a></header>
<main>
<div class="logo" aria-label="Dipendra Search"><span>D</span><span>i</span><span>p</span><span>e</span><span>n</span><span>d</span><span>r</span><span>a</span></div>
<form action="/search" method="get">
<div class="searchbox"><span class="magnify" aria-hidden="true">⌕</span><input id="searchInput" name="q" value="" placeholder="Search the web" autocomplete="off" list="searchSuggestions" autofocus><datalist id="searchSuggestions"></datalist></div>
<div class="buttons"><button type="submit">Dipendra Search</button><button type="button" id="voiceSearch">🎙 Voice</button><button type="button" onclick="const field=document.querySelector('input[name=q]');field.value='';field.focus()">Clear</button></div>
</form>
<div class="tagline">Independent search · Web results plus your personal index.</div><div class="tagline"><a id="imageTab" href="https://duckduckgo.com/?ia=images">Images</a> · <a id="videoTab" href="https://duckduckgo.com/?ia=videos">Videos</a> · <a id="newsTab" href="https://duckduckgo.com/?ia=news">News</a></div>
<section class="results"><!-- RESULTS --></section>
</main>
<footer>Dipendra Search · A learning project · Web results with your own local index as fallback</footer>
<script>
(()=>{
 const input=document.getElementById("searchInput");
 if(!input)return;
 const list=document.getElementById("searchSuggestions");
 const key="dipendra-search-history-v1";
 const get=()=>{try{return JSON.parse(localStorage.getItem(key)||"[]")}catch(e){return []}};
 input.addEventListener("input",()=>{list.innerHTML="";const q=input.value.toLowerCase();get().filter(x=>x.toLowerCase().includes(q)).slice(0,6).forEach(x=>{const o=document.createElement("option");o.value=x;list.appendChild(o)});
 ["imageTab","videoTab","newsTab"].forEach(id=>{const a=document.getElementById(id);a.href=a.href.split("&q=")[0]+"&q="+encodeURIComponent(input.value)});});
 input.form.addEventListener("submit",()=>{const q=input.value.trim();if(q){const h=get().filter(x=>x!==q);h.unshift(q);localStorage.setItem(key,JSON.stringify(h.slice(0,12)))}});
 const voice=document.getElementById("voiceSearch");const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!SR){voice.disabled=true;voice.title="Voice search is not supported by this browser"}else{voice.addEventListener("click",()=>{const r=new SR();r.lang=navigator.language||"en-IN";r.interimResults=false;r.onresult=e=>{input.value=e.results[0][0].transcript;input.form.requestSubmit()};r.start()})}
})();
</script>
</body></html>'''


def main():
    parser = argparse.ArgumentParser(description="Dipendra Search crawler")
    sub = parser.add_subparsers(dest="command")
    crawl = sub.add_parser("crawl", help="Crawl and index one website")
    crawl.add_argument("url")
    crawl.add_argument("--max-pages", type=int, default=20)
    args = parser.parse_args()
    init_db()
    if args.command == "crawl":
        count = crawl_site(args.url, max(1, min(args.max_pages, 100)))
        print(f"Finished. Indexed or updated {count} pages.")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
