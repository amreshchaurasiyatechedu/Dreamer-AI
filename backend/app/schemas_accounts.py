from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas import CaptionStyle, FONT_FAMILIES


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(default="", max_length=120)
    terms_accepted: bool = False

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def require_terms_acceptance(self):
        if not self.terms_accepted:
            raise ValueError("Accept the terms and privacy policy to create an account.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = True


class GoogleStartRequest(BaseModel):
    terms_accepted: bool = False


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    display_name: str
    role: str


class AuthResponse(UserResponse):
    csrf_token: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    language: str = Field(default="auto", max_length=32)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Project title cannot be empty.")
        return value


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    language: str | None = Field(default=None, max_length=32)
    duration_seconds: float | None = Field(default=None, ge=0)
    status: Literal["draft", "transcribed", "rendering", "completed", "failed"] | None = None
    caption_style: CaptionStyle | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Project title cannot be empty.")
        return value


class ProjectResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    title: str
    status: str
    language: str
    duration_seconds: float | None
    caption_style: dict
    created_at: datetime
    updated_at: datetime


class MediaPresignRequest(BaseModel):
    project_id: str
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=120)
    size_bytes: int = Field(gt=0)


class MediaCompleteRequest(BaseModel):
    media_id: str


class MediaTranscribeRequest(BaseModel):
    language: str = Field(default="auto", max_length=32)
    denoise: bool = False
    speaker_detection: bool = False


class MediaResponse(BaseModel):
    id: str
    project_id: str
    filename: str
    content_type: str
    size_bytes: int
    status: str


class CaptionBatchRequest(BaseModel):
    captions: list[dict] = Field(max_length=250_000)


class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    style: CaptionStyle

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Template name cannot be empty.")
        return value


class BrandKitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    colors: list[str] = Field(default_factory=list, max_length=12)
    font_family: str = "auto"
    default_style: CaptionStyle = Field(default_factory=CaptionStyle)
    default_animation: str = "pop-in"
    default_position: Literal["bottom", "center", "top"] = "bottom"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Brand kit name cannot be empty.")
        return value

    @field_validator("colors")
    @classmethod
    def validate_colors(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(r"#?[0-9A-Fa-f]{6}", color) for color in values):
            raise ValueError("Brand colors must be six-digit hexadecimal RGB values.")
        return [color.removeprefix("#").upper() for color in values]

    @field_validator("font_family")
    @classmethod
    def validate_font(cls, value: str) -> str:
        if value not in FONT_FAMILIES:
            raise ValueError("Unsupported font family.")
        return value

    @field_validator("default_animation")
    @classmethod
    def validate_animation(cls, value: str) -> str:
        allowed = {
            "pop-in", "bounce", "zoom-in", "fade-in", "elastic", "scale-up",
            "karaoke-highlight", "word-color-transition", "word-reveal",
        }
        if value not in allowed:
            raise ValueError("Unsupported caption animation.")
        return value


class BrandKitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    colors: list[str] | None = Field(default=None, max_length=12)
    font_family: str | None = None
    default_style: CaptionStyle | None = None
    default_animation: str | None = None
    default_position: Literal["bottom", "center", "top"] | None = None


class BrandLogoUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: Literal["image/png", "image/jpeg", "image/webp"]


class BrandLogoCompleteRequest(BaseModel):
    storage_key: str = Field(min_length=1, max_length=1024)
    content_type: Literal["image/png", "image/jpeg", "image/webp"]


class TemplateApplyRequest(BaseModel):
    template_id: str


class CheckoutRequest(BaseModel):
    plan_key: Literal["starter", "pro", "business"]
