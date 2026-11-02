# Dreamer AI target architecture

## MVP
React browser app -> FastAPI -> FFmpeg extracts audio and optionally applies `afftdn` ->
Faster-Whisper local model (word timestamps enabled) or hosted transcription adapter ->
word-level captions (segment-proportioned and explicitly marked estimated when needed) ->
browser editor/preview -> word-synced SRT or animated ASS-styled MP4 export.

The local-first dashboard routes to video creation, Caption Studio and a style library.
Dashboard metrics describe only the active browser session; projects, billing, accounts,
cloud storage and export history are not backed by persistent services in this MVP.
The editor defaults to one word at a time and also supports 2–3 word groups and phrase
captions, configurable words per line, and top/center/bottom placement. Ten export
styles are Rainbow Pop, Neon Glow, Creator Bold, Cinematic, Karaoke, Minimal Clean,
Gaming, Podcast, Motivational and Social Viral. Creator Bold is an original design,
not copied creator branding. The timed-word response shape is `{ "word": "...",
"start": 1.25, "end": 1.62, "estimated": false }`; text is kept in its original script.

Caption appearance settings are sent to the MP4 endpoint as a validated style object.
The renderer resolves the requested font against the spoken script, uses ASS/libass
color/alpha/blur/stroke/shadow/background, word/letter spacing and timestamped transform tags, and keeps
source dimensions and optional audio streams while encoding H.264/AAC. Script-specific
font installation requirements are documented in the root README; browser-loaded
fonts alone are not available to the server-side renderer.

The preview supports rounded caption boxes and adjustable line height. Those two
controls are preview-only because the ASS/libass export path has no equivalent
per-event rounded box or line-height control. ASS font weight is mapped to regular
or bold; browser font weights may appear more granular than the burned export.

Uploads/audio/ASS outputs use UUID filenames within resolved configured directories.
Source uploads, extracted audio and temporary subtitle files are removed on success
and failure; the final render is removed after its HTTP response is sent. Transcription
and encoding run in a thread pool, and the Faster-Whisper model is cached for reuse.
Phrase animation groups are bounded to eight words/four seconds; ASS export streams
dialogue lines to disk rather than holding a second full subtitle document in memory.
The editor uses a binary search for the active word, memoizes its sorted timeline, and
renders transcript rows incrementally. Transcription of videos without audio returns
HTTP 422; silent video can still be caption-rendered.

## Production target
- React app and optional Premiere Pro UXP panel
- Supabase Auth and PostgreSQL
- Private object storage (Supabase Storage or S3-compatible)
- FastAPI API
- Redis + Celery/RQ workers for transcription/render jobs
- GPU workers for Faster-Whisper; hosted provider fallback
- FFmpeg worker containers with CPU/memory/time limits
- Razorpay for India or Stripe where appropriate; verified webhooks
- Usage ledger, quotas, project history and monitoring

## Suggested tables
profiles(id, display_name, created_at)
projects(id, user_id, title, source_key, duration, language, status, created_at)
caption_segments(id, project_id, start_ms, end_ms, text)
caption_templates(id, owner_id, name, config_json)
subscriptions(id, user_id, provider, provider_subscription_id, status, current_period_end)
usage_events(id, user_id, project_id, operation, units, created_at)

Always derive user identity from a verified token, never from a browser-supplied user_id.
