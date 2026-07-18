---
name: elsevier-download-v1
description: "Download Elsevier (ScienceDirect, 10.1016 DOIs) academic papers (main PDF) and their Supplementary Information through the official Elsevier API plus the user's REAL Edge browser via CDP. Use when a user asks to download an Elsevier/ScienceDirect paper or its SI - a sciencedirect.com URL, a 10.1016 DOI, or a PII - or to batch-download all Elsevier papers from an HTML reference list. Handles breakpoint resume, a per-file interval to avoid bans, and correctly recognizes that older (pre-2000s) papers usually have NO electronic SI. Mirrors the acs-download-v1 / wiley-download-v1 / springer-download-v1 transport family, but uses the api.elsevier.com channel for the main PDF because the Web CDN is locked behind Cloudflare."
agent_created: true
---

# Elsevier Download V1

## Overview

Download Elsevier (ScienceDirect) journal papers and their Supplementary Information
(SI) with a two-channel approach:

- **Main PDF** goes through the official **`api.elsevier.com` Article Retrieval API**
  (`/content/article/DOI/<doi>`). This endpoint has **no Cloudflare front-end**, so it
  is the only channel that reliably returns the full-text PDF. It needs a free Elsevier
  API Key plus the institution's "Full-Text Article Retrieval" entitlement (usually
  campus-IP gated — connect the institution VPN first if you get entitlement errors).
- **SI (supplementary material)** is best-effort: a real Edge browser (CDP debug port)
  opens the article page, extracts the real SI link, and downloads it from
  `els-cdn.com` (which is NOT behind Cloudflare). Most older papers (pre-2000s) have no
  electronic SI, so the detector usually reports "no SI" — that is expected, not a bug.

Production run (2026-07-15) used this to pull **64 main PDFs** (Chemical Physics
Letters 36 + Tetrahedron Letters 28) from the 含氟卡宾 collection. All 64 main PDFs
landed as valid `%PDF`; essentially none had electronic SI (1972-2001 articles).

## When To Use

- User asks to download an Elsevier / ScienceDirect paper or its SI (`10.1016/...` DOI,
  a PII like `S0009261472871793`, or a `sciencedirect.com/science/article/pii/...` URL).
- User asks to batch-download all Elsevier papers listed in an HTML reference list.
- Target host is `sciencedirect.com` or the DOI prefix is `10.1016/`.

Do NOT use for non-Elsevier sites (use `acs-download-v1` for ACS, `wiley-download-v1`
for Wiley, `springer-download-v1` for Springer / `10.1007`). Note: `10.1016` is the
Elsevier prefix — this skill covers it; `10.1007` is Springer and is NOT covered here.

## Prerequisites

### 1. Elsevier API Key (required for the main PDF)

Get a free key at https://dev.elsevier.com (register, create an app). The institution
must have "Full-Text Article Retrieval API" enabled; if entitlement is IP-restricted,
**connect the institution VPN before running**. Provide the key either via
`--key <KEY>` or the `ELSEVIER_API_KEY` environment variable.

### 2. Real Edge in debug mode (optional, only for SI detection)

SI download reuses the user's logged-in Edge over CDP. If the port is already up
(probe `http://127.0.0.1:9229/json/version`) you can skip this. Otherwise, with the
user's consent:

1. Close Edge to release the profile lock: `Stop-Process -Name msedge -Force` (PowerShell).
2. Relaunch with the SAME profile + a debug port (headful, login/cookies persist):
   ```
   Start-Process msedge -ArgumentList `
     "--remote-debugging-port=9229", `
     "--user-data-dir=C:/Users/linti/AppData/Local/Microsoft/Edge/User Data"
   ```
3. Poll until ready: `curl -s http://127.0.0.1:9229/json/version` returns a Browser
   version string.

NOTE: if `curl 9229` returns empty after Edge "opened", a brand-new window likely reused
an existing non-debug Edge process. Kill ALL msedge first, then relaunch with the flag.
If you only need the main PDF, you can skip Edge entirely — `--no-si` makes the batch
script skip the CDP connection.

Environment:
- Python w/ requests + playwright: `C:/Users/linti/.workbuddy/binaries/python/envs/default/Scripts/python.exe`
- Default output dir: `D:/BaiduNetdiskDownload/含氟卡宾20260713` (override via `--out`).
- CDP endpoint: `http://127.0.0.1:9229`.

## Usage

### 1. (Batch) Extract Elsevier DOIs from an HTML list

```bash
python parse_elsevier.py "D:/BaiduNetdiskDownload/含氟卡宾清单.html" elsevier_items.json
# optional: only a specific journal group
python parse_elsevier.py "D:/BaiduNetdiskDownload/含氟卡宾清单.html" cpl.json --group "Chemical Physics Letters"
```

Produces a JSON with `groups` (group-name -> [dois]) and a flat `dois` list, Elsevier
(`10.1016/`) only, de-duplicated. The batch script reads `['dois']`.

### 2. Download

```bash
# Single paper (by DOI)
ELSEVIER_API_KEY=xxxx python dl_elsevier_api.py --doi "10.1016/0009-2614(72)87179-3" --out paper.pdf

# Single paper (by PII)
ELSEVIER_API_KEY=xxxx python dl_elsevier_api.py --pii S0009261472871793 --out paper.pdf

# Batch from the JSON list (breakpoint resume: already-downloaded skipped)
ELSEVIER_API_KEY=xxxx python dl_elsevier_batch.py --list elsevier_items.json --interval 15

# Main PDF only, skip SI detection (no Edge needed)
ELSEVIER_API_KEY=xxxx python dl_elsevier_batch.py --list elsevier_items.json --no-si

# Custom output dir
ELSEVIER_API_KEY=xxxx python dl_elsevier_batch.py --list elsevier_items.json --out "D:/out"
```

State files (created next to the current working directory): `elsevier_done.json` (main
PDFs done), `elsevier_nosi.json` (DOIs confirmed without SI), `elsevier_si.json`
(DOI -> SI file list). **IMPORTANT:** state is flushed only at the very end of a run; if
a run is interrupted, re-run and it will re-verify each PDF on disk (skipping ones that
already exist with a valid `%PDF` header) before re-downloading the rest. So interruption
is safe — just relaunch with the same command.

## Key Pitfalls (read before debugging)

1. **Web CDN is behind Cloudflare — do NOT fetch the PDF from sciencedirect.com.**
   `pdf.sciencedirectassets.com` / `*.sciencedirectassets.com` return a ~348-byte
   managed-challenge page to every automated request (requests replay, CDP-attached
   Edge, even direct navigation). The only reliable full-text channel is the official
   **API** at `api.elsevier.com/content/article/DOI/<doi>?apiKey=...&httpAccept=application/pdf`,
   which has no Cloudflare front-end. Always verify the first 4 bytes are `%PDF`.
2. **PII endpoint 404s for many articles — prefer the DOI endpoint.** The batch script
   uses `/content/article/DOI/<doi>` (URL-encoded). The `/PII/<pii>` endpoint returns
   404 for a subset of older articles; if you must use PII, fall back to DOI on 404.
3. **API key + entitlement.** A 200 with non-PDF body means entitlement/IP failure
   (read the JSON `service-error` message). Connect the institution VPN and retry. Key
   goes in `--key` or `ELSEVIER_API_KEY`; never hard-code it in the script.
4. **SI on `els-cdn.com` is reachable but usually empty for old papers.** The SI
   detector opens the article page via CDP and looks for `mmc` / `attachment` /
   `els-cdn` / `supplementary` anchors. Pre-2000s articles almost never have electronic
   SI, so "无 SI" is the normal outcome — do not treat it as a failure. The Web article
   page itself is also Cloudflare-gated, which is why SI detection can hit HTTP 429 /
   challenge; the MAIN PDF is unaffected (it comes from the API).
5. **HTTP 429 on SI detection = rate limit, not a blocker.** The detector backs off and
   the paper still gets its main PDF. Just re-run with `--no-si` later if you want SI
   and the limit has cleared, or increase `--interval`.
6. **Don't rely on the batch state file for progress.** `elsevier_done.json` is only
   written at the end. If a run is killed mid-way, the file may show far fewer DOIs than
   actually downloaded. Trust the PDFs on disk (validate `%PDF` header) over the state
   file; re-run resumes from disk.
7. **Ban avoidance:** default `--interval 15` (seconds between each download). The API
   channel is gentler than Web scraping, but keep the interval for large batches.
8. **Do NOT `browser.close()`** on a CDP-connected real browser — it kills the user's
   Edge. Only close your own page.

## Resources

- `scripts/dl_elsevier_batch.py` — batch downloader: main PDF via API (DOI endpoint),
  best-effort SI via CDP, breakpoint resume (disk-validated), `--list` / `--interval` /
  `--no-si` / `--out`. Run with the venv python above.
- `scripts/dl_elsevier_api.py` — single-paper API downloader: `--key` / `--pii` / `--doi`
  / `--out`; reads `ELSEVIER_API_KEY` from env if `--key` omitted.
- `scripts/parse_elsevier.py` — extract Elsevier (`10.1016/`) DOIs from an HTML
  reference list into the `--list` JSON, optionally filtered by journal group name.
- `references/pitfalls.md` — extended troubleshooting history (Cloudflare Web CDN block,
  API vs PII endpoint, entitlement/IP errors, interrupted-run resume).
