# Dipendra Search

An independent, beginner-friendly search engine starter project. It runs locally on your Windows laptop and searches pages that you explicitly add to its local index.

## What it includes

- A clean, responsive search homepage
- A local SQLite page index
- A same-domain website crawler
- A crawler that checks `robots.txt`, uses a descriptive User-Agent, and waits between requests
- Basic BM25-style relevance ranking
- JSON search endpoint at `/api/search?q=your+query`
- No paid search API or API key

> This is a learning project, not a full-web Google replacement. It only searches pages you have indexed. Crawl only sites you own or are permitted to crawl, and respect their terms and robots.txt.

## Requirements

- Python 3.11+
- Windows 10/11, macOS, or Linux

## Run on Windows

Open Command Prompt in this folder:

```bat
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000 in your browser.

## Add a website to your index

Open a second Command Prompt in this folder:

```bat
.venv\Scripts\activate
py main.py crawl https://example.com --max-pages 20
```

Replace the example URL with a site that permits crawling. The crawler stays on that host, checks robots.txt, and pauses between requests.

## Useful endpoints

- Homepage: `/`
- Search page: `/search?q=python`
- JSON API: `/api/search?q=python`

## Project files

- `main.py` — FastAPI app, crawler, database and ranking
- `requirements.txt` — Python dependencies
- `START_HERE.txt` — beginner setup instructions
- `dipendra_search.db` — generated locally when the app starts (not committed)

## Roadmap

1. Search suggestions and pagination
2. Better parsing, deduplication and ranking
3. More crawl controls and scheduling
4. Separate image, video and news indexes/providers
5. Optional public deployment with rate limits and a hosted database


## New features

- Public web search through DuckDuckGo's HTML interface, with the project's own SQLite index as a fallback.
- Browser voice input where the browser supports the Web Speech API.
- Recent-search suggestions stored in the browser's local storage.
- Shortcuts to image, video and news search providers.

## Important limitations

Dipendra Search is an independent learning project, not a Google-scale search engine. Public web results are retrieved from DuckDuckGo; they are not crawled into a global index owned by this project. The external provider can rate-limit or change its HTML, so web results may temporarily be unavailable. In that case the app falls back to pages you have indexed locally. Image, video and news shortcuts open the corresponding DuckDuckGo search experience.

Voice input depends on browser support and microphone permission. Search history stays in that browser and is not uploaded to the project.

## Run locally

Keep the virtual environment active and run:

```bash
py -m uvicorn main:app --reload
```

Then open http://127.0.0.1:8000.
