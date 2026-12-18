"""Deterministic text normalization for product data.

Three representations are always kept separately:

``original``
    The exact input string, unchanged.
``display``
    Readable text: NFKC, whitespace and punctuation cleanup, case and accents
    preserved.
``match_key``
    A comparison/search key: casefolded, accent-folded and tokenized.

A match key is a candidate-search aid, **never proof of product identity**:
distinct products can share one. Locale-dependent operations and external
services are deliberately not used.

The rules here are deterministic and rule-based. A ``NORMALIZER_VERSION``
constant will be introduced together with A2.6 persistence, so stored values can
be traced back to the rules that produced them.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

__all__ = [
    "NOISE_WORDS",
    "NormalizedText",
    "normalize_display",
    "normalize_match_key",
    "tokenize_match_key",
]

# Zero-width formatting characters that carry no product meaning.
ZERO_WIDTH_CHARACTERS = ("\u200b", "\u200c", "\u200d", "\u2060", "\ufeff")

# French and English retail noise. Removed from match keys only, never from
# display text. Words that can change a model or brand name (plus, pro, max,
# ultra, new as in "New Balance") are intentionally absent.
NOISE_WORDS = frozenset(
    {
        "neuf",
        "neuve",
        "occasion",
        "promo",
        "promotion",
        "livraison",
        "gratuite",
        "gratuit",
        "solde",
        "soldes",
        "refurbished",
        "refurb",
        "sealed",
    }
)

# Letters that Unicode NFD does not decompose into ASCII equivalents.
_LIGATURES = {
    "æ": "ae",
    "œ": "oe",
    "ø": "o",
    "ł": "l",
    "đ": "d",
}

# A number (optionally decimal) or a run of letters. Everything else is a
# separator, which drops punctuation and symbols without losing Unicode text.
_TOKEN_PATTERN = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+", re.UNICODE)


def _require_text(text: object) -> str:
    if not isinstance(text, str):
        raise TypeError(f"text must be a string, got {type(text).__name__}")
    return text


def normalize_display(text: str) -> str:
    """Return readable text with NFKC and whitespace/punctuation cleanup.

    Case, accents and meaningful symbols (``+``, ``#``, ``&``, ``/``, ``%``,
    quotes) are preserved. Spaces before commas/semicolons are removed and one
    space is added after them when followed by a non-digit, so French decimals
    such as ``6,7`` stay intact.
    """
    value = _require_text(text)

    value = unicodedata.normalize("NFKC", value)
    value = value.replace("\u00a0", " ").replace("\u202f", " ")

    for character in ZERO_WIDTH_CHARACTERS:
        value = value.replace(character, "")

    value = re.sub(r"[\r\n\t]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    value = re.sub(r"\s+([,;])", r"\1", value)
    value = re.sub(r"([,;])(?=[^\s\d])", r"\1 ", value)

    return value


def tokenize_match_key(text: str) -> tuple[str, ...]:
    """Return the ordered, noise-filtered tokens of a text's match key."""
    value = _require_text(text)

    value = normalize_display(value).casefold()
    value = unicodedata.normalize("NFD", value)
    value = "".join(
        character for character in value if not unicodedata.combining(character)
    )
    value = "".join(_LIGATURES.get(character, character) for character in value)

    # "+" is meaningful ("iPhone 15+" is the Plus model), so it becomes a word
    # instead of being dropped as punctuation.
    value = value.replace("+", " plus ")

    # French decimal comma. Thousands separators are intentionally not
    # distinguished; a match key is only a candidate generator.
    value = re.sub(r"(?<=\d),(?=\d)", ".", value)

    tokens = _TOKEN_PATTERN.findall(value)
    return tuple(token for token in tokens if token not in NOISE_WORDS)


def normalize_match_key(text: str) -> str:
    """Return a deterministic, accent-folded comparison key.

    Letter/digit runs are split (``S25`` and ``S 25`` both become ``s 25``),
    but decimal numbers stay whole (``6.7`` never becomes ``6 7`` or ``67``).
    """
    return " ".join(tokenize_match_key(text))


@dataclass(frozen=True, slots=True)
class NormalizedText:
    """Original, display and match-key forms of one source string."""

    original: str
    display: str = field(init=False)
    match_key: str = field(init=False)

    def __post_init__(self) -> None:
        original = _require_text(self.original)
        object.__setattr__(self, "original", original)
        object.__setattr__(self, "display", normalize_display(original))
        object.__setattr__(self, "match_key", normalize_match_key(original))

    def __str__(self) -> str:
        return self.display
