# Elsevier Download V1 — Pitfalls & Troubleshooting History

## 1. Web CDN is behind Cloudflare — the killer fact

The ScienceDirect **Web** full-text PDF lives on `pdf.sciencedirectassets.com` /
`*.sciencedirectassets.com`, which sit behind a **Cloudflare managed challenge**.
Every automated attempt to fetch the PDF from the Web returns a ~348-byte challenge
HTML page, not the PDF:

- `requests` replay of browser headers → challenge page.
- Real Edge via CDP (`connect_over_cdp`) navigating the article → challenge page.
- `scansci-pdf` skill (MCP + CLI) → no luck; its browser-first layer even falls back to
  Sci-Hub (disabled), and the Windows CLI won't spawn (`spawn UNKNOWN`).

**Resolution:** the only reliable full-text channel is the official **Elsevier API** at
`api.elsevier.com/content/article/DOI/<doi>?apiKey=<KEY>&httpAccept=application/pdf`.
That host has **no Cloudflare front-end**, so it serves the PDF directly with a valid
API key + entitlement. Always assert the response starts with `%PDF`.

## 2. API endpoint: prefer DOI over PII

- `GET /content/article/DOI/<url-encoded-doi>` — works for all our articles.
- `GET /content/article/PII/<pii>` — returns **404** for a subset of older articles
  (e.g. some 1972–1994 CPL papers). If you must use PII and get 404, fall back to DOI.

## 3. API key + entitlement / IP

- Free key from https://dev.elsevier.com.
- Institution must enable **Full-Text Article Retrieval API**. If entitlement is
  IP-restricted, **connect the institution VPN first** — otherwise the API returns a
  `service-error` JSON with a 200 status but a non-PDF body.
- Pass the key via `--key` or `ELSEVIER_API_KEY`. Never hard-code it in the script.

## 4. SI detection: reachable but usually empty for old papers

- SI assets on `els-cdn.com` are **not** Cloudflare-gated and are fetchable via the
  real Edge (CDP).
- The detector opens the article page and looks for `mmc` / `attachment` / `els-cdn` /
  `supplementary` anchors.
- **Pre-2000s articles almost never have electronic SI** → "无 SI" is the expected
  outcome, NOT a failure. Don't burn time retrying.
- The article *page* itself is Cloudflare-gated; SI detection can hit HTTP 429 /
  challenge. That does NOT affect the main PDF (which comes from the API). If you only
  need PDFs, use `--no-si` and skip Edge entirely.

## 5. HTTP 429 during SI detection

Rate limit on the Web article page. The batch script backs off; the main PDF is already
saved. Re-run later (limit cleared) or just use `--no-si`. Increasing `--interval`
helps for large batches.

## 6. Interrupted runs — trust disk over state file

`elsevier_done.json` is written **only at the end** of a run. If a run is killed
mid-way (Edge closed, session ended), the file may show far fewer DOIs than actually
downloaded. The batch script re-validates every PDF on disk (`%PDF` header + size) and
skips existing ones before re-downloading the rest, so **re-running with the same
command is safe and idempotent**. Always verify completion by counting valid PDFs on
disk, not by reading the state file.

## 7. Filename convention

`doi.replace('/', '_')` keeps the parentheses (Windows allows them). A manual single-PDF
download and the batch run must use the SAME naming so resume/cleanup scripts match —
don't strip parentheses in one path and keep them in another (that caused a duplicate
during the first smoke test).

## 8. Don't close the user's browser

With CDP, `browser.close()` kills the user's real Edge. Only close your own `page`.
