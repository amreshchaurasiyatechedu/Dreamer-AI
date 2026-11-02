from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.database import get_db
from app.models import CaptionSegment, Project, utcnow
from app.schemas import Word
from app.schemas_accounts import ProjectCreate, ProjectResponse, ProjectUpdate

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _owned_project(db: Session, project_id: str, user_id: str) -> Project:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.user_id == user_id)
    )
    if not project:
        raise HTTPException(404, "Project not found.")
    return project


@router.get("", response_model=list[ProjectResponse])
def list_projects(user: CurrentUser, db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(Project).where(Project.user_id == user.id).order_by(Project.updated_at.desc())
        )
    )


@router.post("", response_model=ProjectResponse, status_code=201)
def create_project(payload: ProjectCreate, user: CurrentUser, db: Session = Depends(get_db)):
    project = Project(user_id=user.id, title=payload.title, language=payload.language)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    return _owned_project(db, project_id, user.id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    project = _owned_project(db, project_id, user.id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key == "title" and value:
            value = value.strip()
        setattr(project, key, value)
    db.commit()
    db.refresh(project)
    return project


@router.get("/{project_id}/captions")
def list_project_captions(project_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    _owned_project(db, project_id, user.id)
    return list(
        db.scalars(
            select(CaptionSegment)
            .where(CaptionSegment.project_id == project_id)
            .order_by(CaptionSegment.start_ms, CaptionSegment.id)
        )
    )


@router.put("/{project_id}/captions", status_code=204)
def replace_project_captions(
    project_id: str,
    captions: list[Word],
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    if len(captions) > 250_000:
        raise HTTPException(413, "A project can contain at most 250,000 caption words.")
    project = _owned_project(db, project_id, user.id)
    db.query(CaptionSegment).filter(CaptionSegment.project_id == project.id).delete()
    db.add_all([
        CaptionSegment(
            project_id=project.id,
            start_ms=round(word.start * 1000),
            end_ms=round(word.end * 1000),
            text=word.word,
            speaker_id=word.speaker_id,
            estimated=word.estimated,
        )
        for word in captions
    ])
    project.updated_at = utcnow()
    project.status = "transcribed" if captions else "draft"
    db.commit()
    return Response(status_code=204)
