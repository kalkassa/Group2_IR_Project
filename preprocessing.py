"""Text preprocessing utilities for academic document similarity screening.

This module implements a fully offline, reproducible preprocessing pipeline:
Unicode normalization, lowercase folding, alphanumeric tokenization, optional
English stop-word removal, optional Porter (1980) stemming, sentence splitting,
token-span tracking (for highlighting matched passages), and heuristic detection
of quotation or inline-citation markers.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# Built-in scikit-learn English stop-word list (318 common function words).
# Using this avoids external downloads (e.g., NLTK corpora) while remaining
# deterministic and well-documented.
DEFAULT_STOP_WORDS: frozenset[str] = frozenset(ENGLISH_STOP_WORDS)

# Common abbreviations that should not trigger sentence splits.
_ABBREVIATIONS = (
    "e.g", "i.e", "et al", "dr", "mr", "mrs", "ms", "prof",
    "fig", "eq", "ref", "sec", "vol", "no", "pp", "vs", "etc",
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_CITATION_RE = re.compile(
    r"(\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.)?,?\s*\d{4}[a-z]?(?:,\s*p{1,2}\.?\s*\d+(?:-\d+)?)?\))"
    r"|(\[\d+(?:\s*[,\-–]\s*\d+)*\])"
)
_QUOTE_RE = re.compile(r'["“][^"”]{12,}["”]')


class PorterStemmer:
    """Pure-Python implementation of the Porter (1980) stemming algorithm.

    Stemming reduces inflected English words to a common stem (e.g.,
    ``retrieving`` / ``retrieval`` / ``retrieved`` -> ``retriev``), improving
    recall across morphological variants without requiring external corpora or
    network access.

    Reference:
        M. F. Porter, "An algorithm for suffix stripping," Program,
        vol. 14, no. 3, pp. 130-137, 1980.
    """

    _VOWELS = frozenset("aeiou")

    def _is_consonant(self, word: str, i: int) -> bool:
        ch = word[i]
        if ch in self._VOWELS:
            return False
        if ch == "y":
            return i == 0 or not self._is_consonant(word, i - 1)
        return True

    def _measure(self, stem: str) -> int:
        """Count consonant-vowel-consonant measure ``m`` in ``[C](VC)^m[V]``."""
        if not stem:
            return 0
        flags = [not self._is_consonant(stem, i) for i in range(len(stem))]
        # Collapse consecutive vowels/consonants into a pattern string.
        pattern: list[str] = []
        for is_vowel in flags:
            sym = "V" if is_vowel else "C"
            if not pattern or pattern[-1] != sym:
                pattern.append(sym)
        return "".join(pattern).count("VC")

    def _contains_vowel(self, stem: str) -> bool:
        return any(not self._is_consonant(stem, i) for i in range(len(stem)))

    def _ends_double_consonant(self, word: str) -> bool:
        return (
            len(word) >= 2
            and word[-1] == word[-2]
            and self._is_consonant(word, len(word) - 1)
        )

    def _ends_cvc(self, word: str) -> bool:
        if len(word) < 3:
            return False
        if not (
            self._is_consonant(word, -1)
            and not self._is_consonant(word, -2)
            and self._is_consonant(word, -3)
        ):
            return False
        return word[-1] not in ("w", "x", "y")

    def _step1a(self, word: str) -> str:
        if word.endswith("sses"):
            return word[:-2]
        if word.endswith("ies"):
            return word[:-2]
        if word.endswith("ss"):
            return word
        if word.endswith("s"):
            return word[:-1]
        return word

    def _step1b(self, word: str) -> str:
        flag = False
        if word.endswith("eed"):
            stem = word[:-3]
            if self._measure(stem) > 0:
                word = stem + "ee"
        elif word.endswith("ed"):
            stem = word[:-2]
            if self._contains_vowel(stem):
                word = stem
                flag = True
        elif word.endswith("ing"):
            stem = word[:-3]
            if self._contains_vowel(stem):
                word = stem
                flag = True

        if flag:
            if word.endswith(("at", "bl", "iz")):
                word += "e"
            elif self._ends_double_consonant(word) and word[-1] not in ("l", "s", "z"):
                word = word[:-1]
            elif self._measure(word) == 1 and self._ends_cvc(word):
                word += "e"
        return word

    def _step1c(self, word: str) -> str:
        if word.endswith("y"):
            stem = word[:-1]
            if self._contains_vowel(stem):
                return stem + "i"
        return word

    def _replace_if_m_gt(
        self,
        word: str,
        rules: tuple[tuple[str, str], ...],
        min_m: int,
    ) -> str:
        for suffix, replacement in rules:
            if word.endswith(suffix):
                stem = word[: -len(suffix)]
                if self._measure(stem) > min_m:
                    return stem + replacement
                return word
        return word

    def _step2(self, word: str) -> str:
        rules = (
            ("ational", "ate"), ("tional", "tion"), ("enci", "ence"),
            ("anci", "ance"), ("izer", "ize"), ("bli", "ble"),
            ("alli", "al"), ("entli", "ent"), ("eli", "e"),
            ("ousli", "ous"), ("ization", "ize"), ("ation", "ate"),
            ("ator", "ate"), ("alism", "al"), ("iveness", "ive"),
            ("fulness", "ful"), ("ousness", "ous"), ("aliti", "al"),
            ("iviti", "ive"), ("biliti", "ble"), ("logi", "log"),
        )
        return self._replace_if_m_gt(word, rules, 0)

    def _step3(self, word: str) -> str:
        rules = (
            ("icate", "ic"), ("ative", ""), ("alize", "al"),
            ("iciti", "ic"), ("ical", "ic"), ("ful", ""), ("ness", ""),
        )
        return self._replace_if_m_gt(word, rules, 0)

    def _step4(self, word: str) -> str:
        suffixes = (
            "al", "ance", "ence", "er", "ic", "able", "ible", "ant",
            "ement", "ment", "ent", "ion", "ou", "ism", "ate", "iti",
            "ous", "ive", "ize",
        )
        for suffix in suffixes:
            if word.endswith(suffix):
                stem = word[: -len(suffix)]
                if suffix == "ion":
                    if self._measure(stem) > 1 and stem.endswith(("s", "t")):
                        return stem
                elif self._measure(stem) > 1:
                    return stem
                return word
        return word

    def _step5a(self, word: str) -> str:
        if word.endswith("e"):
            stem = word[:-1]
            m = self._measure(stem)
            if m > 1 or (m == 1 and not self._ends_cvc(stem)):
                return stem
        return word

    def _step5b(self, word: str) -> str:
        if (
            self._measure(word) > 1
            and self._ends_double_consonant(word)
            and word.endswith("l")
        ):
            return word[:-1]
        return word

    def stem(self, word: str) -> str:
        """Stem a single lowercase token."""
        if len(word) <= 2 or word.isdigit():
            return word
        w = word.lower()
        w = self._step1a(w)
        w = self._step1b(w)
        w = self._step1c(w)
        w = self._step2(w)
        w = self._step3(w)
        w = self._step4(w)
        w = self._step5a(w)
        w = self._step5b(w)
        return w


_STEMMER = PorterStemmer()


def normalize_text(text: str, *, lowercase: bool = True) -> str:
    """Apply Unicode normalization, smart-punctuation cleanup, and spacing collapse."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    # Harmonize typographic quotes and dashes commonly found in PDF/DOCX files.
    cleaned = (
        cleaned.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2013", "-")
        .replace("\u2014", " ")
        .replace("\u00a0", " ")
        .replace("\u00ad", "")  # soft hyphen
    )
    if lowercase:
        cleaned = cleaned.lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def tokenize(text: str, *, lowercase: bool = True) -> list[str]:
    """Extract alphanumeric tokens from text."""
    return _TOKEN_RE.findall(normalize_text(text, lowercase=lowercase))


def tokenize_with_spans(text: str) -> list[tuple[str, int, int]]:
    """Return ``(lowercase_token, start, end)`` tuples referencing original ``text``."""
    return [
        (match.group(0).lower(), match.start(), match.end())
        for match in _TOKEN_RE.finditer(text)
    ]


def remove_stop_words(
    tokens: Iterable[str],
    stop_words: frozenset[str] | None = None,
) -> list[str]:
    """Filter common English stop words from a token sequence."""
    sw = DEFAULT_STOP_WORDS if stop_words is None else stop_words
    return [token for token in tokens if token.lower() not in sw]


def stem_tokens(tokens: Iterable[str]) -> list[str]:
    """Apply Porter stemming to each token in a sequence."""
    return [_STEMMER.stem(token) for token in tokens]


def stem_word(token: str) -> str:
    """Apply Porter stemming to a single token."""
    return _STEMMER.stem(token)


def preprocess_tokens(
    text: str,
    *,
    lowercase: bool = True,
    remove_stopwords: bool = True,
    use_stemming: bool = True,
    min_token_length: int = 2,
) -> list[str]:
    """Run the full token-level preprocessing pipeline."""
    tokens = tokenize(text, lowercase=lowercase)
    if min_token_length > 1:
        tokens = [t for t in tokens if len(t) >= min_token_length]
    if remove_stopwords:
        tokens = remove_stop_words(tokens)
    if use_stemming:
        tokens = stem_tokens(tokens)
    return tokens


def preprocess_text(
    text: str,
    *,
    lowercase: bool = True,
    remove_stopwords: bool = True,
    use_stemming: bool = True,
    min_token_length: int = 2,
) -> str:
    """Return preprocessed text as a whitespace-joined string for TF-IDF vectorization."""
    return " ".join(
        preprocess_tokens(
            text,
            lowercase=lowercase,
            remove_stopwords=remove_stopwords,
            use_stemming=use_stemming,
            min_token_length=min_token_length,
        )
    )


def split_sentences(text: str) -> list[str]:
    """Split text into sentences while avoiding common academic abbreviations."""
    if not text or not text.strip():
        return []
    raw_parts = _SENTENCE_SPLIT_RE.split(text.strip())
    merged: list[str] = []
    for part in raw_parts:
        chunk = part.strip()
        if not chunk:
            continue
        if merged:
            prev_lower = merged[-1].lower().rstrip()
            if any(prev_lower.endswith(f"{abbr}.") for abbr in _ABBREVIATIONS):
                merged[-1] = f"{merged[-1]} {chunk}"
                continue
        merged.append(chunk)
    return merged


def has_quote_or_citation(text: str) -> bool:
    """Detect direct quotation marks or inline academic citations as a review note.

    Note: This is strictly an informational aid for human reviewers; it never
    excludes passages automatically, because improperly cited or unattributed
    quotes still require instructor judgment.
    """
    if not text:
        return False
    return bool(_QUOTE_RE.search(text) or _CITATION_RE.search(text))
