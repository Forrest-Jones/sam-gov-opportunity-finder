# SAM.gov Opportunity Finder

A local tool that turns the SAM.gov opportunities API into a daily bid desk: it pulls live solicitations by NAICS code, scores and filters them, and generates a review packet from a single fact bank. A person still approves and sends every bid. Nothing is submitted automatically.

This repository is a portfolio copy of a production internal tool. It is meant to be cloned, filled in with your own company facts, and run on your machine or a small host.

## What it does

- **Pulls live opportunities** from `api.sam.gov` for each NAICS code on a business profile (solicitations, combined synopsis/solicitations, presolicitations, and sources sought). If `SAM_API_KEY` is not set, the same search reads SAM.gov's public Contract Opportunities CSV extract, which needs no key.
- **Scores and ranks** notices with a transparent heuristic: set-aside fit, deadline window, priority Product Service Codes, title keywords, and place of performance. The score is a triage aid, not a bid decision.
- **Filters eligibility.** Set-asides the business does not hold (8(a), HUBZone, SDVOSB, WOSB unless certified, and so on) are hidden by default. Supply buys, expired notices, and award/justification postings are dropped. Sources Sought notices are not treated as solicitations.
- **Builds proposal packets from one fact bank.** UEI, CAGE, signatory, insurance, past performance, credentials, and labor rates live in `company.toml`. Each packet is a folder with a checklist, a draft proposal or capability statement, a price sheet seeded from the rate card, a cover email addressed to the contracting officer, and the solicitation's own attachments.
- **Keeps a human in the loop.** Every bid is a signed federal offer. The tool prepares; a person reviews, fills what is still blank, approves draft language, and sends. There is no SAM.gov submission API, and this project does not invent one.
- **Runs as a CLI or a local web app.** The same pipeline powers a command-line search, a Flask bid desk, and an optional daily GitHub Action with an email digest.

## Architecture and data flow

```
SAM.gov API  ──►  find_opportunities.py
                      │
                      ├─ filter (set-aside, deadline, PSC, skip lists)
                      ├─ score and rank
                      ├─ sqlite state  (notices already seen)
                      └─ optional email digest of the top N
                              │
                              ▼
                     packet.py / capability.py
                      │  reads company.toml (the fact bank)
                      │  writes packets/<profile>/<notice>/
                      ▼
                     webapp  (review, fill [[FILL]] blanks, approve drafts)
```

State, drafts, and packets are local (or on a mounted volume if you deploy). Secrets stay in `.env.local` or the host's environment, never in the repo.

Two work-type **profiles** ship as examples — `services` (professional, financial, administrative, and construction) and `industrial` (waste, remediation, environmental, and machinery). Each has its own NAICS list, keywords, score threshold, state file, and drafts folder, because mixing unlike work in one search buries the shortlist. Both can share a single SAM registration if you copy the same identity fields into both tables.

## Design choices

- **Nothing is invented.** A fact that is not in the fact bank appears as a visible `[[FILL: ...]]` marker in the packet. A fabricated UEI or past-performance reference on a federal submission is a false statement, so a hole that is obviously a hole is the only honest alternative.
- **Deterministic fill.** Rebuilding a packet is safe to run daily. If facts changed and you have not edited a file, that file is regenerated. If you have edited it, it is left alone. A missing generated file is rewritten; a filled blank is not guessed back into existence.
- **Credentials are mapped narrowly.** An Enrolled Agent does not satisfy a licensed-CPA requirement. Permits, clearances, and bonding are treated the same way: only an exact match clears a gate.
- **Sources Sought get a capability response, not a priced bid.** A market-research notice has no line items and no award. The belt will not build a price sheet for one.
- **The daily shortlist is small on purpose.** The default is the top two notices, so the day's decision is which of the two to bid, not a scroll through fifty maybe-matches.

## Tech

Python 3.11+ (3.12 in CI and Docker). `requests` for the SAM.gov API; `tomllib` / `tomli` for the fact bank; Flask and gunicorn for the web UI; SQLite for seen-notice state. Docker, with deploy configs for Fly.io, Render, and Railway. GitHub Actions for tests, an optional daily search, and publishing a container to GHCR.

## Setup

```bash
git clone https://github.com/Forrest-Jones/sam-gov-opportunity-finder.git
cd sam-gov-opportunity-finder
pip install -r requirements.txt -r webapp/requirements.txt

cp company.example.toml company.toml   # gitignored; never commit a filled copy
# Edit company.toml with your legal name, UEI, CAGE, signatory, and the rest.

export SAM_API_KEY="your-key-here"     # optional; sam.gov → Account Details → Get API Key
```

If a key has ever been pasted into a chat or committed, rotate it before using it here.

A key is optional. Without one, `find_opportunities.py` downloads the public Contract Opportunities CSV from SAM.gov and ranks that extract. The API is still preferred when a key is present, because it can also fetch attachment links.

Optional, for the email digest:

```bash
export GMAIL_USER="you@example.com"
export GMAIL_APP_PASSWORD="xxxx xxxx xxxx xxxx"
```

Use a Gmail App Password (Google Account → Security → 2-Step Verification → App passwords), not your regular Gmail password.

Check what the fact bank still needs:

```bash
python3 company.py --profile services
```

## Usage

```bash
# Search (prints the top 2; write the full ranking with --csv)
python3 find_opportunities.py --profile services --no-email
# Same search with no API key: omit SAM_API_KEY and the public CSV extract is used.

# Build up to two new packets from the ranked list
python3 find_opportunities.py --profile services --batch 2

# Everyday use: the bid desk in the browser
python3 webapp/app.py          # then open http://localhost:8000
```

On macOS the app defaults to port 8000 because AirPlay Receiver holds 5000. If 8000 is taken: `PORT=9000 python3 webapp/app.py`.

The web UI can also store the API key in a local `.env.local` (gitignored) so you do not have to export it every session. Double-click `start.command` on a Mac to launch it.

See `python3 find_opportunities.py --help` for the full option list (posted-days window, deadline window, eligibility overrides, custom state/drafts paths, digest recipient).

## Deploy

The same web app can be hosted. `Dockerfile`, `fly.toml`, `render.yaml`, and `railway.json` are in the repo. **Fly.io** is the best free option if you want seen-notice history and packets to survive redeploys (it supports a persistent volume). A public deploy requires `APP_PASSWORD` and `SAM_API_KEY`; without a password the app refuses to serve. Details are in [DEPLOY.md](DEPLOY.md).

```bash
# After `fly launch --no-deploy` (keep the existing fly.toml):
fly volumes create contract_finder_data --size 1 --region dfw
fly secrets set APP_PASSWORD='<long random password>' SAM_API_KEY='<your key>'
fly deploy
```

The Fly app name in `fly.toml` is the generic `contract-finder`. Change it when you claim your own app.

## Tests

```bash
pip install pytest
pytest
```

They run on every push via `.github/workflows/test.yml`. Tests that need a filled fact bank use `tests/fixtures/company.toml` (placeholder data, not a real company). The shipped `company.example.toml` is asserted to parse, stay blank, and keep its keys intact.

## What this does not do

- Submit bids, proposals, or any response to a contracting officer
- Invent prices, hours, past performance, or certifications
- Auto-decide go/no-go
- Guarantee eligibility — confirm size standard and certification status yourself before treating a notice as biddable
