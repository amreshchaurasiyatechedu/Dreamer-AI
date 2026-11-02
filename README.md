# Dreamer AI — MVP starter

A local-first AI captioning studio with React + TypeScript, FastAPI, Faster-Whisper,
optional hosted transcription, FFmpeg noise reduction, SRT export and MP4 caption burn-in.

## Windows setup
1. Install Python 3.11, Node.js 20 LTS+, and FFmpeg. Add `ffmpeg.exe` to PATH.
2. Open PowerShell for the backend:
```powershell
Set-Location 'D:\Dreamer AI\backend'
if (!(Test-Path '.venv\Scripts\python.exe')) { py -3.11 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path '.env')) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
3. In another PowerShell for the frontend:
```powershell
Set-Location 'D:\Dreamer AI\frontend'
npm ci
if (!(Test-Path '.env')) { Copy-Item .env.example .env }
npm run dev
```
4. Open the Vite URL, normally http://localhost:5173. API docs: http://127.0.0.1:8000/docs.

The frontend reads `VITE_API_URL` from `frontend/.env` (local default:
`http://localhost:8000`). The backend reads `CORS_ORIGINS` from `backend/.env`; for
local development it must include both `http://localhost:5173` and
`http://127.0.0.1:5173`. The API client aligns localhost/127.0.0.1 loopback hosts
with the browser's current host. Keep explicit origins—credentialed sessions reject
wildcard CORS configuration. For production, set `CORS_ORIGINS` to the exact HTTPS
frontend origin and `VITE_API_URL` to the deployed API origin, then restart both
servers after changing either environment file.

## Video and caption workflow
The dashboard links to three working areas: **New video**, **Caption Studio**, and the
**Style library**. Upload a video, select a language (or auto-detect), optionally enable
denoising, generate word timestamps, review the transcript, preview styles against
playback, and export an SRT or burned-in MP4.

The studio defaults to word-by-word captions and also supports grouped (2–3 word) and
phrase modes, words per line, and top/center/bottom positioning. Ten original presets
are available: Rainbow Pop, Neon Glow, Creator Bold, Cinematic, Karaoke, Minimal Clean,
Gaming, Podcast, Motivational and Social Viral. Creator Bold is an original design,
not a copy of another creator's brand or assets. Settings include script-compatible
fonts, font size/weight, per-word colors, rainbow palettes, gradients, outline, shadow,
glow, background, word/letter spacing, animation, speed and intensity. The preview
tracks video playback; animation, word colors, spacing, outline, shadow, glow and
background are also rendered into MP4 using timestamped ASS/libass events.

Accounts use Argon2-hashed passwords, opaque HttpOnly session cookies and CSRF checks.
Projects, captions, Brand Kits, custom templates, plans, subscriptions and usage records
are stored in the application database. The dashboard and the Projects, Brand Kit,
Plans & Usage, and restricted Admin sections read from these APIs. Caption Studio's
**Save changes** action persists edited words and caption styling to the selected
project.

Without S3-compatible storage, the selected source remains in browser memory and is
uploaded temporarily to the local backend for processing; only the project's metadata
and transcript persist. Configure S3 below to retain private source media and enable
the signed-upload workflow. Render execution and job metadata still use the existing
single-process local SQLite queue; they are not yet a distributed production worker.

Faster-Whisper requests word timestamps directly. Each word returned by the API has
`word`, `start`, `end` and `estimated` fields. If word timestamps are unavailable,
the backend proportionally splits each transcript segment among its words and marks
those timings as estimated; the editor labels estimated words. Caption text retains
the transcription's Unicode script and punctuation.

## Caption font library and export
The centralized [`shared/font_registry.json`](./shared/font_registry.json) contains 58
unique font families, including all requested Devanagari and Latin families and the
existing Noto families for Gujarati, Tamil, Telugu, Bengali, Gurmukhi, Urdu, Kannada
and Malayalam. The searchable font picker filters options by the project's detected
or selected script, exposes each family's available weights, and loads the selected
Google Fonts stylesheet for the live preview. The selected family and weight are part
of the saved caption style.

On the first MP4 render using a family, the backend retrieves the matching TrueType
font from the Google Fonts repository and caches it under
`FONT_CACHE_DIR` (default `./data/fonts`, relative to the backend working directory).
Exports pass this cache to FFmpeg/libass with complex text shaping enabled, so
Devanagari and other Indic scripts render as shaped text rather than missing-glyph
boxes. A temporary copy is staged beside each render and removed when the job ends;
the reusable cached font remains. Only public font files are downloaded—media and
transcripts are not sent to Google Fonts. After a font has been cached, rendering it
works offline. For an offline initial setup, place a valid `.ttf`/`.otf` file in
`<FONT_CACHE_DIR>/<font-id>/` using the `id` from the shared registry. The selected
family must be included in the font's internal metadata. If the font cannot be loaded,
the export reports which family failed rather than silently rendering a substitute.
Google Fonts families are distributed under their listed open-source font licenses;
retain those licenses when redistributing font files.

For Windows, keep `FONT_CACHE_DIR` on a local disk writable by the FastAPI account.
The default needs no extra setup; to override it, add a path such as
`FONT_CACHE_DIR=D:\Dreamer AI\data\fonts` to `backend/.env` and restart FastAPI.
Browser font preview requires network access to Google Fonts until the browser has
cached the selected face. FFmpeg's ASS style model distinguishes regular from bold;
the backend selects a matching static TTF weight when Google Fonts provides one.
Variable font weight behavior can therefore differ slightly between browser and
libass previews, although family, glyph shaping, timing, outline, shadow and motion
are shared.

Pure White is a strict text-color palette: the foreground, active-word highlight,
per-word colors and gradient endpoints are locked to `#FFFFFF` in saved styles and
ASS output. Outline, shadow and motion remain adjustable; rainbow, gradient and
color-transition overrides do not change the white text.

Caption appearance can be adjusted per export: family, size, regular/bold weight,
text and highlight colors, individual word-color palette, gradient endpoints, outline,
shadow, glow, background box and opacity, position, word/letter spacing, animation,
speed and intensity. Timestamp-driven export animations include pop-in, bounce,
zoom-in, fade-in, elastic, scale-up, karaoke highlight, word reveal and color
transition. SRT export remains available independently of styling. The new job-based export uses
the selected output aspect ratio/resolution, frame rate, installed codec and bitrate
settings; it maps original audio to AAC when preservation is enabled and when the
source has an audio stream. Silent source videos remain exportable.

Some visual controls are preview-only because ASS/libass does not provide equivalent
rounded caption-box corners or per-event line-height controls; exported background
boxes therefore have square corners and exported multi-line leading is renderer
controlled. Export maps the selected numeric font weight to regular or bold, as
supported by the ASS style model. Browser previews can differ from libass if the
requested system font is not installed on the backend host.

Uploads are stored under the configured upload directory only for the duration of a
transcription/render request; extracted audio and temporary ASS files are removed on
success or failure. Async render jobs remove their uploaded source when they finish.
Transcription and FFmpeg work run off the async API event loop. The Faster-Whisper
model is reused between requests instead of reloaded. Phrase mode caps each animation
group at eight words or four seconds, and the editor initially renders 100 transcript
rows with incremental loading to keep long transcripts responsive. Videos without an
audio stream receive a clear 422 response on transcription; MP4 export still supports
silent videos.
Browsers that support the File System Access API stream MP4 downloads directly to a
user-selected file; other browsers use a Blob download and may temporarily use memory
proportional to the rendered video's size.

### Optional caption intelligence and speaker detection
Caption intelligence is opt-in from Caption Studio. Local heuristics suggest tone,
impact words, colors, emojis, a template and extractive social copy without contacting
an external service or modifying the transcript. With `OPENAI_API_KEY` configured,
the explicit **Suggest captions & style** action can ask OpenAI for additional
suggestions; the original timed words are not changed, and generated title/caption/
description fields are accepted only when they exactly match a transcript sentence or
the full transcript. The transcript is sent to the configured provider only after this
explicit request.

Speaker detection is only offered when the hosted diarization provider is configured.
Enabling it sends the audio to that provider. Local Faster-Whisper transcription does
not identify speakers. The locally hosted app does not provide production-grade
authentication, data isolation or privacy controls.

### Editable timeline and export jobs
Caption Studio includes a horizontally scrollable, zoomable timeline with video, audio,
detected-silence and individually editable caption tracks. Drag a word to retime it,
drag either edge to adjust its duration, or edit the text/timestamps in the transcript
list. Undo/redo is available through the toolbar and Ctrl+Z/Ctrl+Y; Space toggles
playback and the arrow keys seek by one second when the editor is focused. Timeline
blocks are virtualized to the visible time window. The audio waveform is a visual
timeline guide, not a decoded waveform display.

Export settings include 9:16, 16:9, 1:1 and 4:5 output, 720p through 2160p sizing,
24–60 FPS, H.264/H.265 (only when the corresponding FFmpeg encoder is installed),
bitrates, quality, caption burn-in and original-audio preservation. The selected
account plan's database-backed `max_resolution`, `max_fps`, and `monthly_exports`
limits are checked by the API and displayed in the studio; administrators configure
them through `/api/admin/plans`. The current defaults are Free 720p/30 FPS/10 exports,
Starter 1080p/60 FPS/50 exports, Pro 2160p/60 FPS/200 exports, and Business
2160p/60 FPS/1000 exports each month. Export quota counts accepted render submissions,
including submissions that later fail during FFmpeg encoding.

The backend checks installed encoder support; advertised resolution choices describe
output sizing, not a hardware/performance guarantee. The browser preview uses the
selected aspect-ratio frame and source video; it does not resample the video into the
export dimensions. FFmpeg rendering runs in a single-worker local background queue.
Progress, completed jobs and failures appear in the studio; completed files can be
downloaded again from the local history while they remain on disk. Set
`RENDER_TIMEOUT_SECONDS` in the backend `.env` to configure the render timeout
(default 43200 seconds; valid range 60–172800).

The queue and job metadata are stored in SQLite inside the configured export
directory. A backend restart marks queued/running jobs as interrupted; it does not
resume them. Completed exports are retained on disk without an automatic retention
policy, so manage the export directory yourself. This single-process queue is for local
development, not a distributed or multi-user production worker system. Render errors
are surfaced in the job history. Existing SRT export remains independent.

## Accounts, projects, storage and billing

The local database defaults to SQLite at `backend/data/dreamer.db`; run Alembic before
starting the API. For production, set `DATABASE_URL` to a PostgreSQL connection string
(for example `postgresql+psycopg://user:password@host:5432/dreamer`) and run the same
`alembic upgrade head` command. Back up the database and configure `CORS_ORIGINS` and
`FRONTEND_BASE_URL` for the deployed HTTPS origin. Set `AUTH_COOKIE_SECURE=true` when
serving over HTTPS. Do not expose the development server or use SQLite for a
multi-worker production deployment.

Password reset requires `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and, when needed,
`SMTP_USERNAME`/`SMTP_PASSWORD`. Reset requests fail explicitly when SMTP is not
configured. To grant an initial administrator, put its email in the server-only
`ADMIN_EMAILS` value before that account registers. Admin routes support account status,
plan configuration, usage/system overview and failed-job inspection; the UI exposes
account controls and overview, while detailed plan configuration is available through
the authenticated `/api/admin/plans` API.

Email registration requires explicit acceptance of the Terms of Service and Privacy
Policy. Passwords are Argon2-hashed; sign-in uses HttpOnly session cookies and CSRF
checks. Google sign-in is optional and appears only when all three backend values are
configured: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI`.
Register the exact redirect URI in the Google OAuth client, for example
`http://localhost:8000/api/auth/google/callback` for local development. Set
`FRONTEND_BASE_URL` to the frontend origin. For local OAuth, use the same hostname
(`localhost` or `127.0.0.1`) for the frontend and API; browser cookies are hostname
scoped. The OAuth start request is CSRF-protected, and account creation requires the
registration consent checkbox. Without provider credentials, Google sign-in is
disabled rather than simulated.

Private media requires an S3-compatible bucket and server-side `S3_BUCKET`,
`S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, and optionally
`S3_ENDPOINT_URL`. Keep the bucket private and configure its CORS policy to permit the
frontend origin's browser POST and GET requests. The browser uploads only to short-lived
signed URLs; the API scopes object keys to the authenticated user and project and
validates size, declared media type, project ownership and logo file signatures. Never
put storage credentials in Vite environment variables. Cloud source media can be
reopened and transcribed from Projects; temporary uploads remain supported when S3 is
not configured.

The migration seeds Free, Starter, Pro and Business plan limits. Paid tiers deliberately
have no checkout price/provider plan until configured; their default price is not a
claim that a paid plan is free. Configure real prices, limits and Razorpay plan IDs
through the authenticated admin plan API. Set `RAZORPAY_KEY_ID`,
`RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` on the backend, then configure the
provider webhook to call `/api/billing/webhook`. Checkout stays unavailable when the
provider plan or credentials are missing. Webhooks are signature-checked and
deduplicated; card data is not stored. Live provider transactions have not been
verified in this development environment.

Rate limiting currently uses in-process memory, and rendering remains a single-process
SQLite-backed queue. Use a shared limiter and durable distributed worker/job storage
before deploying multiple API workers or treating this as a production SaaS. Quota
checks serialize on the user row where PostgreSQL supports row locks; SQLite local
development does not provide equivalent multi-process guarantees.

Default transcription is local Faster-Whisper. Set `TRANSCRIPTION_PROVIDER=openai` and
`OPENAI_API_KEY` in backend `.env` to use the hosted transcription adapter. Hosted
transcription and diarization send audio to the configured external provider.

## Premiere Pro
For the MVP, download the SRT and import it into Premiere Pro. A native Premiere Pro
UXP panel is a separate later project; this starter does not claim to include one.

## Production work still required
Before general availability, migrate render metadata and execution from the local
SQLite queue to durable PostgreSQL-backed jobs and isolated workers; add a shared
rate-limit store, retention/cleanup policies, operational monitoring and load testing.
Configure real production PostgreSQL, SMTP, private storage, HTTPS and payment-provider
credentials. Do not treat the local single-process deployment as a production service.
