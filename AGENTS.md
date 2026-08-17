
# AGENTS.md

Operating guide for AI coding agents working in this repository. Read this before making changes.

## Project

MeetScribe is an AI-powered meeting transcription service for Indian languages, built on Sarvam AI.
Users upload meeting audio, the backend transcribes it asynchronously with speaker diarization, then
generates a summary and action items with an LLM. Access is gated by a subscription plan.

Target launch scope and day-by-day schedule live in `TIMELINE.md` (untracked, local only).

## Stack

- Python 3.11+ intended. The local interpreter (`python3`) is currently 3.9.6, so use the virtualenv.
- Django 4.2.17 + Django REST Framework 3.15.1 (the README says Django 5.0; `requirements.txt` is correct).
- PostgreSQL in production via `DATABASE_URL`; falls back to local `db.sqlite3` when unset.
- Celery 5.4 + Redis for async jobs, `django-celery-beat` and `django-celery-results` installed.
- Sarvam AI for speech-to-text and LLM summarization.
- Razorpay for subscriptions, `django-allauth` (email + Google) for auth.
- `django-storages` + `boto3` for S3 / Cloudflare R2 audio storage.
- Frontend is server-rendered Django templates with HTMX and Tailwind CSS.
- WhiteNoise + Gunicorn for serving in production.

## Current state — read this before planning work

The project is early. Most of the structure exists but the business logic does not. Do not trust
`README.md` or `example.md` as descriptions of working code; they describe the intended end state.

What exists:
- `config/` is wired: `settings.py`, `urls.py`, `celery.py`, and `config/__init__.py` exports `celery_app`.
- `transcripts/models.py` has a single `Meeting` model (UUID primary key, status and language choices,
  Sarvam job id, retry/error fields, indexes).
- `poc_test.py` is a working standalone script that proves the Sarvam API integration.
- `docs/concepts/` holds six learning notes mapping concepts to this codebase.

What does not exist yet:
- No migrations have been generated. All `*/migrations/` directories contain only `__init__.py`.
- `accounts/` and `payments/` are empty scaffolds. `accounts/models.py` has no models.
- No `tasks.py`, `serializers.py`, or per-app `urls.py` anywhere. `config/urls.py` routes only `/admin/`.
- No admin registrations. All three `admin.py` files are untouched stubs.
- No views. All `views.py` files are untouched stubs.
- No `templates/`, `static/`, `media/`, or `staticfiles/` directories, although `settings.py` references them.
- No test configuration. `pytest` and `pytest-django` are in `requirements.txt`, but there is no
  `pytest.ini`, `setup.cfg`, `pyproject.toml`, or `conftest.py`, so `pytest` will not find Django settings.
- No `.env.example`, despite both README files telling you to copy it.

## Known defects to fix, not replicate

- `payments/models.py` references `User` without importing it. This is an `ImportError` and will break
  `makemigrations` for the whole project. Fix before running any migration command.
- `transcripts/models.py` has three junk imports left by an editor autocomplete: `dataclasses.field`,
  `email.policy.default`, and `tokenize.blank_re`. Remove them.
- `Meeting.audio_file` uses `upload_to='/audios/'`. The leading slash makes Django treat it as an
  absolute path. Use `'audios/%Y/%m/'` or similar.
- `Meeting.__str__` calls `self.user.email`, which is blank by default on Django's built-in `User`.
- `poc_test.py` has unreachable code: it returns the upload response before the polling loop, and the
  loop references an undefined `job_id`. Treat the polling block as a sketch, not working code.
- The two Sarvam calls in `poc_test.py` use different auth headers (`Authorization: Bearer <key>` for
  STT, bare `Authorization: <key>` for chat). Verify against current Sarvam docs before copying either.

## Layout

```
meetscribe/
├── accounts/          # auth and user profiles (empty scaffold)
├── transcripts/       # core transcription domain; only Meeting model so far
├── payments/          # subscriptions and billing (broken scaffold)
├── config/            # settings, urls, celery, wsgi, asgi
├── docs/concepts/     # project-specific learning notes (gitignored)
├── audios/            # local sample audio (gitignored)
├── myenv/             # local virtualenv (gitignored)
├── poc_test.py        # working Sarvam AI proof of concept
├── db.sqlite3         # local dev database (gitignored)
└── manage.py
```

Note that `.gitignore` excludes `docs/`, `audios/`, `example.md`, `TIMELINE.md`, `.env`, and `db.sqlite3`.
Do not add those to commits.

## Commands

The virtualenv in this repo is `myenv`, not `venv`.

```bash
source myenv/bin/activate
pip install -r requirements.txt

python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver

celery -A config worker -l info      # separate terminal
celery -A config beat -l info        # separate terminal, only for scheduled tasks
redis-server                         # separate terminal
```

Testing is intended to run through pytest, but the configuration is missing. Until it is added, use
`python manage.py test`. If you set pytest up, add a `pytest.ini` with
`DJANGO_SETTINGS_MODULE = config.settings`.

Sarvam smoke test: `python poc_test.py <path-to-audio-file>`.

## Sarvam AI integration

Reference implementation is `poc_test.py`. Base URL is `https://api.sarvam.ai`.

- Speech to text: `POST /speech-to-text`, multipart upload, model `saaras:v3`, `mode=transcribe`.
  Diarization and timestamp parameters are present but commented out; enable and verify them before
  relying on speaker labels.
- Summarization: `POST /v1/chat/completions`, model `sarvam-m`, low temperature, JSON-shaped response
  requested with keys `summary`, `decisions`, `action_items`, `follow_ups`. The model returns text, so
  parse defensively and never assume valid JSON.
- Language codes follow the `xx-IN` form and are enumerated in `Meeting.LANGUAGE_CHOICES`.
  `unknown` means auto-detect.
- `Meeting.sarvam_job_id`, `error_message`, and `retry_count` exist for the async batch flow. Long audio
  should go through a Celery task and a webhook or polling loop, not a request-response cycle.

## Conventions

- Business logic belongs in the app that owns the domain: transcription in `transcripts`, billing in
  `payments`, identity in `accounts`. Keep `config/` limited to project wiring.
- Keep views thin. Put Sarvam calls, quota checks, and orchestration in service modules or Celery tasks
  so they stay testable without HTTP.
- Never call an external API synchronously inside a request handler. Enqueue a Celery task.
- All secrets come from environment variables through `django-environ`. Never hardcode a key, never
  print a key, and never commit `.env`.
- Webhook endpoints must be CSRF-exempt, signature-verified, and idempotent. Razorpay signature
  verification uses `RAZORPAY_WEBHOOK_SECRET`.
- Use UUID primary keys for user-facing resources, as `Meeting` already does, so ids are not guessable.
- Query with `select_related` / `prefetch_related` on any list endpoint that touches related models.
  N+1 queries in the meetings list are the most likely performance regression here.
- Always scope querysets to `request.user`. Multi-tenant leakage is the highest-severity bug class in
  this codebase.
- Validate uploads on size, extension, and content type before storing. Planned cap is 100 MB.
- Frontend work uses Django templates with HTMX for partial updates and status polling. Prefer returning
  template partials over JSON for HTMX targets, and keep the DRF JSON API separate.

## Environment variables

Defined in `.env` (untracked). Names only:

`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`,
`CELERY_RESULT_BACKEND`, `CORS_ALLOWED_ORIGINS`, `FRONTEND_URL`, `WEBHOOK_BASE_URL`,
`SARVAM_API_KEY`, `SARVAM_API_URL`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`,
`RAZORPAY_WEBHOOK_SECRET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`,
`AWS_S3_*`, `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`.

Note that `SARVAM_API_URL`, `REDIS_URL`, `FRONTEND_URL`, `WEBHOOK_BASE_URL`, and the `AWS_*` and
`EMAIL_*` values are present in `.env` but not all are read by `config/settings.py` yet. Wire them
when you implement the feature that needs them rather than adding unused settings.

## Skills

Project-level skills are installed under `.agents/skills/` and symlinked into per-agent directories.
Consult them instead of guessing at framework conventions.

Backend: `django-expert`, `django-patterns`, `django-rest-api-development`, `django-celery`,
`django-celery-expert`, `django-security`, `django-access-review`, `django-perf-review`,
`django-tdd`, `pytest-coverage`, `postgresql-optimization`.

Frontend: `htmx`, `django-htmx`, `tailwind-design-system`, `web-design-guidelines`.

Workflow: `caveman` and its companions (`caveman-commit`, `caveman-review`, `caveman-compress`,
`caveman-explore`, `caveman-learn`, and others), plus `investigate-first`, `lean-build`,
`safe-refactor`, `surgical-patch`, `verify-and-stop`, and `migration`.

`caveman` is the default response mode for this project: terse output, full technical accuracy, no
filler. It applies to chat replies only. Everything persisted outside chat — code, comments, commit
messages, documentation, and issue text — stays in normal prose.

Two skills carry elevated third-party risk scores and should be reviewed before use:
`caveman-setup` and `django-tdd`. Skills execute with full agent permissions.

## Working agreements

- Investigate before editing. Read the file you are about to change; much of this repo is stubs, so
  assumptions carried over from the README will be wrong.
- Prefer small, verifiable changes. Run `python manage.py check` after touching settings, models, or URLs.
- Fix the `payments/models.py` import error before generating migrations, otherwise every migration
  command fails.
- Do not commit unless explicitly asked. When you do commit, use conventional commit prefixes and end
  the message with `Co-Authored-By: Oz <oz-agent@warp.dev>`.
- Do not run `migrate` against a production database, and do not delete `db.sqlite3`.
- Update this file when the architecture changes in a way that would mislead the next agent.
