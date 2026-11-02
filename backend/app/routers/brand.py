from pathlib import PurePosixPath
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.database import get_db
from app.models import BrandKit, CaptionTemplate, Project
from app.schemas_accounts import (
    BrandLogoCompleteRequest,
    BrandLogoUploadRequest,
    BrandKitCreate,
    BrandKitUpdate,
    TemplateApplyRequest,
    TemplateCreate,
)
from app.schemas import FONT_FAMILIES
from app.services.storage import (
    StorageNotConfigured,
    create_download_url,
    create_upload_form,
    delete_object,
    read_prefix,
    verify_upload,
)
from app.services.usage import ensure_template_allowed

router = APIRouter(prefix="/api", tags=["brand kit and templates"])
LOGO_EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
MAX_LOGO_BYTES = 5 * 1024 * 1024


def _owned_brand(db: Session, kit_id: str, user_id: str) -> BrandKit:
    kit = db.scalar(select(BrandKit).where(BrandKit.id == kit_id, BrandKit.user_id == user_id))
    if not kit:
        raise HTTPException(404, "Brand kit not found.")
    return kit


def _owned_template(db: Session, template_id: str, user_id: str) -> CaptionTemplate:
    template = db.scalar(
        select(CaptionTemplate).where(
            CaptionTemplate.id == template_id,
            CaptionTemplate.owner_id == user_id,
        )
    )
    if not template:
        raise HTTPException(404, "Template not found.")
    return template


def _brand_response(kit: BrandKit) -> dict:
    return {
        "id": kit.id,
        "name": kit.name,
        "colors": kit.colors,
        "font_family": kit.font_family,
        "has_logo": bool(kit.logo_storage_key),
        "default_style": kit.default_style,
        "default_animation": kit.default_animation,
        "default_position": kit.default_position,
        "updated_at": kit.updated_at,
    }


def _template_response(template: CaptionTemplate) -> dict:
    return {
        "id": template.id,
        "name": template.name,
        "style": template.config,
        "created_at": template.created_at,
    }


@router.get("/brand-kits")
def list_brand_kits(user: CurrentUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(BrandKit).where(BrandKit.user_id == user.id).order_by(BrandKit.updated_at.desc())
    )
    return [_brand_response(kit) for kit in rows]


@router.post("/brand-kits", status_code=201)
def create_brand_kit(
    payload: BrandKitCreate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    kit = BrandKit(
        user_id=user.id,
        name=payload.name,
        colors=payload.colors,
        font_family=payload.font_family,
        default_style=payload.default_style.model_dump(),
        default_animation=payload.default_animation,
        default_position=payload.default_position,
    )
    db.add(kit)
    db.commit()
    db.refresh(kit)
    return _brand_response(kit)


@router.patch("/brand-kits/{kit_id}")
def update_brand_kit(
    kit_id: str,
    payload: BrandKitUpdate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    kit = _owned_brand(db, kit_id, user.id)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is not None:
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise HTTPException(422, "Brand kit name cannot be empty.")
    if "colors" in changes and changes["colors"] is not None:
        normalized = BrandKitCreate.model_validate({
            "name": kit.name,
            "colors": changes["colors"],
            "font_family": changes.get("font_family", kit.font_family),
            "default_style": changes.get("default_style", kit.default_style),
            "default_animation": changes.get("default_animation", kit.default_animation),
            "default_position": changes.get("default_position", kit.default_position),
        })
        changes["colors"] = normalized.colors
    elif "font_family" in changes and changes["font_family"] not in {
        "auto", "Mukta", "Hind", "Baloo 2", "Noto Sans Devanagari",
        "Tiro Devanagari Hindi", "Noto Sans Gujarati", "Noto Sans Tamil",
        "Noto Sans Telugu", "Noto Sans Bengali", "Noto Sans Gurmukhi",
        "Noto Nastaliq Urdu", "Noto Sans Kannada", "Noto Sans Malayalam",
        "Poppins", "Montserrat", "Bebas Neue", "Anton",
    }:
        raise HTTPException(422, "Unsupported font family.")
    if "default_animation" in changes and changes["default_animation"] not in {
        "pop-in", "bounce", "zoom-in", "fade-in", "elastic", "scale-up",
        "karaoke-highlight", "word-color-transition", "word-reveal",
    }:
        raise HTTPException(422, "Unsupported caption animation.")
    for key, value in changes.items():
        if value is not None:
            setattr(kit, key, value.model_dump() if key == "default_style" else value)
    db.commit()
    db.refresh(kit)
    return _brand_response(kit)


@router.delete("/brand-kits/{kit_id}", status_code=204)
def delete_brand_kit(
    kit_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    kit = _owned_brand(db, kit_id, user.id)
    logo_key = kit.logo_storage_key
    if logo_key:
        try:
            delete_object(logo_key)
        except Exception as error:
            raise HTTPException(503, f"Could not remove the private brand logo: {error}") from error
    db.delete(kit)
    db.commit()
    return Response(status_code=204)


@router.post("/brand-kits/{kit_id}/logo-upload-url")
def brand_logo_upload_url(
    kit_id: str,
    payload: BrandLogoUploadRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    kit = _owned_brand(db, kit_id, user.id)
    content_type = payload.content_type
    name = payload.filename
    suffix = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    expected_suffix = LOGO_EXTENSIONS[content_type]
    if suffix != expected_suffix and not (content_type == "image/jpeg" and suffix == ".jpeg"):
        raise HTTPException(415, "Logo filename extension does not match its content type.")
    key = f"users/{user.id}/brand-kits/{kit.id}/{uuid4().hex}{expected_suffix}"
    try:
        upload = create_upload_form(key, content_type, MAX_LOGO_BYTES)
    except StorageNotConfigured as error:
        raise HTTPException(503, str(error)) from error
    except Exception as error:
        raise HTTPException(503, f"Could not create secure logo upload: {error}") from error
    if kit.logo_pending_key:
        try:
            delete_object(kit.logo_pending_key)
        except Exception as error:
            raise HTTPException(503, f"Could not clean up the previous pending logo: {error}") from error
    kit.logo_pending_key = key
    kit.logo_pending_content_type = content_type
    db.commit()
    return {"upload": upload, "storage_key": key, "expires_in": 900}


@router.post("/brand-kits/{kit_id}/logo-complete")
def complete_brand_logo(
    kit_id: str,
    payload: BrandLogoCompleteRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    kit = _owned_brand(db, kit_id, user.id)
    if not kit.logo_pending_key or payload.storage_key != kit.logo_pending_key:
        raise HTTPException(404, "Logo upload was not found or has expired.")
    if payload.content_type != kit.logo_pending_content_type:
        raise HTTPException(422, "Logo content type does not match the authorized upload.")
    old_key = kit.logo_storage_key
    try:
        verify_upload(kit.logo_pending_key, payload.content_type, MAX_LOGO_BYTES)
    except StorageNotConfigured as error:
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except Exception as error:
        raise HTTPException(503, f"Could not verify uploaded logo: {error}") from error
    try:
        prefix = read_prefix(kit.logo_pending_key, 16)
    except Exception as error:
        raise HTTPException(503, f"Could not verify uploaded logo content: {error}") from error
    valid_signature = (
        payload.content_type == "image/png" and prefix.startswith(b"\x89PNG\r\n\x1a\n")
    ) or (
        payload.content_type == "image/jpeg" and prefix.startswith(b"\xff\xd8\xff")
    ) or (
        payload.content_type == "image/webp" and len(prefix) >= 12
        and prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP"
    )
    if not valid_signature:
        raise HTTPException(422, "Uploaded logo contents do not match the selected image type.")
    kit.logo_storage_key = kit.logo_pending_key
    kit.logo_pending_key = None
    kit.logo_pending_content_type = None
    db.commit()
    if old_key:
        try:
            delete_object(old_key)
        except Exception as error:
            raise HTTPException(503, f"New logo saved, but the previous logo could not be removed: {error}") from error
    return _brand_response(kit)


@router.get("/brand-kits/{kit_id}/logo-url")
def brand_logo_url(kit_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    kit = _owned_brand(db, kit_id, user.id)
    if not kit.logo_storage_key:
        raise HTTPException(404, "This brand kit has no logo.")
    try:
        url = create_download_url(kit.logo_storage_key)
    except StorageNotConfigured as error:
        raise HTTPException(503, str(error)) from error
    return {"url": url}


@router.get("/templates")
def list_custom_templates(user: CurrentUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(CaptionTemplate)
        .where(CaptionTemplate.owner_id == user.id)
        .order_by(CaptionTemplate.created_at.desc())
    )
    return [_template_response(template) for template in rows]


@router.post("/templates", status_code=201)
def create_custom_template(
    payload: TemplateCreate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    ensure_template_allowed(db, user.id)
    template = CaptionTemplate(
        owner_id=user.id, name=payload.name, config=payload.style.model_dump()
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return _template_response(template)


@router.post("/templates/{template_id}/duplicate", status_code=201)
def duplicate_custom_template(
    template_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    source = _owned_template(db, template_id, user.id)
    ensure_template_allowed(db, user.id)
    duplicate = CaptionTemplate(
        owner_id=user.id, name=f"{source.name} copy"[:100], config=source.config.copy()
    )
    db.add(duplicate)
    db.commit()
    db.refresh(duplicate)
    return _template_response(duplicate)


@router.patch("/templates/{template_id}")
def update_custom_template(
    template_id: str,
    payload: TemplateCreate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    template = _owned_template(db, template_id, user.id)
    template.name = payload.name
    template.config = payload.style.model_dump()
    db.commit()
    db.refresh(template)
    return _template_response(template)


@router.delete("/templates/{template_id}", status_code=204)
def delete_custom_template(
    template_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    template = _owned_template(db, template_id, user.id)
    db.delete(template)
    db.commit()
    return Response(status_code=204)


@router.post("/projects/{project_id}/apply-template")
def apply_custom_template(
    project_id: str,
    payload: TemplateApplyRequest,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    if not project:
        raise HTTPException(404, "Project not found.")
    template = _owned_template(db, payload.template_id, user.id)
    project.caption_style = template.config.copy()
    db.commit()
    return {"project_id": project.id, "template_id": template.id, "style": project.caption_style}
