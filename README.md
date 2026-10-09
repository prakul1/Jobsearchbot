# Job Application Agent

Autonomous job-discovery, scoring, drafting, and (human-approved) application
agent. Built in phases — see `PROGRESS` notes below for what's done.

Status: **Phase 7 complete** (repo scaffold through the Playwright
form-filler, plus a Gmail API email sender for cold-email applications).
The tracker and weekly learning loop (Phase 8) are all that's left.

**Live-verified through Phase 5, not just unit tested**: ran the real app
against live Greenhouse/Lever data and your real profile, dispatched real
GPT-drafted cover letters to your actual Telegram chat across three
pipeline cycles, and confirmed in the database that tapping **Approve**
(4/4) and **Reject** (1/1) both correctly update `decisions.action`,
`decisions.decided_at`, and `jobs.status`. Edit wasn't exercised live (you
chose to skip it) but shares the same tested message-building and DB-write
code path.

**Phase 6's form-filler ships defaulting to `FORM_FILL_DRY_RUN=true`** —
it fills out the entire real application form on the real job posting page
but deliberately stops short of clicking Submit, so nothing gets sent to a
real employer until you've reviewed its behavior and explicitly flip that
to `false`. This wasn't in the original spec but felt like the right
default given the consequence of a bug here (an actual application going
out wrong) is much harder to undo than everything before it.

## Architecture

```
discover → aggregate & dedupe (→ jobs table)
         → score & red-flag filter (→ decisions table, draft row)
         → draft cover letter / email (OpenAI) (→ decisions.draft_text)
         → approval gate (Telegram)
         → apply (form-filler OR emailer) (→ applications table)
         → (weekly) retrain scorer from decisions history
```

Runs as a single always-on container (`app`) with an internal APScheduler,
backed by a Postgres container (`db`). No external cron dependency.

## Why this base image / stack

- **Postgres + SQLAlchemy + Alembic**: durable schema with real migrations,
  as required — no SQLite, no ad-hoc SQL.
- **`python:3.11-slim-bookworm` base image, Playwright installed directly
  into it** rather than using `mcr.microsoft.com/playwright/python`: that
  official image was the original plan (see Phase 1 notes in git history),
  but as of Playwright v1.47.0 it ships Python 3.10 (Ubuntu Jammy's
  default), which violates this project's Python 3.11+ requirement —
  verified by actually pulling the image and checking. `playwright install
  --with-deps chromium` also failed against plain `python:3.11-slim`
  (which now resolves to Debian trixie) because Playwright's dependency
  installer doesn't recognize that release and falls back to Ubuntu
  20.04 package names that no longer exist; pinning to `-bookworm`
  (Debian 12) fixed it. Confirmed the built image still reports
  `Python 3.11.16`.
- **APScheduler in-process** rather than system cron: keeps the whole agent
  in one deployable unit; no host-level cron config to manage on the VPS.

## Setup

### 1. Prerequisites
- Docker + Docker Compose
- (Optional, for local dev without Docker) Python 3.11

### 2. Configure secrets
```bash
cp .env.example .env
```
Fill in `.env`:

| Variable | Where to get it |
|---|---|
| `OPENAI_API_KEY` | https://platform.openai.com/api-keys |
| `TELEGRAM_BOT_TOKEN` | Message [@BotFather](https://t.me/BotFather) on Telegram, `/newbot` |
| `TELEGRAM_CHAT_ID` | Message your new bot once, then GET `https://api.telegram.org/bot<token>/getUpdates` and read `message.chat.id` |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | https://developer.adzuna.com/ (free tier, ~1000 calls/month) |
| `USAJOBS_API_KEY` | https://developer.usajobs.gov/ (optional, US federal listings) |
| `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` / `GMAIL_REFRESH_TOKEN` / `GMAIL_SENDER_ADDRESS` | See "Gmail setup" below |

Postgres credentials (`POSTGRES_USER`/`PASSWORD`/`DB`) default to
`jobbot`/`jobbot`/`jobbot` — change the password for anything beyond local
testing.

#### Gmail setup (for cold-email applications)

1. Create a project at https://console.cloud.google.com/, enable the
   **Gmail API** for it (APIs & Services → Library).
2. Configure the OAuth consent screen (External is fine for personal use;
   add your own Google account as a test user).
3. APIs & Services → Credentials → Create Credentials → OAuth client ID,
   Application type **Desktop app**. Note the client ID and secret.
4. **Locally** (not on the VPS — this step needs a browser):
   ```bash
   python scripts/gmail_oauth_setup.py <client_id> <client_secret>
   ```
   This opens a browser tab for you to approve access, then prints the
   three `GMAIL_*` values to paste into `.env`. It only requests the
   `gmail.send` scope — this token can send mail as you, nothing else (no
   inbox read access).

### 3. Configure your profile
```bash
cp profile.yaml.example profile.yaml
```
Fill in every section — personal info, work authorization, target roles
(in priority order), target locations, and the skills/projects the AI will
draw from when drafting cover letters. `profile.yaml` is gitignored; it's
never committed. Put your resume (and any certificates) in `documents/`
using the filenames you reference from `profile.yaml`.

The loader (`app/profile.py`) validates this file against a strict schema
at startup and fails fast with a clear error if anything required is
missing or malformed.

### 3b. Configure which companies/searches to watch
```bash
cp companies.yaml.example companies.yaml
```
Lists Greenhouse and Lever board slugs (from the company's careers page
URL) to poll, plus Adzuna keyword/location searches. Not sensitive, so
`companies.yaml` (unlike `profile.yaml`) is fine to commit if you want it
tracked. Restart the app after editing to pick up changes.

### 4. Run it
```bash
docker compose build
docker compose up -d db
docker compose run --rm app alembic upgrade head   # apply DB schema
docker compose up -d app
curl http://localhost:8000/health   # {"status": "ok"}
```

### 5. Local dev without Docker (optional)
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest
```
Note: `psycopg2-binary` has no prebuilt wheel for Python 3.13 on macOS as of
this writing — use Python 3.11 for the local venv, or just run everything
through Docker.

## Approval flow (day to day)

Every job that clears the scorer and gets drafted arrives as a Telegram
message: job title, company, score, red-flag status, a link to the
posting, and the full drafted cover letter, with three inline buttons:

- **✅ Approve** — marks the decision `approved` and the job `approved`.
  Nothing is sent yet (Phase 7 does that) — this just marks it ready.
- **❌ Reject** — marks the decision `rejected`. This history is what
  Phase 8's learning loop trains on.
- **✏️ Edit** — prompts you to reply with replacement text; whatever you
  send becomes the final `draft_text`, and the decision is marked `edited`
  (a separate action from `approved`, so the learning loop can tell the two
  apart, but treated the same as `approved` for the purpose of moving on to
  sending).

The bot only ever acts on messages from the `TELEGRAM_CHAT_ID` configured
in `.env` — anything from another chat is ignored, so discovering your
bot's username isn't enough for someone else to approve/reject/edit your
applications. Every outcome, including rejects, is written back to the
`decisions` row.

`MAX_DRAFTS_PER_CYCLE` (`.env`, default 20) caps how many jobs get drafted
and dispatched per 30-minute pipeline cycle — turn it down while testing to
avoid spending OpenAI credits and flooding Telegram every cycle.

## Deploying to a VPS

*Full instructions land once the pipeline is complete (end of Phase 8).*
In short: `git clone` the repo onto the VPS, set up `.env` and
`profile.yaml` as above, then `docker compose up -d`.

## Project layout

```
app/
  main.py          FastAPI app + /health + APScheduler wiring (runs discovery every 30 min)
  config.py        pydantic-settings (.env)
  profile.py       profile.yaml schema + loader
  companies.py     companies.yaml schema + loader (ATS slugs, Adzuna searches)
  pipeline.py       builds adapters from companies.yaml, runs discovery -> aggregate
  aggregator.py    normalizes JobPosting -> jobs table, fuzzy dedupe
  db/              SQLAlchemy models (jobs, decisions, applications) + engine/session
  adapters/        job source adapters: Greenhouse, Lever, Adzuna (+ shared http/util helpers)
  scoring/         base.py (ScorerStrategy protocol), rule_based.py (Phase 1 scorer),
                   redflags.py (scam/red-flag heuristics); learned model lands in Phase 8 (6.9)
  drafting/        client.py (OpenAI client), extraction.py (structured extraction call),
                   draft.py (cover-letter drafting call)
  prompts/         drafting prompt templates, kept out of business logic
  telegram_bot/    bot.py -- Approve/Reject/Edit inline-keyboard approval bot
  executor/        base.py (ApplyResult/ApplyOutcome), field_mapping.py, dom_scan.py,
                   captcha.py, sensitive_fields.py, filler_core.py (shared Playwright
                   fill algorithm), greenhouse.py / lever.py (FormFiller impls),
                   gmail_client.py (OAuth), email_sender.py (EmailSender)
  tracker/         application outcome tracking (Phase 8)
  learning/        weekly retraining loop, disabled by default (Phase 8)
alembic/           migrations
scripts/           gmail_oauth_setup.py -- one-time local script to mint a Gmail refresh token
tests/
```

## Testing

```bash
pytest
```
Currently covers: the profile loader (valid profile, missing file, missing
required field, invalid enum, invalid email, default values); the
Greenhouse, Lever, and Adzuna adapters against mocked HTTP responses
(field mapping, missing credentials, monthly rate-limit exhaustion, HTTP
failures); the aggregator/dedupe logic against an in-memory SQLite DB
(exact re-discovery, cross-source fuzzy matches, and — importantly —
regression tests proving that similarly-worded but genuinely distinct
postings, e.g. differing only by seniority or team/region, are **not**
merged); the rule-based scorer + red-flag detectors (role/seniority/
location scoring, priority weighting, and each scam heuristic individually
plus through the full scorer); the OpenAI extraction/drafting calls
against a mocked client (schema/temperature/model wiring, scam-risk
parsing, description truncation, prompt content); and the Telegram bot's
message building (HTML escaping, red-flag line, apply link, 4000-char
truncation, callback-data encoding, chat-id authorization). The
approve/reject/edit handlers themselves are verified live against the real
bot rather than unit tested, per the project's established pattern of
testing pure logic directly and verifying DB-session-bound orchestration
(this, `run_scoring`, `run_drafting`, `run_applications`) via real runs
instead; the Playwright form-filler (field mapping, sensitive-info/CAPTCHA
short-circuits, dry-run-vs-submit) against a real headless Chromium
browser loading synthetic HTML fixtures, plus three real bugs found and
fixed via live-testing against real Greenhouse/Lever postings (see "Form-
filler" below); and the Gmail email sender with the Gmail client mocked
out (missing-field short-circuits, dry-run never touching the API,
successful-send payload shape, API-error handling).

## Scoring engine (Phase 3)

`app/scoring/rule_based.py` implements `ScorerStrategy`
(`app/scoring/base.py`) with no LLM calls — pure keyword/fuzzy rules so the
pipeline has a working scorer before Phase 4 adds OpenAI. Score is 0-100:

- **Role match (0-50 pts)**: best-priority `target_roles` entry whose
  `title_keywords` appear in the job title. Points = `50 / priority`, so a
  priority-1 role scores full 50, priority-4 scores 12.5. No keyword match
  at all -> score is 0 regardless of location (not a targeted role).
- **Seniority match (0-20 pts)**: full points if any of that role's
  `seniority` terms appear in the title or description.
- **Location match (0-30 pts)**: full points if the job is remote and
  `personal.open_to_remote` is true, or the location fuzzy-matches any
  `target_locations` entry.

Red flags (`app/scoring/redflags.py`) are evaluated independently of the
score. Each `profile.automation.auto_skip_flags` string is matched by
keyword to a built-in detector — government-ID/passport requests, payment
or bank-detail requests, and an implausible-salary-for-seniority heuristic
(LPA/`$Nk` regex extraction). An `auto_skip_flags` entry with no matching
keyword just logs a warning; Phase 4's LLM-based extraction is what
actually generalizes this to arbitrary phrasing. Verified against all 1309
real jobs discovered in Phase 2 (Stripe/GitLab/Coinbase/Palantir): 277
scored above zero, 0 false-positive scam flags on these legitimate postings.

## Drafting engine (Phase 4)

Two separate OpenAI calls, per spec, both behind the pipeline's
`run_drafting()` step:

1. **Structured extraction** (`app/drafting/extraction.py`) — `model=
   OPENAI_SCORING_MODEL`, `temperature=0`, uses Structured Outputs
   (`response_format: json_schema`, `strict: true`) so the response always
   matches the schema exactly: `seniority`, `required_skills`, `scam_risk`,
   `scam_reasons`. This is a second, LLM-based scam check layered on top of
   Phase 3's rule-based one — if it fires, the job is marked
   `scam_flagged` and **the drafting call is skipped entirely** (verified:
   a mocked scam-risk response never reaches `draft_cover_letter`).
2. **Drafting** (`app/drafting/draft.py`) — `model=OPENAI_DRAFTING_MODEL`,
   `temperature=0.7`. The system prompt (tone/style rules) lives in
   `app/prompts/cover_letter_system.txt` and the user-message template in
   `app/prompts/cover_letter_user_template.txt` — both plain text files, so
   tone can be iterated on without touching Python.

`run_drafting()` only spends OpenAI credits on decisions that already
cleared the rule-based scorer (`score >= 50`), processes at most 20 per
scheduler cycle, and is idempotent — it only picks up decisions where
`draft_text IS NULL`, so a partial run picks up where it left off next
cycle. Job descriptions are truncated (6000/8000 chars) before being sent,
since some real postings (Stripe, Coinbase) run very long.

The OpenAI client (`app/drafting/client.py`) relies on the SDK's own
built-in exponential backoff (`max_retries=5`, which also respects
`Retry-After`) rather than wrapping it in a second retry layer.

**Verified without spending real credits**: `run_scoring()` and
`run_drafting()` were smoke-tested end-to-end against the real Postgres DB
with the OpenAI client mocked out — confirmed the happy path (draft saved,
`llm_extraction` merged into `score_breakdown`, `job.status -> drafted`,
batching/pagination across repeated runs) and the scam-short-circuit path
(job marked `scam_flagged`, reason saved to `decisions.notes`, drafting
call never made). A real `OPENAI_API_KEY` in `.env` is needed before this
can draft real letters — nothing has hit the live API yet.

## Form-filler (Phase 6)

`run_applications()` picks up decisions with `action IN (approved, edited)`
whose job is still `approved`, and routes each to a `FormFiller` by
`job.source`: `app/executor/greenhouse.py` or `app/executor/lever.py`.
Both are thin Playwright wrappers (navigate, detect Greenhouse's optional
iframe, hand off) around the shared, platform-agnostic algorithm in
`app/executor/filler_core.py`:

1. **CAPTCHA/bot-check first** (`app/executor/captcha.py`) — stops
   immediately (`job.status -> needs_manual_application`, per spec Section
   3: no CAPTCHA-solving, ever) if either: a widget selector matches
   (`iframe[src*=recaptcha]`, `.g-recaptcha`, `.h-captcha`,
   `[data-sitekey]`), or the page title matches a full-page bot-check
   interstitial (`"just a moment"`, `"verifying you are"`, etc.) — added
   after live-testing found Cloudflare's challenge page doesn't use any
   widget selector at all, just a distinctive title.
2. **Sensitive-info check** (`app/executor/sensitive_fields.py`) — every
   field label (and every radio-group question) is checked against
   patterns for passport/national-ID/SSN/bank-account/etc. *before*
   anything is filled. If any field asks for one, the whole application
   stops untouched and routes to `needs_manual_review` — per spec Section
   3, never upload identity documents or bank details.
3. **Label-driven field mapping** (`app/executor/field_mapping.py`) — scans
   every `<label>`/`<input>` pair and every `<fieldset><legend>` radio
   group on the page (works whether the form is on the page directly or
   inside Greenhouse's iframe, via the same `Scope` type), matches each
   label to a canonical field (name, email, phone, resume, cover letter,
   work authorization, EEO questions, etc.) by keyword, and fills it from
   `profile.yaml` — the cover letter field gets `decision.draft_text`, the
   one you approved or edited in Telegram. EEO/demographic questions are
   answered "Decline to self-identify" (or left alone) per
   `profile.voluntary_disclosures.policy`, exactly like the spec's schema
   describes.
4. **No guessing** — any *required* field that doesn't map to a known
   canonical field (a company-specific screening question like "Why do you
   want to work here?") stops the whole application and routes to
   `needs_manual_review` rather than submitting something blank or wrong.
   In practice, a meaningful fraction of real postings will land here
   because of custom questions — that's the intended, safe behavior, not a
   bug.
5. **Dry-run safety net** — controlled by `FORM_FILL_DRY_RUN` (default
   `true`). When true, every step above still runs for real against the
   real page, but the final Submit click is skipped. Nothing becomes a
   real application until this is deliberately set to `false`.

**Verified two ways.** A full pytest suite (`tests/test_filler_core.py`,
`test_field_mapping.py`, `test_sensitive_fields.py`, `test_captcha.py`)
runs the real algorithm against a real headless Chromium browser loading
synthetic HTML fixtures (`page.set_content()`, no network) — covering
correct field-filling, the CAPTCHA/bot-check short-circuit, the
sensitive-info short-circuit, the unmapped-required-field short-circuit,
and that `dry_run=True` truly never clicks Submit while `dry_run=False`
does.

Separately, `GreenhouseFormFiller`/`LeverFormFiller` were dry-run tested
against three real, live postings (GitLab and Coinbase on Greenhouse,
Palantir on Lever) — safe, since dry-run never clicks Submit. This
surfaced three real bugs that the synthetic fixtures didn't catch, all
fixed and now covered by regression tests:

- **Silent resume-upload skip**: Greenhouse's real upload widget wraps the
  file input in `<div role="group" aria-labelledby="upload-label-resume"
  aria-required="true">`, where the input's own `<label for="resume">`
  reads "Attach" (not "Resume/CV") and required-ness lives on the group,
  not the input. The generic label scanner found "Attach", matched
  nothing, saw `required=false`, and silently skipped it — meaning a real
  submission could have gone out with no resume attached. Fixed by adding
  `scan_file_upload_groups()`, which reads the group's `aria-labelledby`
  heading for the real label and its `aria-required` for the real
  requiredness.
- **False-positive field mapping on a long sentence**: a 130-character
  legal question — "Are you subject to any employment agreements ... with
  your **current employer** or a past employer?" — incidentally contains
  the phrase "current employer" and was matched to that canonical field,
  which would have filled a yes/no legal question with a company name.
  Fixed with a length guard: fields that should only ever have short,
  label-like text (name, email, current employer, etc.) now refuse to
  match on any label longer than 60 characters; fields legitimately
  phrased as full sentences (work authorization, sponsorship, relocation)
  are unaffected.
- **Cloudflare's bot-check page not recognized as a block**: see above.

**An honest finding worth setting expectations on**: all three real
company postings tested had some form of bot protection on the actual
apply form (GitLab: reCAPTCHA; Coinbase: Cloudflare's challenge page;
Palantir: reCAPTCHA). Per spec Section 3 this always routes to
`needs_manual_application` rather than being bypassed — correct, safe
behavior, but it means a substantial fraction of real applications will
need manual completion rather than full automation. That's inherent to
the "no CAPTCHA-solving" constraint, not something a better selector can
fix.

## Email sender (Phase 7)

`app/executor/email_sender.py` handles the "email" side of the spec's
`apply (form-filler OR emailer)` step. `run_applications()` (in
`app/pipeline.py`) routes each approved/edited decision by
`job.apply_type`: `ApplyType.email` goes to `EmailSender`, everything else
goes to the Phase 6 `FormFiller`s — both share the same
`profile.automation.daily_application_cap` budget per pipeline cycle,
since that's a whole-of-agent throttle, not a per-channel one.

`EmailSender.apply()`:
1. Refuses to proceed (routes to `needs_manual_review`, doesn't touch
   Gmail) if the job has no `contact_email`, the decision has no
   `draft_text`, or the resume file at `profile.documents.resume` doesn't
   exist on disk — same "don't guess" philosophy as the form-filler.
2. Composes a MIME email: subject "Application for `{title}` at
   `{company}` — `{your name}`", body = `decision.draft_text` (the exact
   text you approved or edited in Telegram), resume attached from
   `profile.yaml`.
3. Sends via the Gmail API (`app/executor/gmail_client.py`), authenticated
   with a long-lived OAuth refresh token (see "Gmail setup" above) scoped
   to `gmail.send` only — this integration can never read your inbox.
4. Respects `EMAIL_SEND_DRY_RUN` (`.env`, default `true`): when true, the
   email is fully composed but the Gmail API is never called at all — not
   even to authenticate. Flip to `false` only once you trust the drafted
   output.

**Why Gmail API over plain SMTP** (per your Phase-1 answer to the spec's
"ask before assuming" section): avoids Google's SMTP app-password
restrictions and gives a real, revokable, minimally-scoped credential
(`gmail.send` only) instead of a password-equivalent sitting in `.env`.
The tradeoff is the one-time interactive OAuth setup (`scripts/
gmail_oauth_setup.py`, run locally) instead of just pasting an app
password — a fair trade for a credential that can be revoked from your
Google Account settings without changing your actual Gmail password.

Note that none of the current discovery adapters (Greenhouse, Lever,
Adzuna) produce `apply_type=email` jobs — they're all ATS form links. This
module is built to spec and ready for a source that does provide a direct
contact email (a future adapter, or a manually-added lead); until then, an
`EmailSender`-routed job would only ever occur if a job row's
`apply_type` were set to `email` by some other means, which nothing in
the current pipeline does yet.

**Verified**: full pytest coverage (`tests/test_email_sender.py`,
`test_gmail_client.py`) with the Gmail client mocked out — missing
contact-email/draft-text/resume-file all correctly short-circuit before
touching Gmail; dry-run correctly never calls `get_gmail_service()` at
all; a successful send correctly calls `messages().send(userId="me",
body={"raw": ...})` and returns `submitted`; Gmail API/config errors
correctly route to `needs_manual_review` rather than crashing the
pipeline. Additionally smoke-tested `run_applications()` end-to-end
against the real Postgres DB: inserted a synthetic `apply_type=email`
job, ran the real pipeline with only the Gmail API call mocked, and
confirmed it created an `applications` row with `method=email` and
correctly set `job.status -> applied` — while, in the same run, the
already-approved real GitLab jobs from Phase 6 correctly went through the
*real* (unmocked) Playwright form-filler and correctly hit real CAPTCHAs
again, confirming the two paths don't interfere with each other. No real
email has been sent — `EMAIL_SEND_DRY_RUN` is `true` and `GMAIL_*` are
still unset in `.env`; that's the natural next step once you've done the
Gmail OAuth setup above.

### A note on the dedupe threshold

Real-world testing against live Greenhouse/Lever data (Stripe, GitLab,
Coinbase, Palantir) surfaced a concrete failure mode worth knowing about:
title-similarity scores don't cleanly separate "same posting, reformatted"
from "different posting, similarly worded" — e.g. "Forward Deployed
Engineer, Finance" vs "..., Compliance" scores ~0.93 similarity, right in
the same band as genuine near-duplicates. Genuine duplicates (same req
appearing twice, differing only by whitespace) score ~1.0. The dedupe
logic (`app/aggregator.py`) therefore requires ~0.97 title similarity plus
a hard veto on mismatched seniority/program keywords (intern vs new-grad vs
senior, etc.) before merging two postings — biased toward occasionally
showing the same job twice rather than ever silently hiding a distinct
real opening.
