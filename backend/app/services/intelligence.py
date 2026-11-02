import json
import re
from collections import Counter

from app.config import settings

EMOTION_COLORS = {
    "question": ["55EFFF", "FFFFFF", "FFE35B"],
    "excitement": ["FF63D8", "FFE35B", "55EFFF"],
    "emphasis": ["FFE35B", "FF824D", "FFFFFF"],
    "calm": ["B8D7FF", "FFFFFF", "A8E6CF"],
    "energetic": ["55EFFF", "FF55D6", "55FF88"],
}
EMOJI_CUES = {
    "love": ("love", "heart", "प्यार", "प्रेम"),
    "fire": ("fire", "amazing", "incredible", "शानदार", "जबरदस्त"),
    "celebrate": ("congratulations", "win", "won", "जीत", "बधाई"),
    "idea": ("idea", "think", "सोच", "विचार"),
    "question": ("?", "क्यों", "कैसे", "क्या"),
}
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "he", "her", "him", "his", "i", "in", "is", "it", "me", "my", "of",
    "on", "or", "our", "she", "so", "the", "their", "them", "they", "this",
    "to", "us", "was", "we", "were", "what", "when", "where", "who", "why",
    "with", "you", "your", "है", "हैं", "का", "की", "के", "को", "में", "और",
    "यह", "वह", "तो", "से", "पर", "एक", "कि", "भी",
}
IMPACT_WORDS = {
    "amazing", "best", "breakthrough", "dangerous", "discover", "dream",
    "easy", "exclusive", "finally", "free", "important", "incredible",
    "never", "now", "powerful", "secret", "surprising", "ultimate", "win",
    "अद्भुत", "खास", "खतरनाक", "जीत", "जबरदस्त", "महत्वपूर्ण", "शानदार",
}


def _token_key(value):
    return re.sub(r"[^\w]+", "", value, flags=re.UNICODE).casefold()


def _sentences(words):
    sentences = []
    current = []
    for word in words:
        current.append(word)
        if re.search(r"[.!?…।॥][\"'’”)\]]*$", word):
            sentences.append(" ".join(current))
            current = []
    if current:
        sentences.append(" ".join(current))
    return sentences


def _local_suggestions(words, language):
    source_text = " ".join(word.strip() for word in words if word.strip())
    sentences = _sentences([word.strip() for word in words if word.strip()])
    if not source_text:
        raise ValueError("Transcript contains no caption text.")

    tone = []
    if "?" in source_text or "？" in source_text or re.search(
        r"क्यों|कैसे|क्या", source_text
    ):
        tone.append("question")
    if re.search(r"[!！]{1,}", source_text) or re.search(
        r"\b(wow|amazing|incredible|awesome|अद्भुत|शानदार|जबरदस्त)\b",
        source_text, re.IGNORECASE,
    ):
        tone.append("excitement")
    if re.search(r"\b[A-Z0-9]{2,}\b", source_text) or re.search(r"[?!！?]{2,}", source_text):
        tone.append("emphasis")
    if not tone:
        tone.append("calm")
    if "excitement" in tone or "emphasis" in tone:
        tone.append("energetic")

    tokens = re.findall(r"[\w'-]+", source_text, flags=re.UNICODE)
    important = []
    for token in tokens:
        key = _token_key(token)
        shouting = token.isascii() and token.isupper() and any(char.isalpha() for char in token)
        if key and (key in IMPACT_WORDS or shouting and len(token) > 2):
            if token not in important:
                important.append(token)
        if len(important) >= 8:
            break
    if not important:
        candidates = [
            token for token in tokens
            if len(_token_key(token)) > 3 and _token_key(token) not in STOP_WORDS
        ]
        counts = Counter(_token_key(token) for token in candidates)
        for token in candidates:
            if counts[_token_key(token)] == 1 and token not in important:
                important.append(token)
            if len(important) == 5:
                break

    emoji = []
    lower_text = source_text.casefold()
    for glyph, cues in EMOJI_CUES.items():
        if any(cue in lower_text for cue in cues):
            emoji.append({"love": "❤️", "fire": "🔥", "celebrate": "🎉", "idea": "💡", "question": "🤔"}[glyph])

    template = "creator-bold"
    if "question" in tone:
        template = "karaoke-rainbow"
    elif "excitement" in tone or "energetic" in tone:
        template = "social-viral"
    elif "calm" in tone:
        template = "minimal-clean"
    colors = EMOTION_COLORS.get("energetic" if "energetic" in tone else tone[0], EMOTION_COLORS["calm"])
    excerpt = sentences[0] if sentences else source_text
    hashtags = []
    for token in tokens:
        key = _token_key(token)
        if not key or key in STOP_WORDS or len(key) < 3:
            continue
        tag = "#" + re.sub(r"[^\w]", "", token, flags=re.UNICODE)
        if tag.casefold() not in {item.casefold() for item in hashtags}:
            hashtags.append(tag)
        if len(hashtags) == 5:
            break

    return {
        "provider": "local",
        "source_text": source_text,
        "sentences": sentences,
        "important_words": important,
        "tone": tone,
        "template": template,
        "colors": colors,
        "emojis": emoji,
        "short_caption": excerpt,
        "title": excerpt,
        "description": source_text,
        "hashtags": hashtags,
        "meaning_preserved": True,
    }


def _openai_suggestions(words, language, fallback):
    from openai import OpenAI

    transcript = fallback["source_text"]
    client = OpenAI(api_key=settings.openai_api_key, timeout=30.0, max_retries=1)
    response = client.chat.completions.create(
        model=settings.openai_caption_model,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Analyze this transcript without rewriting or correcting it. "
                    "Return JSON with important_words (exact tokens from the transcript), "
                    "tone (question, excitement, emphasis, calm, energetic), a template "
                    "from rainbow-pop, neon-glow, creator-bold, cinematic-gradient, "
                    "karaoke-rainbow, minimal-clean, gaming-style, podcast, motivational, "
                    "social-viral; colors (2-8 hex RGB values); emojis; and exact "
                    "contiguous source quotes for short_caption, title and description. "
                    "Never paraphrase a quote or add factual claims. Use empty strings "
                    "when no suitable exact quote exists."
                ),
            },
            {
                "role": "user",
                "content": json.dumps({"language": language, "transcript": transcript}, ensure_ascii=False),
            },
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("Caption intelligence returned an empty response.")
    suggestion = json.loads(content)
    allowed_quotes = set(fallback["sentences"] + [transcript])
    for key in ("short_caption", "title", "description"):
        value = suggestion.get(key, "")
        if not isinstance(value, str) or value not in allowed_quotes:
            suggestion[key] = fallback[key]
    transcript_tokens = {_token_key(word) for word in words}
    important = []
    for token in suggestion.get("important_words", []):
        if isinstance(token, str) and _token_key(token) in transcript_tokens and token not in important:
            important.append(token)
    template_ids = {
        "rainbow-pop", "neon-glow", "creator-bold", "cinematic-gradient",
        "karaoke-rainbow", "minimal-clean", "gaming-style", "podcast",
        "motivational", "social-viral",
    }
    suggested_colors = suggestion.get("colors", [])
    if not isinstance(suggested_colors, list):
        suggested_colors = []
    colors = [
        color.upper().removeprefix("#")
        for color in suggested_colors
        if isinstance(color, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", color)
    ][:8]
    tones = {"question", "excitement", "emphasis", "calm", "energetic"}
    suggested_tones = suggestion.get("tone", [])
    if not isinstance(suggested_tones, list):
        suggested_tones = []
    suggested_emojis = suggestion.get("emojis", [])
    if not isinstance(suggested_emojis, list):
        suggested_emojis = []
    return {
        **fallback,
        "provider": "openai",
        "important_words": important or fallback["important_words"],
        "tone": [item for item in suggested_tones if item in tones] or fallback["tone"],
        "template": suggestion.get("template") if suggestion.get("template") in template_ids else fallback["template"],
        "colors": colors if len(colors) >= 2 else fallback["colors"],
        "emojis": [item for item in suggested_emojis if isinstance(item, str) and len(item) <= 8][:5],
        "short_caption": suggestion.get("short_caption") or fallback["short_caption"],
        "title": suggestion.get("title") or fallback["title"],
        "description": suggestion.get("description") or fallback["description"],
        "meaning_preserved": True,
    }


def suggest_captions(words, language="auto", use_ai=False):
    source_words = [str(word.get("word", "")).strip() for word in words if str(word.get("word", "")).strip()]
    fallback = _local_suggestions(source_words, language)
    if use_ai and settings.openai_api_key:
        return _openai_suggestions(source_words, language, fallback)
    return fallback
