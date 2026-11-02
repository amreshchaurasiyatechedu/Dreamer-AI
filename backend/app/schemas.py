import json
import re
from pathlib import Path
import math
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


FONT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "shared" / "font_registry.json"
FONT_REGISTRY_DATA = json.loads(FONT_REGISTRY_PATH.read_text(encoding="utf-8"))
FONT_REGISTRY = FONT_REGISTRY_DATA["fonts"]
FONT_BY_FAMILY = {font["family"]: font for font in FONT_REGISTRY}
FONT_FAMILIES = {"auto", *FONT_BY_FAMILY}
PALETTES = {
    "pure-white": ["FFFFFF"],
    "simple": ["FFFFFF", "D1D5DB", "9CA3AF", "64748B"],
    "vibrant": ["FFE35B", "FF63D8", "42E5FF", "6BFF9A", "FFAD57", "B793FF"],
    "neon": ["55EFFF", "FF55D6", "AA77FF", "55FF88", "FFF355", "FF743D"],
    "sunset": ["FF5B62", "FF8B52", "FFC857", "FF5DA2", "B15EFF", "FF6B6B"],
    "ocean": ["38D9FF", "2589FF", "41E0C1", "70F0E7", "6979FF", "53B8FF"],
    "pastel": ["FBCFE8", "DDD6FE", "BFDBFE", "BBF7D0", "FEF3C7"],
    "candy": ["FF5DB1", "FF8A5B", "FFE45E", "5BE7C4", "7B79FF"],
    "midnight": ["CBD5E1", "94A3B8", "818CF8", "A78BFA", "E879F9"],
    "forest": ["BBF7D0", "86EFAC", "4ADE80", "34D399", "A3E635"],
}
DEFAULT_WORD_COLORS = PALETTES["vibrant"]


class Word(BaseModel):
    word: str = Field(min_length=1, max_length=500)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    estimated: bool = False
    speaker_id: str | None = Field(default=None, max_length=80)

    @field_validator("word")
    @classmethod
    def validate_word(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Caption words cannot be empty.")
        return value

    @model_validator(mode="after")
    def validate_timing(self):
        if not math.isfinite(self.start) or not math.isfinite(self.end) or self.end <= self.start:
            raise ValueError("Word end time must be after its finite start time.")
        return self


class Segment(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    text: str = Field(max_length=50000)

    @model_validator(mode="after")
    def validate_timing(self):
        if not math.isfinite(self.start) or not math.isfinite(self.end) or self.end <= self.start:
            raise ValueError("Segment end time must be after its finite start time.")
        return self


class CaptionStyle(BaseModel):
    font_family: str = "auto"
    font_size: int = Field(default=58, ge=16, le=160)
    font_weight: int = Field(default=800, ge=100, le=900)
    text_color: str = "FFFFFF"
    palette: Literal[
        "pure-white", "simple", "vibrant", "neon", "sunset", "ocean",
        "pastel", "candy", "midnight", "forest",
    ] = "vibrant"
    gradient_start: str = "FFE35B"
    gradient_end: str = "55EFFF"
    outline_color: str = "08060B"
    outline_thickness: float = Field(default=3, ge=0, le=16)
    shadow: float = Field(default=3, ge=0, le=20)
    glow: float = Field(default=0, ge=0, le=20)
    background_box: bool = False
    background_color: str = "101018"
    background_opacity: int = Field(default=70, ge=0, le=100)
    highlight_color: str = "FFE34F"
    word_colors: list[str] = Field(default_factory=lambda: DEFAULT_WORD_COLORS.copy(), min_length=1, max_length=12)
    letter_spacing: float = Field(default=0, ge=-5, le=20)
    word_spacing: float = Field(default=4, ge=0, le=40)
    line_spacing: float = Field(default=1.2, ge=0.8, le=2.0)
    background_radius: int = Field(default=12, ge=0, le=40)
    animation: Literal[
        "pop-in", "bounce", "zoom-in", "fade-in", "elastic", "scale-up",
        "karaoke-highlight", "word-color-transition", "word-reveal",
    ] = "pop-in"
    animation_speed: float = Field(default=1, ge=0.25, le=4)
    animation_intensity: float = Field(default=1, ge=0.25, le=2.5)
    language: str = "auto"

    @field_validator("font_family")
    @classmethod
    def validate_font_family(cls, value):
        if value not in FONT_FAMILIES:
            raise ValueError("Unsupported font family.")
        return value

    @field_validator("font_weight")
    @classmethod
    def use_available_font_weight(cls, value, info):
        family = info.data.get("font_family", "auto")
        font = FONT_BY_FAMILY.get(family)
        if not font:
            return value
        return min(font["weights"], key=lambda weight: abs(weight - value))

    @field_validator(
        "text_color", "gradient_start", "gradient_end", "outline_color",
        "background_color", "highlight_color",
    )
    @classmethod
    def validate_color(cls, value):
        if not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
            raise ValueError("Colors must be six-digit hexadecimal RGB values.")
        return value.upper()

    @field_validator("word_colors")
    @classmethod
    def validate_word_colors(cls, values):
        if any(not re.fullmatch(r"[0-9A-Fa-f]{6}", color) for color in values):
            raise ValueError("Word colors must be six-digit hexadecimal RGB values.")
        return [color.upper() for color in values]

    @model_validator(mode="after")
    def apply_palette_colors(self):
        if self.palette == "pure-white":
            self.text_color = "FFFFFF"
            self.highlight_color = "FFFFFF"
            self.gradient_start = "FFFFFF"
            self.gradient_end = "FFFFFF"
            self.word_colors = ["FFFFFF"]
            return self
        if "palette" in self.model_fields_set and "word_colors" not in self.model_fields_set:
            self.word_colors = list(PALETTES[self.palette])
        return self


class ExportRequest(BaseModel):
    segments: list[Segment] = Field(default_factory=list)
    words: list[Word] = Field(default_factory=list, max_length=250_000)
    template: Literal[
        "rainbow-pop", "neon-glow", "creator-pro", "creator-bold",
        "cinematic-gradient", "karaoke-rainbow", "minimal-clean",
        "gaming-style", "podcast", "motivational", "social-viral",
    ] = "rainbow-pop"
    mode: Literal["word", "group", "phrase"] = "word"
    words_per_line: int = Field(default=3, ge=1, le=8)
    position: Literal["bottom", "center", "top"] = "bottom"
    style: CaptionStyle | None = None


class ExportOptions(BaseModel):
    aspect_ratio: Literal["9:16", "16:9", "1:1", "4:5"] = "9:16"
    resolution: Literal[720, 1080, 1440, 2160] = 1080
    frame_rate: Literal[24, 25, 30, 50, 60] = 30
    codec: Literal["h264", "h265"] = "h264"
    audio_bitrate: Literal["96k", "128k", "192k", "256k", "320k"] = "192k"
    video_bitrate: Literal["2M", "5M", "8M", "12M", "20M", "35M", "50M"] = "8M"
    quality: Literal["draft", "standard", "high"] = "standard"
    burn_subtitles: bool = True
    preserve_audio: bool = True


class IntelligenceRequest(BaseModel):
    words: list[Word] = Field(min_length=1, max_length=250_000)
    language: str = Field(default="auto", max_length=32)


class IntelligenceResponse(BaseModel):
    provider: Literal["local", "openai"]
    source_text: str
    sentences: list[str]
    important_words: list[str]
    tone: list[Literal["question", "excitement", "emphasis", "calm", "energetic"]]
    template: str
    colors: list[str]
    emojis: list[str]
    short_caption: str
    title: str
    description: str
    hashtags: list[str]
    meaning_preserved: bool = True
