import math
import re
from threading import Lock

from app.config import settings

_MODEL_LOCK = Lock()
_MODEL = None
_MODEL_SETTINGS = None


def _whisper_model():
    global _MODEL, _MODEL_SETTINGS

    model_settings = (
        settings.whisper_model,
        settings.whisper_device,
        settings.whisper_compute_type,
    )
    if _MODEL is not None and _MODEL_SETTINGS == model_settings:
        return _MODEL

    from faster_whisper import WhisperModel

    with _MODEL_LOCK:
        if _MODEL is None or _MODEL_SETTINGS != model_settings:
            _MODEL = WhisperModel(
                model_settings[0],
                device=model_settings[1],
                compute_type=model_settings[2],
            )
            _MODEL_SETTINGS = model_settings
        return _MODEL


def _estimated_words(segments):
    words = []
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        tokens = re.findall(r"\S+", text)
        if not tokens:
            continue

        try:
            start = float(segment["start"])
            end = float(segment["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            continue
        duration = max(0.01, end - start)
        weights = [max(1, len(token)) for token in tokens]
        total_weight = sum(weights)
        cursor = start
        for index, (token, weight) in enumerate(zip(tokens, weights)):
            token_end = end if index == len(tokens) - 1 else (
                cursor + duration * weight / total_weight
            )
            words.append({
                "word": token,
                "start": round(cursor, 3),
                "end": round(max(cursor + 0.001, token_end), 3),
                "estimated": True,
            })
            cursor = token_end
    return words


def _local_words(segment, segment_row):
    raw_words = getattr(segment, "words", None)
    if not raw_words:
        return _estimated_words([segment_row])

    words = []
    for item in raw_words:
        token = str(getattr(item, "word", "") or "").strip()
        start = getattr(item, "start", None)
        end = getattr(item, "end", None)
        if not token or start is None or end is None:
            return _estimated_words([segment_row])
        try:
            start = float(start)
            end = float(end)
        except (TypeError, ValueError):
            return _estimated_words([segment_row])
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            return _estimated_words([segment_row])
        words.append({
            "word": token,
            "start": start,
            "end": end,
            "estimated": False,
        })
    return words or _estimated_words([segment_row])


def _sentence_rows(words):
    rows = []
    current = []
    for word in words:
        current.append(word)
        if re.search(r"[.!?…।॥][\"'’”)\]]*$", word["word"]):
            rows.append({
                "start": current[0]["start"],
                "end": current[-1]["end"],
                "text": " ".join(item["word"] for item in current),
            })
            current = []
    if current:
        rows.append({
            "start": current[0]["start"],
            "end": current[-1]["end"],
            "text": " ".join(item["word"] for item in current),
        })
    return rows


def _attach_speaker_ids(words, segments):
    for word in words:
        candidates = []
        for segment in segments:
            speaker = segment.get("speaker_id")
            if speaker is None:
                continue
            overlap = max(
                0.0,
                min(word["end"], segment["end"]) - max(word["start"], segment["start"]),
            )
            if overlap:
                candidates.append((overlap, speaker))
        if candidates:
            word["speaker_id"] = max(candidates)[1]


def transcribe_local(audio_path, language, speaker_detection=False):
    model = _whisper_model()
    lang = None if not language or language == "auto" else language
    segments, info = model.transcribe(
        audio_path,
        language=lang,
        vad_filter=True,
        word_timestamps=True,
    )

    rows = []
    words = []
    for segment in segments:
        text = segment.text.strip()
        if not text:
            continue
        row = {
            "start": float(segment.start),
            "end": float(segment.end),
            "text": text,
        }
        rows.append(row)
        words.extend(_local_words(segment, row))

    return {
        "language": info.language,
        "segments": rows,
        "words": words,
        "sentences": _sentence_rows(words),
        "word_timing": (
            "none" if not words else
            "estimated" if any(word["estimated"] for word in words) else "actual"
        ),
        "speaker_detection": "unavailable" if speaker_detection else "not_requested",
    }


def transcribe_hosted(audio_path, language, speaker_detection=False):
    if not settings.openai_api_key:
        raise RuntimeError("Set OPENAI_API_KEY or use local transcription.")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    with open(audio_path, "rb") as audio:
        diarization_model = settings.openai_diarization_model
        args = {
            "model": diarization_model if speaker_detection else settings.openai_transcription_model,
            "file": audio,
            "response_format": "diarized_json" if speaker_detection else "verbose_json",
        }
        if not speaker_detection:
            args["timestamp_granularities"] = ["segment", "word"]
        if language and language != "auto":
            args["language"] = language
        result = client.audio.transcriptions.create(**args)

    rows = [
        {
            "start": float(item.start),
            "end": float(item.end),
            "text": item.text.strip(),
            **({"speaker_id": item.speaker_id} if getattr(item, "speaker_id", None) else {}),
        }
        for item in (getattr(result, "segments", None) or [])
        if getattr(item, "text", "").strip()
    ]
    raw_words = getattr(result, "words", None) or []
    words = []
    for item in raw_words:
        token = str(getattr(item, "word", "") or "").strip()
        start = getattr(item, "start", None)
        end = getattr(item, "end", None)
        if token and start is not None and end is not None:
            try:
                start = float(start)
                end = float(end)
            except (TypeError, ValueError):
                continue
        else:
            continue
        if math.isfinite(start) and math.isfinite(end) and start >= 0 and end > start:
            words.append({
                "word": token,
                "start": start,
                "end": end,
                "estimated": False,
            })

    if not rows and getattr(result, "text", "").strip():
        rows = [{"start": 0.0, "end": 1.0, "text": result.text.strip()}]
    if not words:
        words = _estimated_words(rows)
    if speaker_detection:
        _attach_speaker_ids(words, rows)

    return {
        "language": getattr(result, "language", language or "unknown"),
        "segments": rows,
        "words": words,
        "sentences": _sentence_rows(words),
        "word_timing": (
            "none" if not words else
            "estimated" if any(word["estimated"] for word in words) else "actual"
        ),
        "speaker_detection": "actual" if speaker_detection and any(
            word.get("speaker_id") for word in words
        ) else "unavailable" if speaker_detection else "not_requested",
    }


def transcribe(audio_path, language, speaker_detection=False):
    if settings.transcription_provider.lower() == "openai":
        return transcribe_hosted(audio_path, language, speaker_detection)
    return transcribe_local(audio_path, language, speaker_detection)
