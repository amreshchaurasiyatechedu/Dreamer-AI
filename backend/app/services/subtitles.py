import json
import math
import queue
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import requests
from app.config import settings
from app.schemas import (
    CaptionStyle,
    ExportOptions,
    FONT_BY_FAMILY,
    FONT_FAMILIES,
    FONT_REGISTRY,
    PALETTES as STYLE_PALETTES,
)


PALETTES = STYLE_PALETTES
LANGUAGE_SCRIPTS = {
    "hi": "devanagari", "mr": "devanagari",
    "gu": "gujarati", "ta": "tamil", "te": "telugu",
    "bn": "bengali", "pa": "gurmukhi", "ur": "arabic",
    "kn": "kannada", "ml": "malayalam",
}
SCRIPT_RANGES = (
    (0x0900, 0x097F, "devanagari"),
    (0x0980, 0x09FF, "bengali"),
    (0x0A00, 0x0A7F, "gurmukhi"),
    (0x0A80, 0x0AFF, "gujarati"),
    (0x0B80, 0x0BFF, "tamil"),
    (0x0C00, 0x0C7F, "telugu"),
    (0x0C80, 0x0CFF, "kannada"),
    (0x0D00, 0x0D7F, "malayalam"),
    (0x0600, 0x06FF, "arabic"),
)
MAX_PHRASE_WORDS = 8
MAX_PHRASE_SECONDS = 4.0
FONTS_BY_SCRIPT = {
    script: {
        font["family"] for font in FONT_REGISTRY if script in font["scripts"]
    }
    for script in {script for font in FONT_REGISTRY for script in font["scripts"]}
}
SCRIPT_FALLBACKS = {
    "devanagari": "Noto Sans Devanagari",
    "latin": "Poppins",
    "gujarati": "Noto Sans Gujarati",
    "tamil": "Noto Sans Tamil",
    "telugu": "Noto Sans Telugu",
    "bengali": "Noto Sans Bengali",
    "gurmukhi": "Noto Sans Gurmukhi",
    "arabic": "Noto Nastaliq Urdu",
    "kannada": "Noto Sans Kannada",
    "malayalam": "Noto Sans Malayalam",
}
FONT_FILE_LIMIT = 40 * 1024 * 1024
GOOGLE_FONTS_REPOSITORY = "https://api.github.com/repos/google/fonts/contents/"


def _get_font_request(url, **kwargs):
    try:
        return requests.get(url, **kwargs)
    except requests.RequestException as error:
        raise RuntimeError(
            "Could not access Google Fonts. Check the backend's internet connection "
            "or install the selected font in the persistent font cache."
        ) from error
ASS_ANIMATIONS = {
    "pop-in": "pop",
    "bounce": "bounce",
    "zoom-in": "zoom",
    "fade-in": "fade",
    "elastic": "elastic",
    "scale-up": "scale",
    "karaoke-highlight": "none",
    "word-color-transition": "color",
    "word-reveal": "reveal",
}
STYLES = {
    "rainbow-pop": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00000000",
        "bold": 1,
        "outline_size": 4,
        "shadow": 3,
        "animation": "pop",
    },
    "neon-glow": {
        "font": "Arial",
        "color": "&H00FFF6FF",
        "outline": "&H00301420",
        "bold": 1,
        "outline_size": 4,
        "shadow": 2,
        "animation": "glow",
    },
    "creator-pro": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00000000",
        "bold": 1,
        "outline_size": 3,
        "shadow": 2,
        "animation": "scale",
    },
    "karaoke-rainbow": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00140A20",
        "bold": 1,
        "outline_size": 3,
        "shadow": 2,
        "animation": "fade",
    },
    "cinematic-gradient": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00150B28",
        "bold": 1,
        "outline_size": 5,
        "shadow": 4,
        "animation": "scale",
    },
    "gaming-style": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00100720",
        "bold": 1,
        "outline_size": 5,
        "shadow": 4,
        "animation": "bounce",
    },
    "creator-bold": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00000000",
        "bold": 1,
        "outline_size": 5,
        "shadow": 3,
        "animation": "pop",
    },
    "minimal-clean": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H70000000",
        "bold": 0,
        "outline_size": 1,
        "shadow": 1,
        "animation": "fade",
    },
    "podcast": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00140D09",
        "bold": 1,
        "outline_size": 3,
        "shadow": 3,
        "animation": "fade",
    },
    "motivational": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H001A1005",
        "bold": 1,
        "outline_size": 4,
        "shadow": 4,
        "animation": "scale",
    },
    "social-viral": {
        "font": "Arial",
        "color": "&H00FFFFFF",
        "outline": "&H00130B21",
        "bold": 1,
        "outline_size": 5,
        "shadow": 4,
        "animation": "bounce",
    },
}
TEMPLATE_DEFAULTS = {
    "rainbow-pop": {"animation": "pop-in", "palette": "vibrant"},
    "neon-glow": {"animation": "word-color-transition", "palette": "neon", "glow": 5},
    "creator-pro": {"animation": "scale-up", "highlight_color": "FFE34F"},
    "karaoke-rainbow": {"animation": "karaoke-highlight", "highlight_color": "55EFFF"},
    "cinematic-gradient": {"animation": "word-color-transition", "palette": "sunset"},
    "gaming-style": {"animation": "bounce", "palette": "neon", "glow": 4},
    "creator-bold": {
        "animation": "elastic", "font_size": 68, "font_weight": 900,
        "highlight_color": "FFE34F", "outline_thickness": 5,
    },
    "minimal-clean": {
        "animation": "fade-in", "font_size": 46, "font_weight": 500,
        "text_color": "FFFFFF", "outline_thickness": 1, "shadow": 2,
        "background_box": True, "background_color": "101018",
        "background_opacity": 48,
    },
    "podcast": {
        "animation": "fade-in", "palette": "sunset",
        "background_box": True, "background_color": "17110D",
        "background_opacity": 58, "highlight_color": "FFC779",
    },
    "motivational": {
        "animation": "scale-up", "gradient_start": "FFE35B",
        "gradient_end": "FF824D", "font_weight": 800,
    },
    "social-viral": {
        "animation": "bounce", "palette": "neon", "glow": 3,
        "background_box": True, "background_color": "160B23",
        "background_opacity": 38,
    },
}


def srt_time(seconds):
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def make_srt(segments):
    rows = []
    for i, seg in enumerate(segments, 1):
        start = float(seg["start"])
        end = float(seg["end"])
        text = str(seg.get("word", seg.get("text", ""))).strip()
        if text and end > start:
            rows.append(f"{i}\n{srt_time(start)} --> {srt_time(end)}\n{text}\n")
    return "\n".join(rows)


def _words_from_segments(segments):
    words = []
    for segment in segments:
        raw_words = re.findall(r"\S+", str(segment.get("text", "")).strip())
        if not raw_words:
            continue
        start = float(segment["start"])
        end = float(segment["end"])
        duration = max(0.01, end - start)
        weights = [max(1, len(word)) for word in raw_words]
        total = sum(weights)
        cursor = start
        for index, (word, weight) in enumerate(zip(raw_words, weights)):
            word_end = end if index == len(raw_words) - 1 else cursor + duration * weight / total
            words.append({
                "word": word,
                "start": cursor,
                "end": max(cursor + 0.001, word_end),
                "estimated": True,
            })
            cursor = word_end
    return words


def _normalise_words(words, segments):
    if not words:
        words = _words_from_segments(segments)
    result = []
    for item in words:
        word = str(item.get("word", item.get("text", ""))).strip()
        start = float(item["start"])
        end = float(item["end"])
        if word and math.isfinite(start) and math.isfinite(end) and start >= 0 and end > start:
            result.append({
                "word": word,
                "start": start,
                "end": end,
                "estimated": bool(item.get("estimated", False)),
            })
    return sorted(result, key=lambda item: (item["start"], item["end"]))


def _phrase_groups(words):
    group = []
    group_start = 0.0
    for word in words:
        # Bound phrase size so a long pause-free transcript cannot cause quadratic ASS work.
        if group and (
            len(group) >= MAX_PHRASE_WORDS
            or float(word["end"]) - group_start > MAX_PHRASE_SECONDS
        ):
            yield group
            group = []
        if not group:
            group_start = float(word["start"])
        group.append(word)
        if re.search(r"[.!?…।॥][\"'’”)\]]*$", word["word"]):
            yield group
            group = []
    if group:
        yield group


def _caption_groups(words, mode, words_per_line):
    if mode == "word":
        for index, word in enumerate(words):
            yield index, [word]
    elif mode == "group":
        group_size = min(3, words_per_line)
        for index in range(0, len(words), group_size):
            yield index, words[index:index + group_size]
    else:
        offset = 0
        for group in _phrase_groups(words):
            yield offset, group
            offset += len(group)


def _ass_escape(text):
    return (
        str(text).replace("\\", "\\\\").replace("{", "(").replace("}", ")")
        .replace("\r", " ").replace("\n", " ")
    )


def _ass_color(rgb, alpha="00"):
    red, green, blue = rgb[0:2], rgb[2:4], rgb[4:6]
    return f"&H{alpha}{blue}{green}{red}"


def _script_counts(words):
    script_counts = {}
    for word in words:
        for character in word["word"]:
            codepoint = ord(character)
            for start, end, script in SCRIPT_RANGES:
                if start <= codepoint <= end:
                    script_counts[script] = script_counts.get(script, 0) + 1
                    break
    return script_counts


def _language_script(language, words):
    script_counts = _script_counts(words)
    if script_counts:
        return max(script_counts, key=script_counts.get)
    return LANGUAGE_SCRIPTS.get(language, "latin")


def _resolve_font(font_family, language, words):
    script_counts = _script_counts(words)
    required_scripts = set(script_counts) or {
        LANGUAGE_SCRIPTS.get(language, "latin"),
    }
    font = FONT_BY_FAMILY.get(font_family) if font_family in FONT_FAMILIES else None
    if font and required_scripts.issubset(font["scripts"]):
        return font_family
    dominant_script = max(script_counts, key=script_counts.get) if script_counts else next(iter(required_scripts))
    fallback = SCRIPT_FALLBACKS.get(dominant_script, SCRIPT_FALLBACKS["latin"])
    fallback_entry = FONT_BY_FAMILY.get(fallback)
    if fallback_entry and required_scripts.issubset(fallback_entry["scripts"]):
        return fallback
    compatible = next(
        (entry["family"] for entry in FONT_REGISTRY
         if required_scripts.issubset(entry["scripts"])),
        None,
    )
    return compatible or fallback


def _font_cache_path():
    path = Path(settings.font_cache_dir).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


def _is_valid_cached_font(path):
    try:
        if not 0 < path.stat().st_size <= FONT_FILE_LIMIT:
            return False
        with path.open("rb") as font_file:
            return font_file.read(4) in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1")
    except OSError:
        return False


def _font_weight_label(weight):
    return {
        100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular",
        500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold",
        900: "Black", 1000: "Black",
    }.get(weight, "Regular")


def _font_candidates(font, weight):
    api_url = GOOGLE_FONTS_REPOSITORY + quote(font["repository_path"], safe="/")
    response = _get_font_request(
        api_url,
        headers={"Accept": "application/vnd.github+json"},
        timeout=(5, 20),
    )
    if response.status_code != 200:
        raise RuntimeError(
            f"Could not locate the {font['family']} font in the Google Fonts repository "
            f"(HTTP {response.status_code}). Check network access or install the font locally."
        )
    try:
        entries = response.json()
    except requests.RequestException as error:
        raise RuntimeError(f"Google Fonts returned invalid metadata for {font['family']}.") from error
    if not isinstance(entries, list):
        raise RuntimeError(f"Google Fonts returned an invalid file listing for {font['family']}.")
    ttf_entries = [
        item for item in entries
        if isinstance(item, dict) and item.get("type") == "file"
        and str(item.get("name", "")).lower().endswith(".ttf")
    ]
    if not ttf_entries:
        static_dir = next(
            (item for item in entries if isinstance(item, dict)
             and item.get("type") == "dir" and item.get("name") == "static"),
            None,
        )
        if static_dir:
            response = _get_font_request(
                static_dir["url"],
                headers={"Accept": "application/vnd.github+json"},
                timeout=(5, 20),
            )
            if response.status_code != 200:
                raise RuntimeError(
                    f"Could not list static {font['family']} font files "
                    f"(HTTP {response.status_code})."
                )
            try:
                entries = response.json()
            except requests.RequestException as error:
                raise RuntimeError(f"Google Fonts returned invalid files for {font['family']}.") from error
            ttf_entries = [
                item for item in entries
                if isinstance(item, dict) and item.get("type") == "file"
                and str(item.get("name", "")).lower().endswith(".ttf")
            ]
    if not ttf_entries:
        raise RuntimeError(
            f"No TrueType font file is published for {font['family']}; "
            "install a compatible local font before exporting."
        )
    label = _font_weight_label(weight).lower()
    exact = [
        item for item in ttf_entries
        if "[" not in item.get("name", "") and re.search(
            rf"(?:^|[-_]){re.escape(label)}(?:[-_.]|$)",
            item.get("name", "").lower(),
        )
    ]
    regular = [
        item for item in ttf_entries
        if "[" not in item.get("name", "") and "regular" in item.get("name", "").lower()
    ]
    variable = [item for item in ttf_entries if "[" in item.get("name", "")]
    return (exact or (regular if weight < 600 else []) or variable or regular or ttf_entries)[0]


def _font_file(font_family, weight):
    font = FONT_BY_FAMILY.get(font_family)
    if not font:
        raise ValueError(f"Unsupported font family '{font_family}'.")
    cache_dir = _font_cache_path() / font["id"]
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest = cache_dir / f"weight-{weight}.txt"
    if manifest.is_file():
        cached_name = manifest.read_text(encoding="utf-8").strip()
        cached = cache_dir / Path(cached_name).name
        if _is_valid_cached_font(cached):
            return cached
    cache_fonts = [*cache_dir.glob("*.ttf"), *cache_dir.glob("*.otf")]
    variable_font = next(
        (path for path in cache_fonts
         if "[" in path.name and _is_valid_cached_font(path)),
        None,
    )
    if variable_font:
        manifest.write_text(variable_font.name, encoding="utf-8")
        return variable_font
    installed_font = next(
        (path for path in cache_fonts if _is_valid_cached_font(path)),
        None,
    )
    if installed_font:
        manifest.write_text(installed_font.name, encoding="utf-8")
        return installed_font
    candidate = _font_candidates(font, weight)
    filename = Path(candidate["name"]).name
    if filename in ("", ".", ".."):
        raise RuntimeError(f"Google Fonts returned an unsafe file name for {font_family}.")
    cached = cache_dir / filename
    if _is_valid_cached_font(cached):
        return cached
    download_url = candidate.get("download_url", "")
    if not download_url.startswith("https://raw.githubusercontent.com/google/fonts/"):
        raise RuntimeError(f"Google Fonts returned an unexpected download URL for {font_family}.")
    response = _get_font_request(download_url, stream=True, timeout=(5, 30))
    if response.status_code != 200:
        raise RuntimeError(
            f"Could not download the {font_family} font file (HTTP {response.status_code})."
        )
    temporary = cache_dir / (filename + "." + uuid.uuid4().hex + ".part")
    total = 0
    try:
        with temporary.open("wb") as target:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if not chunk:
                    continue
                total += len(chunk)
                if total > FONT_FILE_LIMIT:
                    raise RuntimeError(f"The {font_family} font file exceeded the 40 MB safety limit.")
                target.write(chunk)
        with temporary.open("rb") as source:
            signature = source.read(4)
        if signature not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
            raise RuntimeError(f"The downloaded {font_family} file is not a supported TrueType/OpenType font.")
        temporary.replace(cached)
        manifest.write_text(cached.name, encoding="utf-8")
    except requests.RequestException as error:
        raise RuntimeError(f"The {font_family} font download was interrupted.") from error
    finally:
        temporary.unlink(missing_ok=True)
        response.close()
    return cached


def _stage_font(font_family, weight, export_dir):
    cached_font = _font_file(font_family, weight)
    font_dir = export_dir / ("font_" + uuid.uuid4().hex)
    font_dir.mkdir()
    try:
        shutil.copy2(cached_font, font_dir / cached_font.name)
    except OSError:
        font_dir.rmdir()
        raise
    return font_dir


def _gradient_color(start, end, progress):
    first = tuple(int(start[index:index + 2], 16) for index in (0, 2, 4))
    last = tuple(int(end[index:index + 2], 16) for index in (0, 2, 4))
    return "".join(
        f"{round(left + (right - left) * progress):02X}"
        for left, right in zip(first, last)
    )


def _word_color(index, active, style, template, total_words):
    if style.palette == "pure-white":
        return "FFFFFF"
    if template in ("creator-pro", "creator-bold"):
        return style.highlight_color if active else style.text_color
    if style.animation == "karaoke-highlight":
        return style.highlight_color if active else style.text_color
    if template in ("cinematic-gradient", "motivational"):
        return _gradient_color(
            style.gradient_start, style.gradient_end,
            index / max(1, total_words - 1),
        )
    if template in ("neon-glow", "rainbow-pop", "gaming-style", "social-viral"):
        palette = style.word_colors or list(PALETTES[style.palette])
        return palette[index % len(palette)]
    if template in ("minimal-clean", "podcast"):
        return style.highlight_color if active else style.text_color
    if style.animation == "word-color-transition" or template in (
        "karaoke-rainbow",
    ):
        palette = style.word_colors or list(PALETTES[style.palette])
        return palette[index % len(palette)] if active else style.text_color
    return style.text_color


def _animation_tags(animation, speed, intensity=1):
    duration = max(50, round(150 / speed))
    overshoot = max(105, min(175, round(100 + (12 + speed * 4) * intensity)))
    if animation in ("pop", "bounce"):
        return (
            rf"\fscx{max(35, round(100 - 30 * intensity))}"
            rf"\fscy{max(35, round(100 - 30 * intensity))}"
            rf"\t(0,{duration // 2},\fscx{overshoot}\fscy{overshoot})"
            rf"\t({duration // 2},{duration},\fscx100\fscy100)"
        )
    if animation == "elastic":
        stretch = max(110, min(180, round(120 + 20 * intensity)))
        return (
            rf"\fscx{max(35, round(100 - 32 * intensity))}"
            rf"\fscy{max(35, round(100 - 32 * intensity))}"
            rf"\t(0,{duration // 3},\fscx{stretch}\fscy{max(90, 200 - stretch)})"
            rf"\t({duration // 3},{duration},\fscx100\fscy100)"
        )
    if animation == "zoom":
        scale = max(110, round(135 + 15 * intensity))
        return rf"\fscx{scale}\fscy{scale}\t(0,{duration},\fscx100\fscy100)"
    if animation == "scale":
        scale = max(40, round(100 - 18 * intensity))
        return rf"\fscx{scale}\fscy{scale}\t(0,{duration},\fscx100\fscy100)"
    if animation in ("fade", "reveal"):
        return rf"\alpha&HFF&\t(0,{duration},\alpha&H00&)"
    if animation == "color":
        return rf"\1c{_ass_color('FFFFFF')}\t(0,{duration},\1c{_ass_color('FFE34F')})"
    return ""


def _display_words(group, active_index, template, style, animation,
                   group_offset, total_words):
    rendered = []
    for index, item in enumerate(group):
        active = index == active_index
        global_index = group_offset + index
        colour = _ass_color(_word_color(global_index, active, style, template, total_words))
        tags = (
            rf"\1c{colour}\bord{style.outline_thickness:g}"
            rf"\shad{style.shadow:g}\fsp{style.letter_spacing:g}"
            rf"\b{1 if style.font_weight >= 600 else 0}"
        )
        if style.glow:
            tags += rf"\blur{style.glow:g}"
        if active and animation not in ("none", "color"):
            tags += _animation_tags(
                animation, style.animation_speed, style.animation_intensity
            )
        if active and animation == "color":
            duration = max(50, round(150 / style.animation_speed))
            tags += rf"\1c{_ass_color(style.text_color)}\t(0,{duration},\1c{colour})"
        rendered.append(r"{" + tags + r"}" + _ass_escape(item["word"]))
    return rendered


def _events_for_group(group, template, style, animation, words_per_line, max_chars,
                      group_offset, total_words):
    events = []
    for active_index, word in enumerate(group):
        start = float(word["start"])
        end = float(group[active_index + 1]["start"]) if active_index + 1 < len(group) else float(word["end"])
        if end <= start:
            end = float(word["end"])
        if end <= start:
            continue

        rendered = _display_words(
            group, active_index, template, style, animation, group_offset, total_words
        )
        lines = []
        line = []
        line_length = 0
        for token, item in zip(rendered, group):
            token_length = len(item["word"])
            if line and (len(line) >= words_per_line or line_length + token_length + 1 > max_chars):
                lines.append(line)
                line = []
                line_length = 0
            line.append(token)
            line_length += token_length + (1 if len(line) > 1 else 0)
        if line:
            lines.append(line)
        word_gap = r"\h" * max(0, min(8, round(style.word_spacing / 5)))
        text = r"\N".join((" " + word_gap).join(line) for line in lines)
        events.append((start, end, text))
    return events


def _prepare_ass(captions, template, mode, words_per_line, position,
                 resolution, style):
    words = _normalise_words(captions.get("words", []), captions.get("segments", [])) \
        if isinstance(captions, dict) else _normalise_words(captions, [])
    if not words:
        return "", words, None, None, 0, words_per_line, template
    template = template if template in STYLES else "rainbow-pop"
    style_values = {**TEMPLATE_DEFAULTS[template], **(style or {})}
    style = CaptionStyle.model_validate(style_values)
    words_per_line = max(1, min(8, int(words_per_line)))
    width, height = resolution
    margin_x = max(30, round(width * 0.06))
    margin_y = max(40, round(height * 0.075))
    font_size = max(16, round(style.font_size * height / 1080))
    longest = max(len(word["word"]) for word in words)
    available_width = width - 2 * margin_x
    max_chars = max(8, int(available_width / (font_size * 0.56)))
    if longest > max_chars:
        font_size = max(20, round(available_width / (longest * 0.56)))
        max_chars = max(8, int(available_width / (font_size * 0.56)))
    alignment = {"bottom": 2, "center": 5, "top": 8}.get(position, 2)
    font_family = _resolve_font(style.font_family, style.language, words)
    outline_color = _ass_color(style.outline_color)
    back_color = _ass_color(
        style.background_color,
        alpha=f"{round(255 * (100 - style.background_opacity) / 100):02X}",
    )
    border_style = 3 if style.background_box else 1
    animation = ASS_ANIMATIONS[style.animation]

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_family},{font_size},{_ass_color(style.text_color)},"
        f"&H000000FF,{outline_color},{back_color},"
        f"{1 if style.font_weight >= 600 else 0},0,{border_style},"
        f"{style.outline_thickness:g},{style.shadow:g},{alignment},"
        f"{margin_x},{margin_x},{margin_y},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    return header, words, style, animation, max_chars, words_per_line, template


def _ass_time(seconds):
    centiseconds = max(0, round(float(seconds) * 100))
    hours, centiseconds = divmod(centiseconds, 360000)
    minutes, centiseconds = divmod(centiseconds, 6000)
    seconds, centiseconds = divmod(centiseconds, 100)
    return f"{hours}:{minutes:02}:{seconds:02}.{centiseconds:02}"


def _iter_ass_dialogues(words, template, mode, style, words_per_line,
                        max_chars, animation):
    for offset, group in _caption_groups(words, mode, words_per_line):
        for start, end, text in _events_for_group(
            group, template, style, animation, words_per_line, max_chars,
            offset, len(words),
        ):
            yield (
                f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},"
                f"Default,,0,0,0,,{text}"
            )


def make_ass(captions, template="rainbow-pop", mode="word",
             words_per_line=3, position="bottom", resolution=(1080, 1920),
             style=None):
    prepared = _prepare_ass(
        captions, template, mode, words_per_line, position, resolution, style
    )
    header, words, caption_style, animation, max_chars, words_per_line, template = prepared
    if not words:
        return ""
    dialogues = _iter_ass_dialogues(
        words, template, mode, caption_style, words_per_line, max_chars, animation
    )
    return header + "\n".join(dialogues) + "\n"


def _video_resolution(video_path):
    process = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=width,height:format=duration",
            "-select_streams", "v:0", "-of", "json", video_path,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if process.returncode:
        raise RuntimeError((process.stderr or "Could not read video dimensions")[-2500:])
    details = json.loads(process.stdout)
    streams = details.get("streams", [])
    if not streams or not streams[0].get("width") or not streams[0].get("height"):
        raise RuntimeError("The uploaded video has no readable video dimensions.")
    duration = details.get("format", {}).get("duration")
    duration = float(duration) if duration and math.isfinite(float(duration)) else None
    return int(streams[0]["width"]), int(streams[0]["height"]), duration


def _export_dimensions(options):
    bases = {
        "16:9": (16, 9),
        "9:16": (9, 16),
        "1:1": (1, 1),
        "4:5": (4, 5),
    }
    ratio_width, ratio_height = bases[options.aspect_ratio]
    if options.aspect_ratio == "16:9":
        height = options.resolution
        width = round(height * ratio_width / ratio_height)
    elif options.aspect_ratio == "1:1":
        width = height = options.resolution
    elif options.aspect_ratio == "4:5":
        width, height = options.resolution, round(options.resolution * 5 / 4)
    else:
        width, height = options.resolution, round(options.resolution * 16 / 9)
    return max(2, width // 2 * 2), max(2, height // 2 * 2)


def _encoder_for(options):
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if result.returncode:
        raise RuntimeError("Could not inspect installed FFmpeg encoders.")
    encoders = set(re.findall(r"^\s*[VAS][A-Z.]{5}\s+(\S+)", result.stdout, re.MULTILINE))
    encoder = {"h264": "libx264", "h265": "libx265"}[options.codec]
    if encoder not in encoders:
        raise ValueError(f"{options.codec.upper()} export is unavailable: FFmpeg encoder {encoder} is not installed.")
    return encoder


def export_capabilities():
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if result.returncode:
        raise RuntimeError("Could not inspect installed FFmpeg encoders.")
    encoders = set(re.findall(r"^\s*[VAS][A-Z.]{5}\s+(\S+)", result.stdout, re.MULTILINE))
    codecs = []
    if "libx264" in encoders:
        codecs.append("h264")
    if "libx265" in encoders:
        codecs.append("h265")
    return {
        "codecs": codecs,
        "resolutions": [720, 1080, 1440, 2160] if codecs else [],
        "frame_rates": [24, 25, 30, 50, 60],
        "speaker_diarization": settings.transcription_provider.lower() == "openai" and bool(settings.openai_api_key),
        "ai_caption_suggestions": bool(settings.openai_api_key),
        "private_storage": bool(
            settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key
        ),
    }


def _monitor_ffmpeg(process, duration, progress_callback, timeout_seconds):
    if process.stdout is None:
        raise RuntimeError("FFmpeg progress output is unavailable.")

    messages = queue.Queue()

    def read_progress():
        try:
            for line in process.stdout:
                messages.put(line)
        finally:
            messages.put(None)

    reader = threading.Thread(target=read_progress, daemon=True)
    reader.start()
    deadline = time.monotonic() + timeout_seconds
    latest = {}
    reader_finished = False

    while True:
        if process.poll() is not None and reader_finished:
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise TimeoutError(
                f"FFmpeg render exceeded the configured timeout of {timeout_seconds} seconds."
            )
        try:
            line = messages.get(timeout=min(0.5, remaining))
        except queue.Empty:
            continue
        if line is None:
            reader_finished = True
            continue
        key, separator, value = line.strip().partition("=")
        if separator:
            latest[key] = value
        if key == "progress" and duration and progress_callback:
            try:
                current_seconds = int(latest.get("out_time_ms", "0")) / 1_000_000
                progress_callback(
                    min(99, max(1, round(current_seconds / duration * 100)))
                )
            except (TypeError, ValueError):
                pass

    reader.join(timeout=1)
    return process.wait()


def render(video_path, segments, export_dir, template="rainbow-pop",
           mode="word", words_per_line=3, position="bottom", words=None,
           style=None, options=None, progress_callback=None):
    export_dir = Path(export_dir).resolve()
    export_dir.mkdir(parents=True, exist_ok=True)
    video_path = str(Path(video_path).resolve())
    source_width, source_height, duration = _video_resolution(video_path)
    legacy_dimensions = options is None
    options = ExportOptions.model_validate(options or {})
    encoder = _encoder_for(options)
    width, height = (
        (source_width, source_height) if legacy_dimensions
        else _export_dimensions(options)
    )
    resolution = (width, height)
    captions = {"words": words or [], "segments": segments}
    if options.burn_subtitles:
        prepared = _prepare_ass(
            captions, template, mode, words_per_line, position, resolution, style,
        )
        header, timed_words, caption_style, animation, max_chars, words_per_line, template = prepared
        if not timed_words:
            raise ValueError("No valid timed words are available to render.")
        if duration is not None and any(word["end"] > duration + 0.25 for word in timed_words):
            raise ValueError("Caption timestamps extend beyond the video duration.")
    else:
        header, timed_words, caption_style, animation, max_chars = "", [], None, None, 0
    pixel_format = "yuv420p" if all(dimension % 2 == 0 for dimension in resolution) else "yuv444p"

    ass_path = export_dir / (uuid.uuid4().hex + ".ass") if options.burn_subtitles else None
    out_path = export_dir / ("dreamer_" + uuid.uuid4().hex + ".mp4")
    if (ass_path and ass_path.parent != export_dir) or out_path.parent != export_dir:
        raise RuntimeError("Generated render paths must remain inside the export directory.")
    log_path = export_dir / (uuid.uuid4().hex + ".log")
    font_dir = None
    try:
        if ass_path:
            with ass_path.open("w", encoding="utf-8-sig", newline="\n") as subtitle_file:
                subtitle_file.write(header)
                for dialogue in _iter_ass_dialogues(
                    timed_words, template, mode, caption_style, words_per_line,
                    max_chars, animation,
                ):
                    subtitle_file.write(dialogue)
                    subtitle_file.write("\n")
        filters = []
        if not legacy_dimensions:
            filters.extend([
                f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
                "setsar=1",
                f"fps={options.frame_rate}",
            ])
        if ass_path:
            font_family = _resolve_font(
                caption_style.font_family, caption_style.language, timed_words,
            )
            font_dir = _stage_font(font_family, caption_style.font_weight, export_dir)
            filters.append(
                f"ass=filename={ass_path.name}:fontsdir={font_dir.name}:shaping=complex"
            )
        preset = "veryfast" if legacy_dimensions else {
            "draft": "veryfast", "standard": "medium", "high": "slow",
        }[options.quality]
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-nostats", "-i", video_path,
            "-map", "0:v:0",
        ]
        if options.preserve_audio:
            cmd += ["-map", "0:a:0?"]
        cmd += [
            "-c:v", encoder, "-preset", preset,
            "-b:v", options.video_bitrate,
            "-maxrate", options.video_bitrate,
            "-bufsize", options.video_bitrate,
            "-pix_fmt", pixel_format,
        ]
        if filters:
            cmd += ["-vf", ",".join(filters)]
        if not legacy_dimensions:
            cmd += ["-r", str(options.frame_rate)]
        if options.preserve_audio:
            cmd += ["-c:a", "aac", "-b:a", options.audio_bitrate]
        else:
            cmd += ["-an"]
        cmd += ["-progress", "pipe:1", "-f", "mp4", str(out_path)]
        with log_path.open("w", encoding="utf-8", errors="replace") as log_file:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=log_file,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(export_dir),
            )
            try:
                return_code = _monitor_ffmpeg(
                    process,
                    duration,
                    progress_callback,
                    settings.render_timeout_seconds,
                )
            except Exception:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                raise
        if return_code:
            log_file_text = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError((log_file_text or "FFmpeg render failed")[-4000:])
        if progress_callback:
            progress_callback(100)
        return str(out_path)
    except Exception:
        out_path.unlink(missing_ok=True)
        raise
    finally:
        if ass_path:
            ass_path.unlink(missing_ok=True)
        log_path.unlink(missing_ok=True)
        if font_dir:
            shutil.rmtree(font_dir, ignore_errors=True)
