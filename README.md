# Dipendra Search

Dipendra Search has two parts:

1. **Public website** — a responsive static homepage hosted on Vercel, with a serverless endpoint for web search.
2. **Local learning backend** — a Python/FastAPI crawler and SQLite index that you can run on your own computer.

## Public website

Open the deployed website from the Vercel project. The search endpoint fetches public web results from DuckDuckGo's HTML interface. The provider may rate-limit requests or change its page format, so results are not guaranteed to be available every time.

This is an independent learning project, not a Google-scale search engine. It does not own or maintain a global web index. Images, videos and news shortcuts open DuckDuckGo's corresponding search experiences.

## Run the Python learning backend on Windows

Open Command Prompt in the repository folder, then run:

```bat
cd local_backend
py -m venv .venv
.venv\\Scripts\\activate
py -m pip install -r requirements.txt
py -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000 in your browser.

## Crawl a website into your local index

Open a second Command Prompt, navigate to `local_backend`, activate its virtual environment, and run:

```bat
.venv\\Scripts\\activate
py main.py crawl https://example.com --max-pages 20
```

Only crawl sites you own or have permission to crawl. The crawler stays on the same host, checks `robots.txt`, uses a descriptive User-Agent and pauses between requests.

## Features

- Responsive search homepage
- Web search endpoint backed by a public search provider
- Browser voice input where supported
- Recent-search suggestions stored in browser local storage
- Images, videos and news shortcuts
- Optional local SQLite index, crawler and BM25-style ranking

## Project structure

- `index.html` — public search homepage
- `api/search.js` — Vercel Node.js serverless search endpoint
- `vercel.json` — Vercel function configuration
- `local_backend/main.py` — optional local Python/FastAPI app and crawler
- `local_backend/requirements.txt` — local Python dependencies
- `START_HERE.txt` — beginner setup notes

## Important limitations

- Public web results come from DuckDuckGo; they are not generated from a proprietary index owned by this project.
- The public search provider may rate-limit requests or change its HTML.
- The hosted serverless service does not store the Python SQLite index. The local crawler/index is for running on your computer.
- Voice search depends on browser support and microphone permission.
- Search history is kept in the current browser and is not uploaded.
