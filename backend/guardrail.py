"""Unicode normalization and deterministic guardrail filters for Bilgeİmla."""

import re
import unicodedata
from difflib import SequenceMatcher

TR_TO_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
FOREIGN_SCRIPT_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\u0400-\u04ff\u0600-\u06ff]")

# Basic deterministic rules used only in `mock` engine for local UI testing without GPU.
MOCK_REPLACEMENTS = [
    (r"\bhersey\b", "her şey"),
    (r"\bherşey\b", "her şey"),
    (r"\bbirsey\b", "bir şey"),
    (r"\bbirşey\b", "bir şey"),
    (r"\byanlız\b", "yalnız"),
    (r"\byalnış\b", "yanlış"),
    (r"\bherkez\b", "herkes"),
    (r"\bmalesef\b", "maalesef"),
    (r"\borjinal\b", "orijinal"),
    (r"\bsüpriz\b", "sürpriz"),
    (r"\bhoşgeldin\b", "hoş geldin"),
    (r"\bsağol\b", "sağ ol"),
    (r"\bfarkettim\b", "fark ettim"),
    (r"\bbugun\b", "bugün"),
    (r"\byarin\b", "yarın"),
    (r"\btesekkurler\b", "teşekkürler"),
    (r"\bmerhaba\b", "merhaba"),
    (r"\barkadaslar\b", "arkadaşlar"),
    (r"\bcalisiyorum\b", "çalışıyorum"),
    (r"\bcok\b", "çok"),
    (r"\bguzel\b", "güzel"),
    (r"\bozur\b", "özür"),
    (r"\bodevimi\b", "ödevimi"),
    (r"\byetistiremedim\b", "yetiştiremedim"),
    (r"\bistermisiniz\b", "ister misiniz"),
    (r"\batabilirmiyim\b", "atabilir miyim"),
    (r"\blinkedinde\b", "LinkedIn'de"),
    (r"\b9da\b", "9'da"),
    (r"\bPRı\b", "PR'ı"),
    (r"\bdeployu\b", "deploy'u"),
]


def metin_temizle(metin: str) -> str:
    """Normalize macOS/PDF NFD characters to NFC and strip invisible artifacts."""
    metin = unicodedata.normalize("NFC", metin)
    metin = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", metin)
    metin = metin.replace("\u00a0", " ")
    metin = metin.replace("i\u0307", "i")
    return metin.strip()


def _normalize_skeleton(text: str) -> str:
    s = unicodedata.normalize("NFC", text)
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = s.translate(TR_TO_ASCII)
    return re.sub(r"[^a-z0-9]", "", s)


def koruma_filtresi(orijinal: str, cikti: str) -> tuple[str, bool]:
    """Validate model output against hallucinations, foreign scripts, and word edits.

    Returns (final_text, accepted_flag).
    """
    if not cikti:
        return orijinal, False

    for stop_token in ("###", "\nGirdi:", "\nHatalı:", "\nSoru:", "<|"):
        cikti = cikti.split(stop_token)[0]
    cikti = cikti.strip()

    if "\n" not in orijinal and "\n" in cikti:
        cikti = cikti.splitlines()[0].strip()

    if not cikti or "\ufffd" in cikti or FOREIGN_SCRIPT_RE.search(cikti):
        return orijinal, False

    if len(cikti) < len(orijinal) * 0.70 or len(cikti) > len(orijinal) * 1.40 + 15:
        return orijinal, False

    similarity = SequenceMatcher(
        None, _normalize_skeleton(orijinal), _normalize_skeleton(cikti)
    ).ratio()
    if similarity < 0.85:
        return orijinal, False

    return cikti, True


def mock_duzelt(metin: str) -> str:
    """Lightweight rule-based correction for local UI testing without a GPU."""
    s = metin_temizle(metin)
    for pattern, repl in MOCK_REPLACEMENTS:
        s = re.sub(pattern, repl, s, flags=re.IGNORECASE)

    # Capitalize first character (Turkish-aware)
    if s:
        first = "İ" if s[0] == "i" else ("I" if s[0] == "ı" else s[0].upper())
        s = first + s[1:]

    # Fix spacing around punctuation
    s = re.sub(r"\s+([,.;?!])", r"\1", s)
    s = re.sub(r"([,.;?!])([^\s0-9])", r"\1 \2", s)

    if s and s[-1] not in ".?!":
        s += "?" if re.search(r"\b(mi|mı|mu|mü|misin|mısın|misiniz|miyim)\b", s, re.I) else "."

    return s
