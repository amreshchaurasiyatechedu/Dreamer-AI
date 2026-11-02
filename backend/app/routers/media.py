from pathlib import Path, PurePosixPath
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.config import settings
from app.database import get_db
from app.models import CaptionSegment, MediaFile, Project, utcnow
from app.schemas_accounts import (
    MediaCompleteRequest,
    MediaPresignRequest,
    MediaResponse,
    MediaTranscribeRequest,
)
from app.services.media import detect_silence, prepare_audio, video_duration
from app.services.storage import (
    StorageNotConfigured,
    create_download_url,
    create_upload_form,
    download_object,
    verify_upload,
)
from app.services.transcription import transcribe
from app.services.usage import (
    ensure_transcription_allowed,
    ensure_upload_allowed,
    get_plan,
    record_usage,
)

router = APIRouter(prefix="/api/media", tags=["private media"])
MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
}


def _owned_project(db: Session, project_id: str, user_id: str):
    return db.scalar(
        select(Project).where(Project.id == project_id, Project.user_id == user_id)
    )


def _response(media: MediaFile) -> MediaResponse:
    return MediaResponse(
        id=media.id,
        project_id=media.project_id,
        filename=media.original_name,
        content_type=media.content_type,
        size_bytes=media.size_bytes,
        status=media.status,
    )


@router.post("/upload-url")
def create_upload_url(
    payload: MediaPresignRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    project = _owned_project(db, payload.project_id, user.id)
    if not project:
        raise HTTPException(404, "Project not found.")
    safe_name = PurePosixPath(payload.filename.replace("\\", "/")).name
    suffix = PurePosixPath(safe_name).suffix.lower()
    expected_type = MEDIA_TYPES.get(suffix)
    if not expected_type or payload.content_type != expected_type:
        raise HTTPException(415, "Unsupported video file type.")
    plan = get_plan(db, user.id)
    maximum_bytes = min(
        settings.max_upload_mb,
        int(plan.limits.get("max_upload_mb", settings.max_upload_mb)),
    ) * 1024 * 1024
    if payload.size_bytes > maximum_bytes:
        raise HTTPException(413, "Upload exceeds the configured file-size limit.")
    ensure_upload_allowed(db, user.id, payload.size_bytes)
    media_id = str(uuid4())
    storage_key = f"users/{user.id}/projects/{project.id}/media/{media_id}{suffix}"
    media = MediaFile(
        id=media_id,
        project_id=project.id,
        storage_key=storage_key,
        original_name=safe_name[:255],
        content_type=expected_type,
        size_bytes=payload.size_bytes,
        status="pending",
    )
    db.add(media)
    db.commit()
    try:
        form = create_upload_form(storage_key, expected_type, maximum_bytes)
    except StorageNotConfigured as error:
        db.delete(media)
        db.commit()
        raise HTTPException(503, str(error)) from error
    except Exception as error:
        db.delete(media)
        db.commit()
        raise HTTPException(503, f"Could not create secure upload: {error}") from error
    return {"media": _response(media), "upload": form}


@router.post("/complete", response_model=MediaResponse)
def complete_upload(
    payload: MediaCompleteRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    media = db.get(MediaFile, payload.media_id)
    if not media or not _owned_project(db, media.project_id, user.id):
        raise HTTPException(404, "Media file not found.")
    if media.status != "pending":
        raise HTTPException(409, "This media upload has already been completed.")
    plan = get_plan(db, user.id)
    try:
        actual_size = verify_upload(
            media.storage_key,
            media.content_type,
            min(
                settings.max_upload_mb,
                int(plan.limits.get("max_upload_mb", settings.max_upload_mb)),
            ) * 1024 * 1024,
        )
    except StorageNotConfigured as error:
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except Exception as error:
        raise HTTPException(503, f"Could not verify uploaded media: {error}") from error
    if actual_size > media.size_bytes:
        ensure_upload_allowed(db, user.id, actual_size - media.size_bytes)
    media.size_bytes = actual_size
    media.status = "ready"
    db.commit()
    db.refresh(media)
    return _response(media)


@router.get("/projects/{project_id}")
def list_project_media(
    project_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    if not _owned_project(db, project_id, user.id):
        raise HTTPException(404, "Project not found.")
    rows = db.scalars(
        select(MediaFile)
        .where(MediaFile.project_id == project_id)
        .order_by(MediaFile.created_at.desc())
    )
    return [_response(media) for media in rows]


@router.get("/{media_id}/download-url")
def create_download_url_for_media(
    media_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    media = db.get(MediaFile, media_id)
    if not media or media.status != "ready" or not _owned_project(db, media.project_id, user.id):
        raise HTTPException(404, "Media file not found.")
    try:
        url = create_download_url(media.storage_key)
    except StorageNotConfigured as error:
        raise HTTPException(503, str(error)) from error
    except Exception as error:
        raise HTTPException(503, f"Could not create secure download: {error}") from error
    return {"url": url, "expires_in": settings.s3_presign_expiry_seconds}


@router.post("/{media_id}/transcribe")
async def transcribe_uploaded_media(
    media_id: str,
    payload: MediaTranscribeRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    media = db.get(MediaFile, media_id)
    if not media or media.status != "ready":
        raise HTTPException(404, "Ready media file not found.")
    project = _owned_project(db, media.project_id, user.id)
    if not project:
        raise HTTPException(404, "Ready media file not found.")

    upload_root = Path(settings.upload_dir).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    video_path = upload_root / (
        f"{uuid4().hex}{PurePosixPath(media.original_name).suffix.lower()}"
    )
    audio_path = None
    try:
        await run_in_threadpool(download_object, media.storage_key, str(video_path))
        duration_seconds = await run_in_threadpool(video_duration, str(video_path))
        minutes = ensure_transcription_allowed(
            db,
            user.id,
            duration_seconds,
            uses_ai=settings.transcription_provider.lower() == "openai",
        )
        audio_path = await run_in_threadpool(
            prepare_audio, str(video_path), settings.upload_dir, payload.denoise
        )
        result = await run_in_threadpool(
            transcribe, audio_path, payload.language, payload.speaker_detection
        )
        result["silences"] = await run_in_threadpool(detect_silence, audio_path)
        result["job_id"] = media.id

        db.query(CaptionSegment).filter(
            CaptionSegment.project_id == project.id
        ).delete()
        db.add_all(
            CaptionSegment(
                project_id=project.id,
                start_ms=round(word["start"] * 1000),
                end_ms=round(word["end"] * 1000),
                text=word["word"],
                speaker_id=word.get("speaker_id"),
                estimated=word.get("estimated", False),
            )
            for word in result["words"]
        )
        project.duration_seconds = duration_seconds
        project.language = result.get("language") or payload.language
        project.status = "transcribed" if result["words"] else "draft"
        project.updated_at = utcnow()
        record_usage(
            db,
            user.id,
            "video_minutes",
            minutes,
            project_id=project.id,
            metadata={"duration_seconds": duration_seconds},
        )
        if settings.transcription_provider.lower() == "openai":
            record_usage(
                db,
                user.id,
                "ai_transcriptions",
                1,
                project_id=project.id,
                metadata={"duration_seconds": duration_seconds},
            )
        db.commit()
        return result
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except Exception as error:
        raise HTTPException(
            500, f"Stored media transcription failed: {error}"
        ) from error
    finally:
        if audio_path:
            Path(audio_path).unlink(missing_ok=True)
        video_path.unlink(missing_ok=True)
