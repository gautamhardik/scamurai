<p align="center">
  <img src="docs/media/banner.png" alt="Scamurai: a scam message cut in two. Don't pay. Don't click. Check first." width="100%">
</p>

<h1 align="center">Scamurai: is this real?</h1>

<p align="center">
  <b>Paste a message, upload a screenshot or enter a link.<br>Scamurai checks every claim against the live web and shows you the proof.</b>
</p>

<p align="center">
  <a href="https://github.com/gautamhardik/scamurai/actions/workflows/ci.yml"><img src="https://github.com/gautamhardik/scamurai/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12-16130f" alt="Python 3.12">
  <img src="https://img.shields.io/badge/tests-759%20passing-2f7d5b" alt="759 tests passing">
  <img src="https://img.shields.io/badge/SerpApi-6%20Google%20engines-d93a1f" alt="SerpApi: 6 Google engines">
  <img src="https://img.shields.io/badge/English%20%C2%B7%20%E0%A4%B9%E0%A4%BF%E0%A4%82%E0%A4%A6%E0%A5%80%20%C2%B7%20Hinglish-27456b" alt="English, Hindi, Hinglish">
  <img src="https://img.shields.io/badge/license-MIT-16130f" alt="License: MIT">
</p>

<p align="center">
  <a href="https://scamurai-india.vercel.app"><b>▶ Try the live demo</b></a> (recorded examples, no sign-in)
</p>

<p align="center">
  <a href="#see-it-in-action">Demo</a> ·
  <a href="#what-scamurai-does">How it works</a> ·
  <a href="#how-scamurai-uses-serpapi">SerpApi</a> ·
  <a href="#the-risk-engine">Risk engine</a> ·
  <a href="#measured-results">Results</a> ·
  <a href="#quick-start">Quick start</a>
</p>

---

**Scamurai** (scam + samurai) checks suspicious messages, screenshots, links and phone numbers. You paste or upload the message. Scamurai pulls out the claims it makes and **checks each claim against live web evidence through SerpApi**. It then returns a calm, source-cited risk report in English, Hindi or Hinglish, and one tap switches any report between English and हिंदी.

> Scamurai doesn't classify a message from its wording. It checks the message's claims against the live web, and every warning links to its source.

## See it in action

<p align="center">
  <img src="docs/media/demo.webp" alt="Scamurai checking a fake SBI KYC text: it reads the claims, runs four Google searches, then gives a High risk verdict of 91 with 7 warning signs" width="100%">
</p>

<p align="center"><sub>The real app checking a fake SBI KYC text. The search evidence was recorded from live Google searches on 7 October 2026 and is replayed here, with the steps slowed down so you can read them.</sub></p>

## At a glance

| | |
|---|---|
| **The problem** | Fake KYC links, electricity cut-offs, "digital arrest" threats, fake helplines and job fees. Checking one properly takes about 15 minutes, so most people don't. |
| **What it does** | Reads the claims in a message, checks each one with **6 Google engines through SerpApi**, and scores the evidence with fixed rules. |
| **What's different** | The AI only reads. It never decides the verdict, and every warning shows its source. |
| **Measured** | On 60 blind messages, the rules alone (no AI, no search) flagged 13 of 30 scams, wrongly flagged 1 of 30 genuine messages and called no scam safe. On the 30 messages used while building it, the full version flagged 10 of 10 scams ([details](#measured-results)). |
| **Try it, no keys** | [scamurai-india.vercel.app](https://scamurai-india.vercel.app), or `uv sync && uv run scamurai demo` |

**Track:** Knowledge & Public Interest · **Built for:** SerpApi India Hackathon 2026

---

## The problem

Almost every phone in India receives messages like these:

- "Your electricity will be cut tonight, pay ₹13 here"
- "Your KYC is pending"
- "Your parcel is held at customs"
- "You're selected, pay a refundable registration fee"
- Deals at 90% off
- "Customer-care" numbers found through search

Checking even one of them properly takes about 15 minutes. You'd have to find the real company's website, look up the number, search for complaints and compare prices. Most people don't, and the result is a constant stream of losses to cyber fraud.

## The insight

**Scammers reuse their scripts, phone numbers, product photos, domains and addresses, and each reuse leaves a trace on the web.**

- A fake electricity SMS matches news reports about that exact script.
- A "₹1,499 Nike" deal uses a photo that Google Lens finds on Nike India and Myntra at ₹6,300–₹9,000.
- A fake HR email comes from Gmail, while the company's official domain is infosys.com.
- The "office" address resolves on Google Maps to apartment buildings.

A language model reading the message alone can only guess. Live search finds the evidence.

## What Scamurai does

<p align="center">
  <img src="docs/media/how-it-decides.png" alt="How Scamurai decides: a message, the AI reads the claims, live Google searches, rules weigh the evidence, the verdict" width="100%">
</p>

1. **Reads the claims.** It extracts who the message claims to be, plus every phone number, link, email, UPI ID, amount, product, price, job, address and app it mentions. Screenshots in Hindi work too. Every value must appear in the text you gave, or in the model's transcription of your screenshot (it is *grounded*), so a number the model invents can't be searched.
2. **Plans the checks.** A rules-based planner chooses only the searches that matter for this kind of message. It plans at most 8 searches in 2 rounds.
3. **Searches the live web through SerpApi.** It uses Google Search, News, Lens (with the Image API), Shopping, Jobs and Maps.
4. **Weighs the evidence.** A transparent formula turns evidence into a risk level. The AI never sets the score.
5. **Explains.** The report gives a verdict, a confidence level, flags with sources, and what to do next (1930, cybercrime.gov.in, Chakshu).

| | |
|---|---|
| ![Hindi report for a fake electricity SMS](docs/screenshots/report-hindi.png) | ![A genuine SBI alert confirmed on SBI's own contact page](docs/screenshots/report-genuine.png) |
| A Hindi screenshot gets a Hindi report, citing Times of India, Business Standard and Indian Express coverage of this scam. | A genuine SBI alert: the helpline is confirmed on SBI's own contact page, and the report says so with a link. |
| ![A fake sneaker deal: Google Lens finds the product photo on real listings at ₹6,300–₹9,000](docs/screenshots/report-deal.png) | ![A fake Infosys job offer: High risk 92 with 8 warning signs](docs/screenshots/report-job.png) |
| A "₹1,499 Nike" deal: Google Lens finds the same photo on Myntra, Nike India and VegNonVeg at ₹6,300–₹9,000. | A fake job offer: a registration fee, a Gmail sender, a number Infosys doesn't list, and an "office" that Google Maps shows is residential. |

---

## How Scamurai uses SerpApi

SerpApi supplies all of Scamurai's web evidence. Without it, Scamurai can only look for wording patterns, so it can't show who reported a number or what a product really costs. Each engine answers one specific question:

| Engine | Question it answers | How Scamurai queries it | What it can prove |
|---|---|---|---|
| **Google Search** (`google`) | What is the claimed organisation's official website and contact? | `"{org}" official website` (knowledge graph + top result) | The link or email domain isn't the organisation's (**I2**); all links are official (**T2**) |
| **Google Search** | Has this exact number, UPI ID or domain been reported? | `"7000012345" OR "70000 12345" OR "+91 70000 12345"` / `"{upi}"` / `"{domain}"` | Reported in scam posts on independent sites (**W1/W12/W2**); no result mentions the domain (**W4**, cites the search so you can re-run it) |
| **Google Search** (round 2) | Does the official site list this number? | `site:{official} ("…")` | Listed on an official contact page (**T1**), or not listed (**W3**) |
| **Google News** (`google_news`) | Has this kind of message been reported as a scam? | Curated per-scheme query (e.g. `electricity bill disconnection SMS scam`) | Independent news reports of this kind of scam (**W6**); the brand is often impersonated (**W7**). Context only: they count only when the message itself shows a scam's mechanics |
| **Image API + Google Lens** (`google_lens`) | Where else does this product photo appear, and at what price? | Upload the screenshot (≤480 KB, 0 credits) → `image_id` | The photo (or a near-identical one) is on real listings (**W9**); real ₹ prices for the same product |
| **Google Shopping** (`google_shopping`) | What does this product really cost? | `{brand} {product}`; only if Lens finds fewer than 3 prices | Price far below the median real price (**W8**), or plausible (**T5**) |
| **Google Jobs** (`google_jobs`) | Is this company actually hiring for this role? | `{role} {company} {city}` | No matching listing (**W10**) or a match (**T3**) |
| **Google Maps** (`google_maps`) | Is the company really at this address? | The address from the message | The address resolves to homes or hotels (**W11**), or matches the company (**T4**) |

**Using credits carefully** (the free plan allows 250 searches a month):
- Every response is cached in SQLite, keyed by engine plus normalized parameters (never the API key). Lens results are keyed by the image's hash, because upload IDs expire.
- Identical searches within one investigation share a single request.
- Each investigation is limited to 8 searches and 2 rounds, with a daily cap and a credit reserve read from SerpApi's free account endpoint.
- Once SerpApi reports the quota is used up, queued searches are skipped instead of retried.
- The 10 demo scenarios replay from recorded real responses at zero credits.

---

## The risk engine

The LLM only reads the message. The score comes from fixed, documented rules:

```
trustᵢ = 1 − Π (1 − vⱼ · cⱼ)               over trust signals about the same item as warning sign i
points = round(100 · (1 − Π (1 − wᵢ · cᵢ · (1 − 0.75 · trustᵢ))))    → risk points, not a probability
```

Confirmation counts **per item**. Quoting a bank's real helpline says nothing about the link, the second number or the OTP request next to it, so it can't lower their weight.

Each signal has a fixed weight **w** and a confidence **c**. The confidence comes from its evidence, for example 0.60 / 0.80 / 0.95 for 1 / 2 / 3+ independent sites. There are 42 signals in four groups:

- **Identity:** lookalike domain, official-domain mismatch, free-mail sender, punycode, helpline that is a personal mobile number, an authority collecting money to a personal UPI ID, a form or page anyone can create (Google Forms, Sites…) used in an organisation's name, a link to a bare IP address, a link written to dodge filters ("dot in", look-alike letters).
- **Web evidence:** reported number, UPI ID or domain, reported scam pattern, price anomaly, reused photo, missing job listing, address mismatch, and others.
- **Message patterns:** OTP or remote-access requests, app installs (APK files), requests for ID or bank details, "don't tell anyone", upfront fees, money demanded under threat of arrest ("digital arrest"), a family emergency that needs money, "sent by mistake, send it back", a prize to claim by phone, paid "tasks", threats, payment requests, hidden instructions aimed at AI tools, risky TLDs, and others.
- **Trust:** number on an official site, links to the official domain, matching job listing, Maps match, plausible price.

**Gates that keep weak evidence from producing strong verdicts:**

- **G1:** *High risk* requires either one strong identity or web signal (c ≥ 0.6 and w·c ≥ 0.25) or a critical request (OTP or PIN, an upfront fee, or money demanded under threat of arrest). The absence of results alone can never make something high risk.
- **G2:** If only message patterns fired, the score is capped at 55.
- **G3:** If an official source confirms an entity that also has risk evidence (scammers spoof real helplines), the verdict is *Be careful – mixed evidence*.
- **G4:** *No major warning signs* needs positive confirmation: an official page that shows the number, or links on the official domain. A real job listing isn't enough: it says nothing about who sent the message.
- **G5:** It also needs **every** number, link, email and payment ID in the message to be confirmed, **no warning sign of any kind**, nothing asked of the reader, and a text made up only of recognised notice sentences (a debit alert, a statement, a delivery update). Otherwise the verdict is *Couldn't verify*. A request for an OTP, a fee or an app install is never below *Be careful*.
- **Coverage:** If too few checks finished, or nothing could be checked, the verdict is *Couldn't verify* rather than "safe".

| Level | When |
|---|---|
| **High risk** | 65+ points and G1 satisfied |
| **Be careful** | 35–64 points, or a high score demoted by G1 or G3 |
| **No major warning signs** | Under 35 points, checks completed and everything confirmed (G4, G5). The report adds "doesn't guarantee it's genuine". |
| **Couldn't verify** | Under 35 points without confirmation, or too little evidence either way |

**Citation rule.** Every flag cites evidence. Web and trust flags must cite a search result or an official reference, and a flag that can't is dropped. Message-pattern flags quote the exact sentence. Click **How Scamurai decided** in any report to see each signal's w, c and contribution.

**Safeguards against false positives:**
- A scam word must appear *in the same result* as the number or domain, and for numbers and UPI IDs it must be scam-specific ("scam", "fake", "cheated", "ठगी"): words like "complaint" or "fraud" also appear on helpline directories and on banks' own fraud warnings.
- **A website can't vouch for itself.** A domain the message supplies is never accepted as the claimed organisation's official site, even when it ranks first for a made-up company name.
- A number counts as official only when an official **contact or help page** visibly shows it in the search result, never on a product, seller or forum page, where scammers plant fake helplines.
- News about a kind of scam counts only when the message itself shows that scam's mechanics, so a genuine SBI alert doesn't inherit every "SBI scam" headline.
- A merchant UPI ID in a transaction notice ("debited … to VPA swiggy@icici") isn't treated as a request to pay.
- Several results from the same site count as one source.
- Official helplines quoted in fraud warnings need 3 or more independent reports before they're flagged.
- Big platforms are never treated as suspicious domains, but pages anyone can publish on them never confirm a sender either.
- "Court", "police station" or "video call" in an ordinary message isn't a threat: extortion needs a threat of arrest, or an authority that also accuses the reader.
- Safety advice ("never share your OTP") isn't a request, while "share the OTP, don't tell anyone" is.
- Lens prices are filtered to the same product, so "Jordan 1 Low" is never compared with "Jordan 1 High".
- Sender IDs and generic roles ("Electricity Officer") are not treated as organisations.

---

## Supported scams

| Type | Example | Main checks |
|---|---|---|
| Fake authority or company message | Electricity cut-off, KYC, bank block, courier, "digital arrest" | Link vs official domain, news reports of the pattern, number reputation |
| Fake customer-care number | "Amazon customer care 98765…" | Official contact pages, helpline is a mobile number, complaint reports |
| Too-good-to-be-true deal | "Nike ₹1,499, 90% off" | Google Lens photo matches and prices, Shopping prices, lookalike shop domain |
| Fake job offer | "Selected! Pay a ₹2,500 registration fee" | Free-mail sender, Google Jobs, Google Maps address, fee request |
| Task scam | "Like videos and earn ₹3,000/day" | Paid-task hook, news reports of the pattern |
| App install (APK) | "e-Challan pending, install RTO_Challan.apk" | App sent in a message, news reports of the pattern |
| "Digital arrest" / extortion | "CBI officer: stay on video call, send a deposit" | Threat + payment, personal UPI ID for an authority, UPI reputation, news reports |
| Anything else | Vague openers, unknown links | Returns *Couldn't verify* rather than guessing |

## Measured results

A 30-message evaluation set ([`eval/messages.json`](eval/messages.json)) in English, Hindi and Hinglish:
- **10 genuine messages** in the style of real senders: SBI, IRCTC, UIDAI, Amazon, Swiggy, Flipkart, EPFO, Tata Power, the Income Tax Department, and a friend.
- **10 scams.**
- **10 ambiguous messages** with too little to decide either way.

Run it with `uv run python scripts/evaluate.py` (rules only, free) or add `--live`.

| | Live (AI reader + SerpApi) | Rules only (no AI, no search) |
|---|---|---|
| Scams flagged (*High risk* or *Be careful*) | **10/10** (6 high risk, 4 be careful) | 10/10 |
| Genuine messages wrongly flagged | **0/10** | 0/10 |
| Genuine messages positively confirmed (official page or domain) | 5/10 (the other 5: *Couldn't verify*) | 1/10 |
| Ambiguous messages kept at *Couldn't verify* | 10/10 | 10/10 |
| SerpApi credits for all 30 | 42 (first run; re-runs hit the cache) | 0 |

The live column was measured on version 0.3.0 (23 December 2026), with every message read by the AI reader ([`eval/results-live-0.3.0.json`](eval/results-live-0.3.0.json)). It hasn't been repeated on 0.4.0. The rules-only column is from 0.4.0, which confirms fewer genuine messages on purpose: *No major warning signs* now needs the whole text to be a recognised notice, so a scam can't borrow a real helpline to look safe.

**On messages it wasn't built around.** [`eval/blind.json`](eval/blind.json) holds 60 more messages, written without seeing the rules. With the rules alone (no AI, no search):

| | Version 0.3.0 | Version 0.4.0 |
|---|---|---|
| Scams flagged | 10/30 | **13/30** |
| Scams called safe | 0/30 | **0/30** |
| Genuine messages wrongly flagged | 1/30 | **1/30** |

The scams it doesn't flag come back as *Couldn't verify*. The AI reader and live search add evidence the rules can't see, but the full version hasn't been measured on this set yet. The rules are not tuned on it.

**Read these numbers with care.** The set is small and hand-written by the developer, and it was used while fixing bugs, so it is not a held-out test. Its main job is catching false alarms: the live run found one (a genuine SBI debit alert scored *High risk*), and [docs/AUDIT.md](docs/AUDIT.md) explains the fix.

---

## Quick start

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 automatically.

```bash
git clone https://github.com/gautamhardik/scamurai && cd scamurai
uv sync
uv run scamurai demo          # replay mode: recorded real evidence, no keys or network → http://127.0.0.1:8000
```

<p align="center">
  <img src="docs/screenshots/home.png" alt="The Scamurai home page: paste a message, add a screenshot, or try a real-world example" width="720">
</p>

**Live mode** needs a free [SerpApi key](https://serpapi.com/users/sign_up) and a free [OpenRouter key](https://openrouter.ai/keys):

```bash
cp .env.example .env      # add SERPAPI_API_KEY and OPENROUTER_API_KEY
uv run scamurai serve         # http://127.0.0.1:8000
```

Without uv: `pip install -e . && python -m scamurai serve`.

### Command line

```bash
uv run scamurai check "Your SBI account will be blocked today. Update KYC at sbi-kyc-update.in"
uv run scamurai check --image screenshot.jpg
uv run scamurai check --scenario nike_deal --replay     # any demo scenario, offline
uv run scamurai record --all                            # re-record demo scenarios from live searches
uv run scamurai doctor                                  # keys, SerpApi credits, model availability
uv run scamurai token create "Asha"                     # access for one person on a deployed server
uv run scamurai backup copy.sqlite3                     # safe while the server runs
uv run scamurai feedback                                # verdicts readers voted right or wrong
```

### Running it for other people

[docs/DEPLOY.md](docs/DEPLOY.md) covers Docker, HTTPS, per-person access tokens, limits, monitoring and backups. It runs as one server; it can't be spread over several.

### Environment variables

<details>
<summary>All settings</summary>

| Variable | Default | Purpose |
|---|---|---|
| `SERPAPI_API_KEY` | — | Live searches |
| `OPENROUTER_API_KEY` | — | Reading messages and screenshots. Without it, Scamurai falls back to rules-only extraction. |
| `SCAMURAI_MODE` | `live` | `replay` serves recorded evidence |
| `SCAMURAI_MAX_SEARCHES` | `8` | Searches per investigation |
| `SCAMURAI_DAILY_SEARCH_CAP` | `80` | Live searches per day |
| `SCAMURAI_MIN_CREDITS_RESERVE` | `10` | Stop live searching below this many SerpApi credits |
| `SCAMURAI_STORE_REPORTS` | `true` | Keep reports and AI readings for 7 days (`/#r=<id>`). `false` writes neither to disk. |
| `SCAMURAI_LLM_DAILY_LIMIT` | `48` | AI readings a day for the whole server (`0` = no limit). Raise it on a paid plan. |
| `SCAMURAI_LLM_PRIVATE` | `false` | Only use AI providers that keep nothing and don't train on requests (needs paid models) |
| `SCAMURAI_LLM_REASONING` | `off` | Model "thinking" for claim extraction (`off`, `low`, `medium`, `high`). Off is about 8× faster with the same extraction in our comparison. |
| `SCAMURAI_SERPAPI_NO_CACHE` | `false` | Ask SerpApi for fresh results instead of its one-hour cache. Each search then costs a credit; useful for demos and latency benchmarks. |
| `SCAMURAI_ALLOWED_HOSTS` | — | Extra host names to serve besides 127.0.0.1/localhost (when deployed) |
| `SCAMURAI_TRUSTED_PROXIES` | `127.0.0.1,::1` | Your reverse proxy's address or network, so each visitor gets their own rate limit |
| `SCAMURAI_CHECKS_PER_USER_PER_DAY` | `30` | For signed-in people without a limit of their own |
| `SCAMURAI_MAX_QUEUED_INVESTIGATIONS` | `20` | Checks that may wait for a slot before new ones are refused |
| `SCAMURAI_OPERATOR`, `SCAMURAI_OPERATOR_CONTACT` | — | Who runs this server, shown on the privacy page |
| `SCAMURAI_LOG_LEVEL` | `INFO` | Server logs (JSON, no message content) |
| `SCAMURAI_ACCESS_TOKEN` | — | One token shared by everyone, 16 characters or more. Prefer `scamurai token create`. |

</details>

---

## Architecture

```mermaid
flowchart TD
  UI[Browser UI · vanilla JS] -->|multipart POST · NDJSON progress stream| API[FastAPI]
  API --> IN[Validate · sniff image · re-encode · redact OTP/card/Aadhaar/PAN]
  IN --> LLM[LLM extraction · free OpenRouter vision models]
  IN --> RX[Deterministic extractors · phones · links · emails · UPI · ₹]
  LLM --> CG[Grounded claim graph]
  RX --> CG
  CG --> PL[Rule-based planner · ≤8 searches · ≤2 rounds]
  PL --> SC[SerpApi client · cache · budget · retries · replay]
  SC --> G[google] & N[google_news] & L[google_lens + Image API] & S[google_shopping] & J[google_jobs] & M[google_maps]
  G & N & L & S & J & M --> EV[Evidence engine · normalize · classify · dedupe · rank]
  EV --> CK[Checks → cited signals]
  CG --> CK
  CK --> RE[Risk engine · noisy-OR · gates · confidence]
  RE --> RP[Report · en/hi/hinglish text, all three for the language switch · recommendations]
  RP --> API
```

Everything runs in one process with one SQLite file and no build step. The LLM sees only the user's message, never web content, and its output is closed-vocabulary JSON that is checked against the input.

```
src/scamurai/
  cli.py                  serve · demo · check · record · cache · doctor · token · backup · feedback
  config.py  store.py  logs.py  errors.py  models.py  i18n.py
  ingest/                 validation, image safety, redaction, regex extractors
  llm/                    OpenRouter client (cache, fallback models), grounded extraction
  knowledge/              official domains (94 organisations), source classes, scam lexicon (EN/HI), scheme patterns
  serp/                   SerpApi client + per-engine normalizers
  investigate/            planner, evidence engine, checks, orchestrator
  risk/                   signal registry, engine, report builder
  web/                    FastAPI app + static UI (plain JS and WebGL, self-hosted fonts)
  demo/                   scenarios + recorded real SerpApi responses
asgi.py                   entry point for hosting platforms that import the app
tests/                    unit · integration · e2e (759 tests, run offline)
eval/                     30 development messages, 60 blind messages, results (scripts/evaluate.py)
```

## Security and privacy

- **No SSRF by design.** Scamurai never fetches a link you give it. Links are parsed and searched. The server only talks to `serpapi.com` and `openrouter.ai`.
- **Prompt injection.**
  - Message and screenshot text is passed as delimited, untrusted data.
  - The model returns only closed-vocabulary JSON.
  - Only values that appear in the input can reach a search, and queries come from fixed templates with search operators stripped.
  - The model never sets the score. What it reads the message as asking for ("share the OTP") can raise a flag, but only with a quote that is in the message, and at lower confidence than the rules.
  - Hidden instructions aimed at AI tools are flagged as a warning sign (see the `electricity_injection` scenario), in English, Hindi and Hinglish.
  - Search results never reach the model: web pages can't inject instructions, because the only model call is claim extraction from your own message.
- **Uploads.** Uploads are limited to 5 MB and checked by file signature (PNG/JPEG/WebP only, never SVG). Images over 40 MP are rejected, and every image is re-encoded, which strips EXIF data. The size limit is enforced while reading, so an upload that doesn't declare its size is cut off too.
- **Secrets.** Keys stay on the server (stored as `SecretStr`). Logs redact `api_key=` and key patterns, including from exception messages. A test checks that no key from your `.env` appears in any tracked file.
- **Personal data.** OTPs, PINs, passwords, and card, account, Aadhaar and PAN numbers are removed from text before it reaches the AI, as far as they're recognised. **Nothing is removed from screenshots automatically**: "Hide details" lets you black things out in the browser before the picture is sent. Logs contain no message text or numbers. Reports and AI readings are deleted after 7 days, or at once with "Delete this report"; expired data is purged hourly. The page at `/privacy` explains this to visitors.
- **Access.** On localhost no sign-in is needed. On a public address the server won't start without access tokens. Each person has their own (only a hash is stored), sees only their own reports, has a daily limit and can be revoked.
- **Web hardening.**
  - Strict CSP (no inline scripts, no third-party scripts) and no CORS.
  - All untrusted content is rendered with `textContent`.
  - Suspicious domains are shown defanged and never linked.
  - Binds to `127.0.0.1` by default, with a per-IP rate limit and a cap on concurrent investigations.
  - **DNS rebinding and CSRF:** requests with an unknown `Host` header are refused, and so are cross-site POSTs, so a web page you visit can't start (and spend credits on) investigations on your machine.

## Testing

```bash
uv run pytest -q          # 759 tests, no keys or network needed
```

- **Unit tests:** extraction and grounding, redaction, domain and lookalike analysis, message patterns in English, Hindi and Hinglish, risk-engine gates, and properties (adding risk never lowers the score, adding trust never raises it).
- **SerpApi layer:** cache keys and normalizers, tested on real responses.
- **Image safety.**
- **Failure injection:** timeouts, quota exhaustion, empty results, and the budget cap.
- **API streaming.**
- **Adversarial messages:** scams that quote real helplines, use Google Forms or hide behind "don't tell anyone", next to ordinary messages that must not be flagged.
- **Server:** upload cut-off over a real socket, access and isolation between people, cancellation, shared searches, limits, deletion.
- **End to end:** all 10 demo scenarios replayed from recorded real searches, each with expected verdicts and must/forbid flags.
- **Audit regressions:** trust poisoning, false reassurance, CSRF and DNS rebinding, hostile uploads, prompt-injection phrasings, the bank-alert false alarm and more. Each fix's test reproduced the failure first; the hostile-upload tests pin behaviour that was already correct (see [docs/AUDIT.md](docs/AUDIT.md)).

CI runs on Ubuntu and Windows, with type checks, a scan for known vulnerabilities (also weekly) and a build of the container image.

## Limitations

- **Scamurai can only cite what the web already knows.** A brand-new scam number or domain often has no history, so Scamurai relies on structural signals and may answer *Be careful* or *Couldn't verify*. That's deliberate.
- **The weights are set by hand** and tuned on a small scenario suite and evaluation set, not learned from labelled data.
- **Screenshot text comes from the AI's transcription.** Grounding checks values against it, so a digit the model misreads in a screenshot can still be searched.
- **Live checks depend on free models.** Before model "thinking" was switched off for extraction, checks took a median of 23 s (90th percentile 65 s), mostly the AI reader. In single before/after comparisons, reasoning off cut a text read from 22 s to 3 s and a screenshot read from 68 s to about 13 s. Google Lens on a screenshot adds 15–45 s. Cached checks take milliseconds.
- **Free AI models are slow and rate-limited** (often 15–45 s, 50 requests a day for the whole server). Without the AI, Scamurai falls back to rules-only extraction, which can't read screenshots. On 23 December 2026 the free models refused every test screenshot ("service unavailable"), while text worked.
- **Some details are Indian-specific:** the official-domain seed list covers 94 frequently impersonated organisations, mostly Indian, and other organisations are looked up live.
- **It is not legal advice.** Scamurai reports evidence, not certainties.

## AI usage disclosure

- **Built with AI:** Scamurai was designed and built with **Claude Code (Anthropic Claude Opus 5.5)**, covering architecture, code, tests and documentation. Hardik Gautam reviewed and directed the work.
- **AI at runtime:** free models on OpenRouter (NVIDIA Nemotron and Google Gemma 4, with fallback) read messages and screenshots and extract claims. All risk scoring is deterministic code.
- **Demo content:** the demo messages, phone numbers and links are invented. Real organisations appear only as impersonation targets.

## Roadmap

- Forward suspicious messages to a WhatsApp or Telegram bot
- Loan-app checks with SerpApi's Google Play engine
- Expand short links with a sandboxed resolver
- Learned weights from labelled reports, and support for more Indian languages

## License

[MIT](LICENSE) © 2026 Hardik Gautam
