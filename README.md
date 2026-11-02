# Dreamer AI

<p align="center">
  <strong>Turn Every Word Into Visual Magic.</strong><br>
  An AI-powered video captioning studio for transcription, animated captions, multilingual subtitles, and video export.
</p>

<p align="center">
  <a href="https://github.com/amreshchaurasiyatechedu/Dreamer-AI"><img alt="Repository" src="https://img.shields.io/badge/GitHub-Dreamer--AI-181717?logo=github"></a>
  <img alt="React" src="https://img.shields.io/badge/React-UI-61DAFB?logo=react&logoColor=black">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-Frontend-3178C6?logo=typescript&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="FFmpeg" src="https://img.shields.io/badge/FFmpeg-Media%20processing-007808?logo=ffmpeg&logoColor=white">
</p>

Dreamer AI helps creators turn spoken video into editable, timed captions and export subtitle files or captioned MP4s. It combines a React editor with a FastAPI service, Faster-Whisper transcription, and FFmpeg rendering.

> **Project status:** This repository contains a working application, but it is not presented as a production-ready hosted SaaS. Optional integrations require credentials, and the current export queue is local and single-process.

**Repository:** [amreshchaurasiyatechedu/Dreamer-AI](https://github.com/amreshchaurasiyatechedu/Dreamer-AI) · **API docs (local):** `http://127.0.0.1:8000/docs`

## Table of contents

- [About](#about)
- [Features](#features)
- [Screenshots](#screenshots)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running locally](#running-locally)
- [API documentation](#api-documentation)
- [Export features](#export-features)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)
- [Contact](#contact)

## About

Dreamer AI is a video-captioning and editing application for independent creators, social-media teams, and video editors. It transcribes uploaded media, exposes timed words and caption styling in an editor, and can render subtitles into an MP4 or export an SRT file.

Word-level timestamps are requested from Faster-Whisper. If they are unavailable, the service can estimate word timings from segment boundaries; those timings are marked as estimated. The backend includes script-aware handling for Hindi and Marathi (Devanagari), Gujarati, Tamil, Telugu, Bengali, Punjabi (Gurmukhi), Urdu (Arabic), Kannada, and Malayalam. English and mixed-script text are also supported by the caption pipeline. Transcription quality depends on the selected model, audio, and language.

## Features

Status labels distinguish implementation from optional, credential-dependent integrations.

| Area | Status | What is implemented |
|---|---|---|
| Transcription | **Implemented** | Local Faster-Whisper transcription, word timestamps when available, segment-timing fallback, and language selection/auto detection. |
| Hosted transcription | **Optional** | OpenAI transcription can be selected when configured. Speaker detection is not provided by the local engine; hosted diarization is conditional on provider/model support. |
| Caption editing | **Implemented** | Editable timed words and segments, project caption settings, word-by-word and grouped/phrase presentation options, and four aspect-ratio presets. |
| Caption appearance | **Implemented** | Central font registry with 58 families, script-aware font selection, font weight, outlines, shadows, glow, background boxes, palettes, highlights, and timestamp-driven ASS/libass animations. |
| Color palettes | **Implemented** | Pure White, Simple, Vibrant, Neon, Sunset, Ocean, Pastel, Candy, Midnight, and Forest. Pure White keeps caption word colors white. |
| Preview | **Implemented** | Video preview with caption styling and playback-synchronized caption display. Browser font availability can depend on network access to the configured font source. |
| Video and subtitles | **Implemented** | MP4 rendering through FFmpeg and SRT export, with configurable output aspect ratio and resolution. |
| Export settings | **Implemented** | 9:16, 16:9, 1:1, and 4:5 aspect ratios; 720p, 1080p, 1440p, and 2160p; 24, 25, 30, 50, or 60 FPS; H.264 or H.265 when the local FFmpeg encoder is available. Plan limits are checked by the backend. |
| User accounts | **Implemented** | Registration, password login, Argon2 password hashing, server-side sessions in HttpOnly cookies, CSRF protection, logout, and password-reset endpoints. |
| Projects | **Implemented** | Database-backed project metadata, caption settings, and user-scoped project routes. |
| Cloud media storage | **Optional** | S3-compatible upload and media URL flows when bucket credentials are configured. Local configuration is available for development. |
| Plans and payments | **Conditional** | Backend plan/usage and checkout/webhook routes are present. Payment processing requires valid Razorpay credentials and provider configuration. |
| AI caption suggestions | **Optional** | Local heuristics are available; OpenAI suggestions require a configured API key and explicit use. The original transcript is not silently rewritten. |
| Premiere Pro | **Not integrated** | SRT files can be imported into Premiere Pro manually. This project does not include a native Premiere extension. |

## Screenshots

No product screenshots are currently committed to this repository. Add genuine captures under `docs/screenshots/` (for example, `docs/screenshots/editor.png`) and update this section with their relative paths. Do not use mockups as screenshots of the working application.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, `lucide-react`, CSS |
| Backend/API | Python, FastAPI, Pydantic Settings, Uvicorn |
| Transcription | Faster-Whisper locally; optional OpenAI API integration |
| Video and subtitles | FFmpeg/ffprobe, ASS/libass, SRT |
| Data and migrations | SQLAlchemy, Alembic; SQLite by default, PostgreSQL supported through `DATABASE_URL` |
| Authentication | Argon2 password hashing, database-backed sessions, HttpOnly cookies, CSRF token validation |
| Optional services | S3-compatible object storage (boto3), Razorpay, Google OAuth, SMTP, OpenAI |

There is no deployment manifest or configured hosted environment in this repository. Optional services are not active until their backend credentials and callback settings are supplied.

## Architecture

```mermaid
flowchart LR
    U[Creator] --> FE[React + TypeScript editor]
    FE -->|HTTP, session cookie, CSRF token| API[FastAPI]
    API --> AUTH[Authentication and authorization]
    API --> DB[(SQLite by default / PostgreSQL)]
    API --> UP[Video upload and media handling]
    UP --> AUDIO[FFmpeg audio extraction and processing]
    AUDIO --> LOCAL[Faster-Whisper]
    AUDIO -. when configured .-> HOSTED[OpenAI transcription]
    LOCAL --> WORDS[Timed words and caption segments]
    HOSTED --> WORDS
    WORDS --> EDIT[Caption editor and preview]
    EDIT -->|SRT| SRT[SRT export]
    EDIT -->|ASS subtitles and render options| RENDER[FFmpeg + libass]
    RENDER --> MP4[Captioned MP4]
    UP -. optional .-> S3[S3-compatible object storage]
    API -. optional .-> PAY[Razorpay checkout and webhook]
```

Export jobs use the application's local queue and file storage. The queue is single-process; it is not a distributed worker system. Authentication, project metadata, and application records are handled by the configured database.

## Project structure

```text
Dreamer-AI/
├── .vscode/
│   └── settings.json
├── backend/
│   ├── app/
│   │   ├── routers/          # Auth, projects, media, billing, brand, admin APIs
│   │   ├── services/         # Transcription, subtitles, media, storage, exports
│   │   ├── main.py           # FastAPI app and API endpoints
│   │   ├── models.py         # SQLAlchemy models
│   │   ├── schemas.py        # Caption and export request validation
│   │   ├── schemas_accounts.py
│   │   ├── auth.py           # Session and CSRF helpers
│   │   ├── config.py         # Backend settings
│   │   └── database.py       # Database configuration
│   ├── migrations/           # Alembic migrations
│   ├── tests/                # Backend unittest suites
│   ├── .env.example
│   ├── alembic.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx           # Main React application
│   │   ├── fontRegistry.ts   # Frontend font registry access
│   │   └── style.css
│   ├── .env.example
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── shared/
│   └── font_registry.json    # Shared 58-family font registry
├── docs/
│   ├── ARCHITECTURE.md
│   └── SECURITY.md
└── .gitignore
```

## Installation

### Prerequisites (Windows)

- Git for Windows
- Python 3.11
- Node.js 20 LTS or newer, including npm
- FFmpeg and ffprobe available on `PATH`

Check the tools from PowerShell:

```powershell
git --version
py -3.11 --version
node --version
npm --version
ffmpeg -version
ffprobe -version
```

Install Git, Python, and Node.js using their official Windows installers. Install an FFmpeg build that includes `ffmpeg.exe` and `ffprobe.exe`, add its `bin` directory to `PATH`, and open a new PowerShell window before checking the commands above. Faster-Whisper downloads its selected model the first time it is used.

### Clone the repository

```powershell
git clone https://github.com/amreshchaurasiyatechedu/Dreamer-AI.git
Set-Location .\Dreamer-AI
```

If GitHub prompts for access, authenticate with an account that can access the repository.

### Install backend dependencies

```powershell
Set-Location .\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
```

If PowerShell blocks virtual-environment activation, use the Python executable directly instead:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Review `backend\.env` before enabling any optional integration. The default database is SQLite.

### Install frontend dependencies

In a second PowerShell window:

```powershell
Set-Location .\Dreamer-AI\frontend
npm ci
Copy-Item .env.example .env
```

## Configuration

The backend reads `backend/.env`; the Vite frontend reads `frontend/.env`. The checked-in example files contain defaults/placeholders, not production credentials. Keep real secrets in local environment files or a secrets manager, and never commit them.

### Frontend

| Variable | Purpose | Local example |
|---|---|---|
| `VITE_API_URL` | FastAPI base URL used by the browser client. | `http://localhost:8000` |

### Backend

All backend variables are optional in the settings class unless required to activate the named integration. Defaults below reflect `backend/.env.example`.

| Variable | Purpose / default |
|---|---|
| `APP_NAME` | API application title; default `Dreamer AI`. |
| `CORS_ORIGINS` | Comma-separated explicit browser origins; local defaults are `http://localhost:5173,http://127.0.0.1:5173`. Do not use `*` with credentialed sessions. |
| `FRONTEND_BASE_URL` | Frontend URL used for browser redirects and reset links; local default `http://127.0.0.1:5173`. |
| `DATABASE_URL` | SQLAlchemy database URL; default `sqlite:///./data/dreamer.db`. PostgreSQL URLs are supported. |
| `UPLOAD_DIR`, `EXPORT_DIR`, `FONT_CACHE_DIR` | Local directories for media, rendered exports, and cached render fonts. Defaults are under `./data/`. |
| `MAX_UPLOAD_MB` | Maximum accepted upload size in MB; example default `500`. |
| `RENDER_TIMEOUT_SECONDS` | Maximum render duration; example default `43200` seconds. |
| `AUTH_COOKIE_SECURE` | Set `true` when serving over HTTPS; example default `false` is for local HTTP only. |
| `AUTH_COOKIE_SAMESITE` | Session-cookie SameSite policy; example default `lax`. |
| `SESSION_DAYS` | Session lifetime in days; example default `14`. |
| `PASSWORD_RESET_MINUTES` | Password-reset token lifetime in minutes; example default `30`. |
| `AUTH_SECRET` | Defined in settings but not used by the current database-backed session-cookie flow. Do not treat it as a substitute for secure session configuration. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Google OAuth credentials and callback; leave unset to keep Google sign-in unavailable. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS` | Outbound email configuration for password-reset messages. |
| `S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_PRESIGN_EXPIRY_SECONDS` | S3-compatible media storage and presigned URL settings. Keep credentials private. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | Razorpay checkout and webhook credentials. |
| `ADMIN_EMAILS` | Comma-separated email addresses granted administrator access. |
| `TRANSCRIPTION_PROVIDER` | Transcription provider selection; example default `local`. |
| `WHISPER_MODEL`, `WHISPER_DEVICE`, `WHISPER_COMPUTE_TYPE` | Local Faster-Whisper model/runtime settings; example defaults are `small`, `auto`, and `int8`. |
| `OPENAI_API_KEY` | Enables configured OpenAI-backed features when supplied. |
| `OPENAI_TRANSCRIPTION_MODEL`, `OPENAI_DIARIZATION_MODEL`, `OPENAI_CAPTION_MODEL` | OpenAI model identifiers; example defaults are `whisper-1`, `gpt-4o-transcribe-diarize`, and `gpt-4o-mini`. Model availability depends on the provider account. |

## Running locally

Start the backend from a PowerShell window with the backend virtual environment activated:

```powershell
Set-Location .\Dreamer-AI\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in a second window:

```powershell
Set-Location .\Dreamer-AI\frontend
npm run dev -- --host 127.0.0.1
```

Open the frontend at `http://127.0.0.1:5173`. The backend health endpoint is `http://127.0.0.1:8000/health`; interactive API documentation is at `http://127.0.0.1:8000/docs`.

Run backend tests from the backend directory:

```powershell
Set-Location .\Dreamer-AI\backend
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

Build the frontend:

```powershell
Set-Location .\Dreamer-AI\frontend
npm run build
```

## API documentation

FastAPI serves the full interactive OpenAPI specification at `/docs` and `/openapi.json` on the local backend. The table below summarizes the implemented routes; request and response schemas are available in Swagger. Except for health/capability, plan lookup, authentication bootstrap/public auth operations, and the payment webhook, application data routes require an authenticated session. Mutating browser requests use the CSRF token returned by the auth bootstrap/login flow in the `X-CSRF-Token` header.

| Method and path | Purpose and key input | Response / access |
|---|---|---|
| `GET /health` | Backend health check. | Health status; public. |
| `GET /api/capabilities` | Read available export/runtime capabilities. | Capability JSON; public. |
| `GET /api/auth/providers` | Discover enabled authentication providers. | Provider list; public. |
| `GET /api/auth/csrf` | Start/refresh CSRF bootstrap state. | CSRF token and cookie; public. |
| `POST /api/auth/register` | JSON: email, password (minimum 12 characters), optional display name, and accepted terms. | User/session response and CSRF token; creates account. |
| `POST /api/auth/login` | JSON: email, password, optional `remember_me`. | User/session response and CSRF token; sets session cookie. |
| `POST /api/auth/google/start`, `GET /api/auth/google/callback` | Start and complete configured Google OAuth. | Redirect/session flow; requires Google OAuth configuration. |
| `GET /api/auth/me`, `POST /api/auth/logout` | Read current user or end the current session. | User response or `204`; session required. |
| `POST /api/auth/password-reset`, `POST /api/auth/password-reset/confirm` | Request a reset email or submit reset token and new password. | Accepted/`204`; email delivery requires SMTP. |
| `GET/POST /api/projects`, `GET/PATCH /api/projects/{project_id}` | List/create a project, read it, or update title, language, status, duration, and caption style. | Project JSON; session required. |
| `GET/PUT /api/projects/{project_id}/captions` | Read or replace a project's caption words/segments. | Caption data or `204`; session required. |
| `POST /api/media/upload-url`, `POST /api/media/complete` | Request an upload URL (project, filename, content type, size) and complete the upload (`media_id`). | Upload/media metadata; session required; storage configuration applies. |
| `GET /api/media/projects/{project_id}`, `GET /api/media/{media_id}/download-url` | List project media or request a download URL. | Media data/URL; session required. |
| `POST /api/media/{media_id}/transcribe` | JSON: language, optional denoise and speaker-detection flags. | Transcription result; session required. |
| `POST /api/transcribe` | Multipart: `video` file, optional `language`, `denoise`, `speaker_detection`, and `project_id`. | Timed transcript data; session required. |
| `POST /api/ai/captions` | Request style/caption suggestions from the caption-intelligence service. | Suggestion response; session required; hosted suggestions require explicit use and configuration. |
| `POST /api/export/srt` | JSON: timed `words` or `segments` plus optional caption style/options. | SRT file response; session required. |
| `POST /api/export/mp4` | Multipart: `video`, JSON `segments` and optional `words`, `template`, `mode`, `words_per_line`, `position`, `style`, and `export_options`. | MP4 file response; session and plan checks apply. |
| `POST /api/export/jobs` | Multipart: `video` plus the same caption fields and JSON `export_options`. Enqueues a render. | Job status (`202`); session and plan/encoder checks apply. |
| `GET /api/export/jobs`, `GET /api/export/jobs/{job_id}`, `GET /api/export/jobs/{job_id}/download` | List jobs, read job status, or download a completed render. | Job state or MP4; session required. |
| `GET /api/plans`, `GET /api/usage` | Read plan catalog and account usage. | Plan/usage JSON; usage requires a session. |
| `POST /api/billing/checkout`, `POST /api/billing/webhook` | Start a provider checkout or receive a signed payment event. | Checkout result/webhook acknowledgement; Razorpay configuration required. |
| `/api/brand-kits`, `/api/templates`, `/api/projects/{project_id}/apply-template` | Create/manage brand kits and custom templates, upload logos, duplicate templates, and apply a template. | Resource JSON or status response; session required. |
| `/api/admin/*` | Admin overview, user status, and plan management. | Admin data; requires an administrator account. |

## Export features

- **SRT:** exports subtitle text from the project's timed caption data.
- **MP4:** burns captions using generated ASS subtitles and FFmpeg/libass, with the caption font staged for rendering when possible.
- **Audio/video:** rendering uses the uploaded source media and its audio; supported codec availability is checked against the installed FFmpeg environment.
- **Output options:** four aspect-ratio presets, 720p through 2160p, common frame rates from 24 to 60 FPS, and H.264/H.265 where the matching encoder is installed.
- **Plan enforcement:** backend plan settings and usage validation are authoritative. A technical encoder/rendering failure is distinct from a plan-limit response.
- **Job behavior:** queued status and progress are available through the export-job endpoints. The queue is process-local; use an external worker/queue design before deploying multi-instance rendering.

Large exports may require substantial disk space, memory, CPU time, and model resources. Test hardware and FFmpeg encoder support on the target machine; the application does not promise that every resolution or codec is available on every host.

## Roadmap

### Implemented

- Timed-word transcription with an estimated-timing fallback.
- Multilingual caption handling and a shared script-aware font registry.
- ASS/libass animated caption rendering, SRT export, and configurable MP4 export.
- User accounts, project persistence, plan/usage checks, and optional integration routes.

### Future work

- A durable distributed render queue with worker recovery and multi-instance coordination.
- More comprehensive automated end-to-end coverage across browsers, languages, and export hardware.
- Production deployment guidance, observability, and operational hardening.
- Expanded editor timeline and caption workflow refinements.
- Native Premiere Pro workflow integration (not currently included).

## Contributing

Contributions and bug reports are welcome.

1. Fork the repository and create a focused branch from `main`.
2. Set up the backend and frontend using the instructions above.
3. Keep changes scoped, add or update tests for behavior changes, and avoid committing `.env` files, media, database files, or generated exports.
4. Run the backend tests and frontend production build.
5. Open a pull request describing the change, validation performed, and any configuration impact.

For bugs and feature proposals, use [GitHub Issues](https://github.com/amreshchaurasiyatechedu/Dreamer-AI/issues).

## Security

- Never commit API keys, OAuth secrets, SMTP credentials, payment keys, session material, or database credentials.
- Use explicit CORS origins; do not combine wildcard origins with credentialed browser sessions.
- Use HTTPS and secure cookies in hosted environments.
- Keep media uploads within configured limits and restrict access to user-owned projects and media.
- Optional OAuth, object storage, email, payments, and hosted AI providers must be configured with least-privilege credentials.
- This repository is not a security certification or production deployment guarantee. Review [docs/SECURITY.md](docs/SECURITY.md) before exposing an instance publicly.
- Do not post exploit details in public issues. Use GitHub's private vulnerability reporting feature if it is enabled for the repository.

## License

There is currently no `LICENSE` file in the repository. No license is asserted by this README. Add a license file before redistributing this project under an open-source license.

## Contact

- **Repository:** [github.com/amreshchaurasiyatechedu/Dreamer-AI](https://github.com/amreshchaurasiyatechedu/Dreamer-AI)
- **Issues and feature requests:** [GitHub Issues](https://github.com/amreshchaurasiyatechedu/Dreamer-AI/issues)
