# MeetScribe build plan

## Problem
Ship a paid, single-tenant-safe SaaS where a user uploads meeting audio in an Indian language and gets back a speaker-labelled transcript plus an LLM summary with decisions and action items. Today the repo has a settings skeleton, one model, and a proof of concept that exercises the wrong Sarvam endpoint for the actual product.copy

## Current state
Working: `config/` wiring (settings, celery app, urls), `transcripts.Meeting`, initial migrations for `Meeting` and `Subscription`, and 35 project skills under `.agents/skills/`.
Missing: every service module, task, serializer, view, template, and admin registration. `accounts/` has no models. `payments.Subscription` has only `user` and `plan`. There is no `pytest.ini`, `.env.example`, `static/`, or `templates/`.

## The finding that reshapes the plan
`poc_test.py` calls `POST /speech-to-text`, the synchronous REST endpoint. Per Sarvam's API reference that endpoint rejects audio longer than 30 seconds and does not support diarization. Diarization is Batch-API-only and separately priced. A meeting transcription product therefore cannot be built on the path the POC proved.
The real flow is a five-call job chain: `POST /speech-to-text/job/v1` to init, `POST /speech-to-text/job/v1/upload-files` for presigned upload URLs, `POST /speech-to-text/job/v1/{job_id}/start`, `GET /speech-to-text/job/v1/{job_id}/status` to poll, then `POST /speech-to-text/job/v1/download-files` for presigned links to per-file JSON outputs.
Four more constraints follow from this:
* Auth header is `api-subscription-key`, not `Authorization: Bearer`. The POC's header is wrong even where it appeared to work.
* Batch limits are 2 hours per file, 20 files per job, 20 speakers. Longer recordings must be split, which needs `pydub` plus a system FFmpeg.
* There is no Sarvam webhook. Progress is poll-only, so the `POST /api/webhooks/sarvam/` endpoint promised in `README.md` cannot exist. Polling belongs in a self-rescheduling Celery task.
* Diarized output arrives as `diarized_transcript.entries[]` with `speaker_id`, `transcript`, `start_time_seconds`, `end_time_seconds`.
Separately, `Meeting.LANGUAGE_CHOICES` uses `or-IN` for Odia. Sarvam's enum is `od-IN`. That value will fail at the API boundary.

## Architecture
Keep the three-app split. Add a service layer so no Sarvam call, quota check, or file probe ever sits in a view.
* `transcripts/services/sarvam.py` — thin client over the job chain, one function per API call, no Django imports. Uses the `sarvamai` SDK if the installed 0.1.11 exposes `speech_to_text_job`; otherwise raw `requests`. Never call the SDK's `wait_until_complete()`, which blocks for the length of the meeting.
* `transcripts/services/pipeline.py` — orchestration and state transitions, callable from a task or a test without HTTP.
* `transcripts/tasks.py` — `submit_to_sarvam`, `poll_sarvam_job`, `fetch_transcript`, `generate_summary`. `poll_sarvam_job` re-enqueues itself with a growing countdown and a hard attempt ceiling, writing failures to `Meeting.error_message` and incrementing `retry_count`.
* `payments/services/quota.py` — minutes-based quota, checked before enqueue.
Every task is idempotent and guarded on current status, because polling and Razorpay both deliver duplicates.

## Data model
`Meeting` gains a longer status vocabulary to make the async pipeline observable: `uploaded`, `queued`, `transcribing`, `summarizing`, `completed`, `failed`. Add `sarvam_output_file` for the returned JSON filename, and populate `duration_seconds` at upload time via FFmpeg probe, since quota cannot be enforced without it.
`Transcript` is new, one-to-one with `Meeting`: `raw_response` (JSONField, the untouched Sarvam payload), `segments` (JSONField, normalised speaker entries), `plain_text`, `detected_language`, plus `summary`, `decisions`, `action_items`, `follow_ups`. Keep segments as JSON rather than a row per utterance; nothing in the product queries individual segments.
`Subscription` gains `status`, `minutes_quota`, `minutes_used`, `period_start`, `period_end`, `razorpay_subscription_id`, `razorpay_customer_id`, and timestamps. `plan` becomes a choice field; its current `max_length=225` is a typo for 255.
Add `payments.WebhookEvent` storing Razorpay's event id with a uniqueness constraint. That table, not application logic, is what makes webhook replay safe.
No custom user model. Django's `User` plus a `accounts.Profile` one-to-one is enough, and swapping `AUTH_USER_MODEL` after migrations exist is expensive.

## Phases
Each phase ends at a gate. Do not start the next phase until the gate passes.

### Phase 0 — repair the foundation, half a day
Add `pytest.ini` with `DJANGO_SETTINGS_MODULE = config.settings`. Add `.env.example` with the names already in `.env`. Create `static/` to clear `staticfiles.W004`. Pin `requests` and `python-dotenv` into `requirements.txt`, which currently omits both despite the venv having them and `poc_test.py` importing both. Fix `or-IN` to `od-IN`. Decide the Python version: the venv is 3.9.6, which Django 4.2 supports, but pin the deployment target explicitly rather than discovering the mismatch on Railway.
Gate: `manage.py check` clean and `pytest` collects zero tests without erroring on settings.

### Phase 1 — Sarvam batch spike, one day
This is the highest-risk unknown and the only phase that can invalidate later phases, so it runs before any model work. Write a throwaway `scripts/spike_batch.py` that runs the full five-call chain against a real 15-to-20-minute Hindi or Hinglish recording with `with_diarization=True` and `num_speakers=2`.
Record: which auth header is actually accepted, the exact status values the job progresses through, realistic wall-clock time for a 20-minute file, the output JSON shape, whether `mode="codemix"` renders Hinglish better than `transcribe`, and the per-minute batch price. Then delete `poc_test.py` or move it to `scripts/` clearly labelled as the 30-second REST path.
Gate: a diarized transcript on disk with speaker labels, and a written note of observed timings and cost.

### Phase 2 — models, migrations, admin, two days
Implement the model changes above, generate migrations, register all three apps in admin with `list_display`, `list_filter`, and `raw_id_fields` on `user`. Admin is the only UI until Phase 6, so it needs to be usable.
Gate: create a meeting through admin, and `Meeting.objects.select_related('transcript')` returns without an extra query.

### Phase 3 — the pipeline, three to four days
Build the service layer and the four tasks. Split files over two hours with `pydub`. Parse `diarized_transcript.entries` into `Transcript.segments`. Send the transcript to `POST /v1/chat/completions` with `sarvam-m` at low temperature and parse the reply defensively — the model returns text, so a JSON parse failure must degrade to storing the raw string rather than failing the meeting.
Gate: an uploaded 20-minute recording moves `uploaded` through to `completed` with a summary, with only `runserver`, one worker, and Redis running. Kill the worker mid-job and confirm the meeting resumes or fails cleanly rather than hanging in `transcribing`.

### Phase 4 — REST API, two days
Serializers for `Meeting` and `Transcript`. Upload endpoint validating size (100 MB cap), extension, and content type before storing. List and detail endpoints scoped to `request.user` with `select_related`. Rate limit the upload endpoint with `django-ratelimit`. Drop the fictional Sarvam webhook route from `README.md`.
Gate: a second user's meeting id returns 404, not 403 and not the object. Write that as a test now; multi-tenant leakage is the worst failure mode this product can have.

### Phase 5 — object storage, one to two days
Configure `django-storages` against Cloudflare R2. Bucket stays private; audio playback goes through short-lived presigned URLs. Wire the `AWS_*` values that already sit unread in `.env`.
Gate: upload lands in R2, the direct object URL is forbidden, and the presigned URL plays.

### Phase 6 — UI and auth, three to four days
Django templates with HTMX. Status polling via `hx-trigger="every 5s"` on a status partial that returns HTML, not JSON. Screens: landing, dashboard list, upload, meeting detail with per-speaker colouring and timestamps. Tailwind by CDN in development, compiled for production. Then allauth email signup with mandatory verification; Google OAuth is optional and cuttable.
Gate: full signup-to-transcript journey in a browser with no admin access, and the status partial stops polling on a terminal state instead of hammering the server forever.

### Phase 7 — payments, two to three days
Razorpay subscription creation, a CSRF-exempt webhook verifying signatures with `RAZORPAY_WEBHOOK_SECRET`, and quota enforcement called from the upload service before enqueue. Enforce in the service layer, not middleware; quota depends on probed audio duration, which middleware cannot see.
Gate: test-mode payment upgrades the plan, replaying the same webhook twice changes nothing, and an over-quota upload is rejected with a clear message.

### Phase 8 — notifications, one day
"Transcript ready" email on completion, plus verification and payment-confirmation mails. Console backend in development, SES in production.

### Phase 9 — deploy, two days
Railway with four services: web, Celery worker, Postgres, Redis. Add beat only if a scheduled job actually exists. Set `DEBUG=False`, real `ALLOWED_HOSTS`, and rotate every key that has been in a local `.env`.
Gate: production upload completes end to end on the deployed stack.

### Phase 10 — beta, two days
Ten testers, feedback form, watch logs, fix only what blocks a transcript from appearing.

## Scope cuts to protect the date
Cut before touching the launch date: speaker renaming, WhatsApp share, transcript export beyond copy and `.txt`, Google OAuth, Celery beat, and Sentry. Keep exactly two plans, free and one paid tier.

## Main risks
Batch transcription cost per minute is unknown until Phase 1 and sets the floor for the paid plan's price. Diarization quality on Hinglish cross-talk is the product's core claim and is unverified. Long-poll jobs will occupy worker slots, so the pipeline needs a dedicated queue or a low concurrency limit before real traffic. Storage cost grows with retained audio, so decide a retention window before launch, not after.

## Why this runs sequentially
Phases 2 through 5 all depend on the Phase 1 findings and on the same model layer, so parallel agents would mostly generate merge conflicts against `models.py` and `settings.py`. Parallelism only becomes worthwhile at Phase 6, where the landing page and the test suite are genuinely independent of the pipeline work; revisit then.

## Open decisions
Paid tier price and included minutes, which cannot be fixed until Phase 1 reports batch cost. Cloudflare R2 versus AWS S3. Audio retention window. Whether `mode` defaults to `transcribe` or `codemix` for Hinglish meetings.
