import json
import os
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.background import BackgroundTask
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.auth import CurrentUser
from app.database import get_db, verify_database
from app.routers import auth as auth_router
from app.routers import admin as admin_router
from app.routers import billing as billing_router
from app.routers import brand as brand_router
from app.routers import media as media_router
from app.routers import projects as projects_router
from app.models import CaptionSegment, Project, utcnow
from app.rate_limit import limiter
from app.schemas import ExportOptions, ExportRequest, IntelligenceRequest, IntelligenceResponse
from app.services.export_jobs import (
    ensure_jobs,
    get_export_job,
    get_output_path,
    initialise_jobs,
    list_export_jobs,
    submit_export_job,
)
from app.services.intelligence import suggest_captions
from app.services.media import detect_silence, prepare_audio, validate_video, video_duration
from app.services.transcription import transcribe
from app.services.subtitles import export_capabilities, make_srt, render
from app.services.usage import (
    ensure_export_allowed,
    ensure_transcription_allowed,
    get_plan,
    record_usage,
)


def _parse_cors_origins(value: str) -> list[str]:
    origins = []
    for raw_origin in value.split(","):
        origin = raw_origin.strip().rstrip("/")
        if not origin:
            continue
        parsed = urlsplit(origin)
        if (
            origin == "*"
            or parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise RuntimeError(
                f"Invalid CORS origin '{raw_origin.strip()}'. Configure explicit HTTP(S) origins; "
                "wildcard origins are not allowed with credentialed sessions."
            )
        origins.append(origin)
    if not origins:
        raise RuntimeError("CORS_ORIGINS must contain at least one explicit frontend origin.")
    return list(dict.fromkeys(origins))


app = FastAPI(title=settings.app_name, version="0.1.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(CORSMiddleware, allow_origins=_parse_cors_origins(settings.cors_origins),
                   allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Content-Type", "X-CSRF-Token"],
                   expose_headers=["X-CSRF-Token"])
app.include_router(auth_router.router)
app.include_router(projects_router.router)
app.include_router(media_router.router)
app.include_router(billing_router.router)
app.include_router(admin_router.router)
app.include_router(brand_router.router)
os.makedirs(settings.upload_dir, exist_ok=True)
os.makedirs(settings.export_dir, exist_ok=True)
initialise_jobs(settings.export_dir)

@app.get("/health")
def health():
    try:
        verify_database()
    except Exception as error:
        raise HTTPException(503, f"Database unavailable: {error}") from error
    return {"ok": True, "app": settings.app_name, "database": "ok"}


@app.get("/api/capabilities")
def api_capabilities():
    try:
        return export_capabilities()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(503, f"Could not inspect media capabilities: {error}")


def _safe_child(directory, filename):
    root = Path(directory).resolve()
    path = (root / filename).resolve()
    if path.parent != root:
        raise RuntimeError("Generated file path escaped its configured directory.")
    return path


async def save_upload(file, max_bytes=None):
    name = (file.filename or "video.mp4").replace("\\", "/").split("/")[-1]
    try: validate_video(name)
    except ValueError as e: raise HTTPException(400, str(e))
    upload_dir = Path(settings.upload_dir).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = _safe_child(upload_dir, uuid.uuid4().hex + Path(name).suffix.lower())
    total = 0
    maximum = max_bytes or settings.max_upload_mb * 1024 * 1024
    try:
        with dest.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > maximum:
                    raise HTTPException(413, "Upload too large")
                out.write(chunk)
        return str(dest)
    except Exception:
        dest.unlink(missing_ok=True)
        raise

@app.post("/api/transcribe")
async def api_transcribe(user: CurrentUser, video: UploadFile = File(...), language: str = Form("auto"),
                         denoise: bool = Form(False),
                         speaker_detection: bool = Form(False),
                         project_id: str = Form(""),
                         db: Session = Depends(get_db)):
    plan = get_plan(db, user.id)
    project = None
    if project_id:
        project = db.scalar(
            select(Project).where(Project.id == project_id, Project.user_id == user.id)
        )
        if not project:
            raise HTTPException(404, "Project not found.")
    upload_limit = min(
        settings.max_upload_mb,
        int(plan.limits.get("max_upload_mb", settings.max_upload_mb)),
    ) * 1024 * 1024
    video_path = await save_upload(video, upload_limit)
    audio_path = None
    try:
        duration_seconds = await run_in_threadpool(video_duration, video_path)
        minute_units = ensure_transcription_allowed(
            db, user.id, duration_seconds,
            uses_ai=settings.transcription_provider.lower() == "openai",
        )
        audio_path = await run_in_threadpool(prepare_audio, video_path, settings.upload_dir, denoise)
        result = await run_in_threadpool(
            transcribe, audio_path, language, speaker_detection
        )
        result["silences"] = await run_in_threadpool(detect_silence, audio_path)
        result["job_id"] = Path(video_path).stem
        record_usage(
            db, user.id, "video_minutes", minute_units,
            project_id=project_id or None,
            metadata={"duration_seconds": duration_seconds},
        )
        if settings.transcription_provider.lower() == "openai":
            record_usage(
                db, user.id, "ai_transcriptions", 1,
                project_id=project_id or None,
                metadata={"duration_seconds": duration_seconds},
            )
        if project:
            db.query(CaptionSegment).filter(CaptionSegment.project_id == project.id).delete()
            db.add_all([
                CaptionSegment(
                    project_id=project.id,
                    start_ms=round(word["start"] * 1000),
                    end_ms=round(word["end"] * 1000),
                    text=word["word"],
                    speaker_id=word.get("speaker_id"),
                    estimated=word.get("estimated", False),
                )
                for word in result["words"]
            ])
            project.duration_seconds = duration_seconds
            project.language = result.get("language") or language
            project.status = "transcribed" if result["words"] else "draft"
            project.updated_at = utcnow()
        db.commit()
        return result
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        raise HTTPException(500, f"Transcription failed: {e}")
    finally:
        if audio_path and os.path.exists(audio_path): os.remove(audio_path)
        Path(video_path).unlink(missing_ok=True)


@app.post("/api/ai/captions", response_model=IntelligenceResponse)
async def ai_captions(req: IntelligenceRequest, user: CurrentUser, use_ai: bool = False):
    try:
        result = await run_in_threadpool(
            suggest_captions,
            [word.model_dump() for word in req.words],
            req.language,
            use_ai,
        )
        return IntelligenceResponse.model_validate(result)
    except ValueError as error:
        raise HTTPException(422, str(error))
    except Exception as error:
        raise HTTPException(502, f"Caption suggestions failed: {error}")


@app.post("/api/export/srt")
def export_srt(req: ExportRequest, user: CurrentUser):
    captions = [word.model_dump() for word in req.words]
    if not captions:
        captions = [segment.model_dump() for segment in req.segments]
    return PlainTextResponse(make_srt(captions), media_type="application/x-subrip")

@app.post("/api/export/mp4")
async def export_mp4(user: CurrentUser, video: UploadFile = File(...), segments: str = Form(...),
                     template: str = Form("rainbow-pop"),
                     words: str = Form("[]"),
                     mode: str = Form("word"),
                     words_per_line: int = Form(3),
                     position: str = Form("bottom"),
                     style: str = Form(""),
                     export_options: str = Form(""),
                     db: Session = Depends(get_db)):
    try:
        req = ExportRequest(
            segments=json.loads(segments),
            words=json.loads(words),
            template=template,
            mode=mode,
            words_per_line=words_per_line,
            position=position,
            style=json.loads(style) if style else None,
        )
        options = ExportOptions.model_validate(
            json.loads(export_options) if export_options else {}
        )
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        raise HTTPException(422, f"Invalid caption export settings: {e}")

    plan = get_plan(db, user.id)
    video_path = await save_upload(
        video,
        min(settings.max_upload_mb, int(plan.limits.get("max_upload_mb", settings.max_upload_mb))) * 1024 * 1024,
    )
    try:
        ensure_export_allowed(db, user.id, options.resolution, options.frame_rate)
        record_usage(
            db, user.id, "exports", 1,
            metadata={
                "resolution": options.resolution,
                "frame_rate": options.frame_rate,
                "quality": options.quality,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        Path(video_path).unlink(missing_ok=True)
        raise
    try:
        output = await run_in_threadpool(
            render,
            video_path,
            [segment.model_dump() for segment in req.segments],
            settings.export_dir,
            template=req.template,
            mode=req.mode,
            words_per_line=req.words_per_line,
            position=req.position,
            words=[word.model_dump() for word in req.words],
            style=req.style.model_dump() if req.style else None,
            options=options.model_dump() if export_options else None,
        )
        return FileResponse(
            output,
            media_type="video/mp4",
            filename="dreamer-ai-captioned.mp4",
            background=BackgroundTask(Path(output).unlink, missing_ok=True),
        )
    except Exception as e:
        raise HTTPException(500, f"Export failed: {e}")
    finally:
        Path(video_path).unlink(missing_ok=True)


@app.post("/api/export/jobs", status_code=202)
async def create_export_job(
    user: CurrentUser,
    video: UploadFile = File(...),
    segments: str = Form("[]"),
    template: str = Form("rainbow-pop"),
    words: str = Form("[]"),
    mode: str = Form("word"),
    words_per_line: int = Form(3),
    position: str = Form("bottom"),
    style: str = Form(""),
    export_options: str = Form("{}"),
    db: Session = Depends(get_db),
):
    try:
        request = ExportRequest(
            segments=json.loads(segments),
            words=json.loads(words),
            template=template,
            mode=mode,
            words_per_line=words_per_line,
            position=position,
            style=json.loads(style) if style else None,
        )
        options = ExportOptions.model_validate(json.loads(export_options))
    except (ValueError, TypeError, json.JSONDecodeError) as error:
        raise HTTPException(422, f"Invalid caption export settings: {error}")

    capabilities = await run_in_threadpool(export_capabilities)
    if options.codec not in capabilities["codecs"]:
        raise HTTPException(
            422, f"{options.codec.upper()} export is unavailable in this FFmpeg environment."
        )
    if options.burn_subtitles and not request.words and not request.segments:
        raise HTTPException(422, "Timed captions are required when subtitle burn-in is enabled.")

    plan = get_plan(db, user.id)
    video_path = await save_upload(
        video,
        min(settings.max_upload_mb, int(plan.limits.get("max_upload_mb", settings.max_upload_mb))) * 1024 * 1024,
    )
    usage_record = None
    usage_record_committed = False
    try:
        ensure_export_allowed(db, user.id, options.resolution, options.frame_rate)
        usage_record = record_usage(
            db, user.id, "exports", 1,
            metadata={
                "resolution": options.resolution,
                "frame_rate": options.frame_rate,
                "quality": options.quality,
            },
        )
        db.commit()
        usage_record_committed = True
        job = submit_export_job(
            video_path,
            {
                "segments": [segment.model_dump() for segment in request.segments],
                "words": [word.model_dump() for word in request.words],
                "template": request.template,
                "mode": request.mode,
                "words_per_line": request.words_per_line,
                "position": request.position,
                "style": request.style.model_dump() if request.style else None,
                "options": options.model_dump(),
            },
            settings.export_dir,
            video.filename or "dreamer-ai-captioned.mp4",
            user_id=user.id,
        )
        return job
    except Exception as error:
        db.rollback()
        if usage_record_committed and usage_record is not None:
            db.delete(usage_record)
            db.commit()
        Path(video_path).unlink(missing_ok=True)
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(500, f"Could not queue MP4 export: {error}")


@app.get("/api/export/jobs")
def api_export_jobs(user: CurrentUser, limit: int = 50):
    ensure_jobs(settings.export_dir)
    return {"jobs": list_export_jobs(settings.export_dir, limit, user.id)}


@app.get("/api/export/jobs/{job_id}")
def api_export_job(job_id: str, user: CurrentUser):
    if not job_id.isalnum() or len(job_id) != 32:
        raise HTTPException(404, "Export job not found.")
    ensure_jobs(settings.export_dir)
    job = get_export_job(settings.export_dir, job_id, user.id)
    if not job:
        raise HTTPException(404, "Export job not found.")
    return job


@app.get("/api/export/jobs/{job_id}/download")
def download_export_job(job_id: str, user: CurrentUser):
    if not job_id.isalnum() or len(job_id) != 32:
        raise HTTPException(404, "Export job not found.")
    ensure_jobs(settings.export_dir)
    output = get_output_path(settings.export_dir, job_id, user.id)
    if not output:
        job = get_export_job(settings.export_dir, job_id, user.id)
        if not job:
            raise HTTPException(404, "Export job not found.")
        if job["status"] != "completed":
            raise HTTPException(409, "Export is not complete.")
        raise HTTPException(410, "The rendered file is no longer available.")
    return FileResponse(
        str(output),
        media_type="video/mp4",
        filename="dreamer-ai-captioned.mp4",
    )
