# MeetScribe scope

Last updated: 3 December 2026

## What it is
An open-source web app for India. Upload a recording in an Indian language or Hinglish and get a transcript and an AI summary.

**Users:** sales teams, standup teams, customer support teams, students.

## v1: launch by 10 January 2027
- Email sign-up and login
- Upload an audio file and choose the recording type
- Background transcription with status updates
- AI summary suited to the recording type
- History, copy and `.txt` download
- Consent checkbox, delete button, automatic audio deletion (proposed: 7 days)
- 60 free minutes per user per month and a total monthly spending cap

| Recording type | Speaker labels | Summary contains |
|---|---|---|
| Standup | Yes | Done, planned, blockers |
| Sales call | Yes | Needs, objections, next steps |
| Customer support | Yes | Issue, resolution, follow-ups, mood, ticket note |
| Lecture | Off by default | Key concepts, notes, revision questions |

## Later
- **v1.5:** record in the browser, then process
- **v2 (target around February):** live transcription, with a speaker-labelled version afterwards
- **Unscheduled:** rename speakers, search, sharing, translation, custom words, PDF/Word export, bulk upload, support scorecards and trends, REST API, Google login, paid plans

## Not planned
Meeting bots for Zoom/Meet/Teams, mobile app, team workspaces, CRM integrations, training our own speech model.

## Technical choices
- Django 5.2 LTS, server-rendered templates with HTMX
- Celery and Redis for background jobs
- Sarvam batch speech-to-text (`saaras:v4`) and `sarvam-105b` for summaries
- One user owns each recording

## Paid plans (draft, not for v1)
| Plan | Price per month | Minutes |
|---|---|---|
| Free | ₹0 | 60 |
| Student (idea) | ₹99 | 80 |
| Starter | ₹299 | 250 |
| Pro | ₹899 | 800 |
| Business | ₹2,499 | 2,200 |
| Top-up | ₹1 per minute | any |

Consider switching on when any two are true: 100 monthly users; 20 regularly hitting the free limit; 5 saying they would pay. Recheck costs and competitor prices first.

## Open decisions
- License: MIT (proposed) or AGPL
- Languages: offer all Sarvam supports, list which ones we have tested
- Audio retention period
- Whether Hinglish uses `codemix` or `transcribe` mode (decide after testing)

## Rule for new ideas
Add them under Later. Something enters v1 only if an item of similar size comes out, or users cannot get a transcript without it.
