"""Title normalization used for exact / near-exact duplicate detection."""

from __future__ import annotations

import re
import unicodedata

_STOP = {
    "a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "does", "do", "how",
    "why", "what", "have", "has", "can", "you", "your", "it", "its", "works", "work", "working",
    "explained", "explainer", "really", "actually",
}  # fmt: skip


def normalize_title(title: str) -> str:
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    words = [_singular(w) for w in t.split() if w not in _STOP]
    return " ".join(words)


def _singular(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w
