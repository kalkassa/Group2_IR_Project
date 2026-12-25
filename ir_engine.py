"""Core Information Retrieval engine for document similarity screening.

Provides:
- Text extraction from TXT, PDF (selectable text), and DOCX (paragraphs + tables).
- Configurable TF-IDF vectorization and pairwise cosine similarity.
- Baseline token-set Jaccard similarity for comparative evaluation.
- Passage-level overlap analysis using sentence-level or sliding-window n-grams,
  returning character spans for exact match highlighting.
- Structured corpus analysis and Markdown screening report generation.

Important: Similarity scores indicate potential lexical overlap only and never
establish academic misconduct or plagiarism. All flagged pairs require human review.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import time
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from preprocessing import (
    has_quote_or_citation,
    normalize_text,
    preprocess_text,
    preprocess_tokens,
    split_sentences,
    stem_word,
    tokenize_with_spans,
)

SUPPORTED_EXTENSIONS = frozenset({".txt", ".pdf", ".docx"})


@dataclass
class PreprocessingConfig:
    """Configuration for document vectorization and passage-level matching."""

    remove_stopwords: bool = True
    use_stemming: bool = True
    ngram_min: int = 1
    ngram_max: int = 2
    sublinear_tf: bool = True
    max_features: int = 50000
    passage_mode: str = "sentence"  # "sentence" or "window"
    passage_ngram: int = 5
    min_jaccard: float = 0.35
    min_sentence_tokens: int = 6
    window_size: int = 25
    window_step: int = 10
    use_stemmed_passages: bool = False
    flag_quotations: bool = True

    def validate(self) -> None:
        """Validate parameter ranges and raise clear errors on invalid values."""
        if self.ngram_min < 1 or self.ngram_max < self.ngram_min:
            raise ValueError("Invalid TF-IDF n-gram range.")
        if self.passage_mode not in {"sentence", "window"}:
            raise ValueError("passage_mode must be 'sentence' or 'window'.")
        if self.passage_ngram < 1:
            raise ValueError("passage_ngram must be at least 1.")
        if not 0.0 <= self.min_jaccard <= 1.0:
            raise ValueError("min_jaccard must be between 0.0 and 1.0.")
        if self.window_size < self.passage_ngram or self.window_step < 1:
            raise ValueError("Invalid sliding-window parameters.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_text(path: str | Path) -> str:
    """Extract plain text from a TXT, PDF, or DOCX document.

    Raises:
        FileNotFoundError: If the path does not exist.
        ValueError: If the file format is unsupported or the file cannot be read.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Document not found: {file_path}")

    ext = file_path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported document format '{ext or 'none'}'. "
            "Supported formats: TXT, PDF, DOCX."
        )

    if ext == ".txt":
        raw = file_path.read_bytes()
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="ignore")

    if ext == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(str(file_path))
            if reader.is_encrypted:
                raise ValueError(
                    f"PDF '{file_path.name}' is encrypted and cannot be read."
                )
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            return "\n\n".join(p for p in pages if p)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Failed to read PDF '{file_path.name}': {exc}") from exc

    # DOCX extraction includes both body paragraphs and table cell text.
    from docx import Document

    try:
        doc = Document(str(file_path))
        chunks: list[str] = []
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                chunks.append(paragraph.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_text = " ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    chunks.append(row_text)
        return "\n".join(chunks)
    except Exception as exc:
        raise ValueError(f"Failed to read DOCX '{file_path.name}': {exc}") from exc


def normalize(text: str) -> str:
    """Backward-compatible wrapper for text normalization."""
    return normalize_text(text)


def tokenize(text: str) -> list[str]:
    """Backward-compatible wrapper for alphanumeric tokenization."""
    return [tok for tok, _, _ in tokenize_with_spans(normalize_text(text))]


def make_ngrams(tokens: list[str], n: int = 5) -> set[tuple[str, ...]]:
    """Build the set of contiguous word n-grams from a token sequence."""
    if n < 1 or len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def jaccard_similarity(set_a: set[Any], set_b: set[Any]) -> float:
    """Compute Jaccard similarity ``|A ∩ B| / |A ∪ B|`` safely."""
    union = len(set_a | set_b)
    if union == 0:
        return 0.0
    return len(set_a & set_b) / union


def containment_score(set_a: set[Any], set_b: set[Any]) -> float:
    """Compute containment ``|A ∩ B| / min(|A|, |B|)`` safely."""
    denom = min(len(set_a), len(set_b))
    if denom == 0:
        return 0.0
    return len(set_a & set_b) / denom


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not spans:
        return []
    ordered = sorted(spans)
    merged: list[tuple[int, int]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + 1:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _build_units(
    text: str,
    *,
    mode: str,
    min_tokens: int,
    window_size: int,
    window_step: int,
    n: int,
) -> list[tuple[str, list[tuple[str, int, int]]]]:
    """Partition text into comparison units with original character offsets."""
    units: list[tuple[str, list[tuple[str, int, int]]]] = []
    if mode == "sentence":
        for sent in split_sentences(text):
            toks = tokenize_with_spans(sent)
            if len(toks) >= max(min_tokens, n):
                units.append((sent, toks))
        return units

    # Sliding-window mode spans across sentence boundaries.
    all_toks = tokenize_with_spans(text)
    if not all_toks:
        return []
    if len(all_toks) <= window_size:
        if len(all_toks) >= n:
            snippet = text[all_toks[0][1] : all_toks[-1][2]]
            units.append((snippet, all_toks))
        return units

    for start in range(0, len(all_toks), window_step):
        chunk = all_toks[start : start + window_size]
        if len(chunk) < max(min_tokens, n):
            break
        snippet = text[chunk[0][1] : chunk[-1][2]]
        units.append((snippet, chunk))
        if start + window_size >= len(all_toks):
            break
    return units


def find_matching_spans(
    token_spans: list[tuple[str, int, int]],
    shared_ngrams: set[tuple[str, ...]],
    n: int,
    *,
    use_stemming: bool = False,
) -> list[tuple[int, int]]:
    """Return merged character spans covering all tokens inside shared n-grams."""
    if not shared_ngrams or len(token_spans) < n:
        return []
    tokens = [
        stem_word(tok) if use_stemming else tok
        for tok, _, _ in token_spans
    ]
    spans: list[tuple[int, int]] = []
    for i in range(len(tokens) - n + 1):
        if tuple(tokens[i : i + n]) in shared_ngrams:
            spans.append((token_spans[i][1], token_spans[i + n - 1][2]))
    return _merge_spans(spans)


def build_highlighted_segments(
    text: str,
    spans: list[tuple[int, int]],
) -> list[dict[str, Any]]:
    """Split text into ordered plain and matched segments for safe UI rendering."""
    if not spans:
        return [{"text": text, "matched": False}]
    merged = _merge_spans(spans)
    segments: list[dict[str, Any]] = []
    cursor = 0
    for start, end in merged:
        start = max(cursor, min(start, len(text)))
        end = max(start, min(end, len(text)))
        if start > cursor:
            segments.append({"text": text[cursor:start], "matched": False})
        if end > start:
            segments.append({"text": text[start:end], "matched": True})
        cursor = end
    if cursor < len(text):
        segments.append({"text": text[cursor:], "matched": False})
    return segments


def _escape_markdown(text: str) -> str:
    """Escape characters that would break Streamlit inline colored markdown."""
    for ch in ("\\", "[", "]", "`", "*", "_", "$", "~"):
        text = text.replace(ch, f"\\{ch}")
    return text


def format_highlighted_markdown(
    text: str,
    spans: list[tuple[int, int]],
    *,
    color: str = "orange",
) -> str:
    """Render matched spans using native Streamlit colored-background Markdown."""
    parts: list[str] = []
    for seg in build_highlighted_segments(text, spans):
        safe = _escape_markdown(seg["text"])
        if seg["matched"] and safe.strip():
            parts.append(f":{color}-background[{safe}]")
        else:
            parts.append(safe)
    return "".join(parts)


def passage_matches(
    text_a: str,
    text_b: str,
    n: int = 5,
    min_jaccard: float = 0.35,
    *,
    mode: str = "sentence",
    min_tokens: int = 6,
    window_size: int = 25,
    window_step: int = 10,
    use_stemming: bool = False,
    flag_quotations: bool = True,
    max_matches: int = 25,
) -> list[dict[str, Any]]:
    """Locate overlapping passages between two documents with character spans."""
    units_a = _build_units(
        text_a,
        mode=mode,
        min_tokens=min_tokens,
        window_size=window_size,
        window_step=window_step,
        n=n,
    )
    units_b = _build_units(
        text_b,
        mode=mode,
        min_tokens=min_tokens,
        window_size=window_size,
        window_step=window_step,
        n=n,
    )

    if not units_a or not units_b:
        return []

    grams_list_b: list[set[tuple[str, ...]]] = []
    for _, toks_b in units_b:
        norm_b = [stem_word(t) if use_stemming else t for t, _, _ in toks_b]
        grams_list_b.append(make_ngrams(norm_b, n))

    matches: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for sent_a, toks_a in units_a:
        norm_a = [stem_word(t) if use_stemming else t for t, _, _ in toks_a]
        grams_a = make_ngrams(norm_a, n)
        if not grams_a:
            continue

        for (sent_b, toks_b), grams_b in zip(units_b, grams_list_b):
            if not grams_b:
                continue
            shared = grams_a & grams_b
            if not shared:
                continue
            jacc = len(shared) / len(grams_a | grams_b)
            cont = len(shared) / min(len(grams_a), len(grams_b))
            if jacc < min_jaccard:
                continue

            dedup_key = (normalize_text(sent_a), normalize_text(sent_b))
            if dedup_key in seen_pairs:
                continue
            seen_pairs.add(dedup_key)

            spans_a = find_matching_spans(toks_a, shared, n, use_stemming=use_stemming)
            spans_b = find_matching_spans(toks_b, shared, n, use_stemming=use_stemming)
            quote_note = flag_quotations and (
                has_quote_or_citation(sent_a) or has_quote_or_citation(sent_b)
            )
            preview = [" ".join(g) for g in sorted(shared)[:3]]

            matches.append(
                {
                    "sentence_a": sent_a,
                    "sentence_b": sent_b,
                    "overlap": round(jacc, 4),
                    "containment": round(cont, 4),
                    "shared_ngram_count": len(shared),
                    "spans_a": spans_a,
                    "spans_b": spans_b,
                    "has_quote_or_citation": quote_note,
                    "shared_ngrams_preview": preview,
                }
            )

    matches.sort(key=lambda item: (item["overlap"], item["containment"]), reverse=True)
    return matches[:max_matches]


def classify_overlap(score: float, threshold: float) -> str:
    """Assign a human-review screening label (never a misconduct verdict)."""
    if score >= max(0.75, threshold):
        return "High overlap — priority review"
    if score >= threshold:
        return "Moderate overlap — review recommended"
    if score >= threshold * 0.6 and score >= 0.15:
        return "Low-moderate overlap — optional check"
    return "Low overlap"


def compute_tfidf_matrix(
    documents: dict[str, str],
    config: PreprocessingConfig | None = None,
) -> tuple[list[str], np.ndarray, dict[str, Any]]:
    """Preprocess documents, build TF-IDF vectors, and compute cosine similarity."""
    cfg = PreprocessingConfig() if config is None else config
    cfg.validate()

    names = list(documents.keys())
    if len(names) < 2:
        raise ValueError("At least two documents are required for comparison.")

    processed_docs: list[str] = []
    doc_stats: list[dict[str, Any]] = []
    warnings: list[str] = []

    for name in names:
        raw_text = documents[name] or ""
        raw_tokens = tokenize_with_spans(raw_text)
        proc_tokens = preprocess_tokens(
            raw_text,
            lowercase=True,
            remove_stopwords=cfg.remove_stopwords,
            use_stemming=cfg.use_stemming,
            min_token_length=2,
        )
        processed_docs.append(" ".join(proc_tokens))
        doc_stats.append(
            {
                "document": name,
                "characters": len(raw_text),
                "raw_tokens": len(raw_tokens),
                "processed_tokens": len(proc_tokens),
                "unique_terms": len(set(proc_tokens)),
                "sentences": len(split_sentences(raw_text)),
            }
        )
        if not raw_text.strip():
            warnings.append(
                f"'{name}' contains no extractable text (empty or image-only document)."
            )
        elif not proc_tokens:
            warnings.append(
                f"'{name}' has no tokens left after preprocessing."
            )

    if not any(text.strip() for text in processed_docs):
        raise ValueError(
            "All documents are empty after text extraction and preprocessing."
        )

    vectorizer = TfidfVectorizer(
        lowercase=False,  # handled in preprocessing.py
        stop_words=None,  # handled in preprocessing.py to avoid stem mismatches
        token_pattern=r"(?u)\b[A-Za-z0-9]+\b",
        ngram_range=(cfg.ngram_min, cfg.ngram_max),
        max_features=cfg.max_features,
        sublinear_tf=cfg.sublinear_tf,
    )

    tfidf_matrix = vectorizer.fit_transform(processed_docs)
    sim_matrix = cosine_similarity(tfidf_matrix)
    # Clip floating-point drift (e.g., 1.0000000000000002 -> 1.0).
    sim_matrix = np.clip(sim_matrix, 0.0, 1.0)
    np.fill_diagonal(sim_matrix, 1.0)

    metadata = {
        "vocabulary_size": int(len(vectorizer.vocabulary_)),
        "feature_shape": list(tfidf_matrix.shape),
        "doc_stats": doc_stats,
        "warnings": warnings,
        "processed_token_sets": [set(doc.split()) for doc in processed_docs],
        "processed_texts": processed_docs,
    }
    return names, sim_matrix, metadata


def analyze_corpus(
    documents: dict[str, str],
    threshold: float = 0.30,
    config: PreprocessingConfig | None = None,
) -> dict[str, Any]:
    """Run full document- and passage-level similarity screening on a corpus."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be between 0.0 and 1.0.")

    cfg = PreprocessingConfig() if config is None else config
    start_time = time.perf_counter()

    names, sim_matrix, meta = compute_tfidf_matrix(documents, cfg)
    token_sets: list[set[str]] = meta.pop("processed_token_sets")
    meta.pop("processed_texts")

    pairs: list[dict[str, Any]] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            score = float(sim_matrix[i, j])
            baseline_jacc = jaccard_similarity(token_sets[i], token_sets[j])
            passages = passage_matches(
                documents[names[i]],
                documents[names[j]],
                n=cfg.passage_ngram,
                min_jaccard=cfg.min_jaccard,
                mode=cfg.passage_mode,
                min_tokens=cfg.min_sentence_tokens,
                window_size=cfg.window_size,
                window_step=cfg.window_step,
                use_stemming=cfg.use_stemmed_passages,
                flag_quotations=cfg.flag_quotations,
            )
            quoted_count = sum(1 for p in passages if p["has_quote_or_citation"])
            pairs.append(
                {
                    "document_a": names[i],
                    "document_b": names[j],
                    "similarity": round(score, 4),
                    "jaccard_baseline": round(baseline_jacc, 4),
                    "above_threshold": score >= threshold,
                    "overlap_level": classify_overlap(score, threshold),
                    "passage_match_count": len(passages),
                    "max_passage_overlap": passages[0]["overlap"] if passages else 0.0,
                    "quoted_passage_count": quoted_count,
                    "passages": passages,
                }
            )

    pairs.sort(key=lambda item: (item["similarity"], item["max_passage_overlap"]), reverse=True)
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    scores_only = [p["similarity"] for p in pairs]
    flagged_count = sum(1 for p in pairs if p["above_threshold"])

    return {
        "names": names,
        "matrix": sim_matrix.round(4).tolist(),
        "pairs": pairs,
        "threshold": round(float(threshold), 4),
        "config": cfg.to_dict(),
        "stats": {
            "document_count": len(names),
            "pair_count": len(pairs),
            "flagged_pairs": flagged_count,
            "max_similarity": max(scores_only) if scores_only else 0.0,
            "mean_similarity": round(float(np.mean(scores_only)), 4) if scores_only else 0.0,
            "vocabulary_size": meta["vocabulary_size"],
            "elapsed_ms": round(elapsed_ms, 2),
            "warnings": meta["warnings"],
            "doc_stats": meta["doc_stats"],
        },
    }


def compare_documents(
    documents: dict[str, str],
    threshold: float = 0.30,
    config: PreprocessingConfig | None = None,
) -> list[dict[str, Any]]:
    """Backward-compatible helper returning ranked pairwise comparison dicts."""
    if len(documents) < 2:
        return []
    return analyze_corpus(documents, threshold=threshold, config=config)["pairs"]


def format_screening_markdown(analysis: dict[str, Any]) -> str:
    """Create a human-readable Markdown screening report for download."""
    stats = analysis["stats"]
    cfg = analysis["config"]
    lines = [
        "# Document Similarity Screening Report",
        "",
        "> **Responsible-use notice:** Similarity scores indicate *potential lexical overlap* only. "
        "They do not prove plagiarism, intent, or misconduct. All flagged document pairs require human review.",
        "",
        "## Summary",
        f"- Documents analyzed: **{stats['document_count']}**",
        f"- Document pairs evaluated: **{stats['pair_count']}**",
        f"- Pairs at or above threshold ({analysis['threshold']:.2f}): **{stats['flagged_pairs']}**",
        f"- Highest cosine similarity: **{stats['max_similarity']:.4f}**",
        f"- Mean cosine similarity: **{stats['mean_similarity']:.4f}**",
        f"- Vocabulary size: **{stats['vocabulary_size']}**",
        f"- Processing time: **{stats['elapsed_ms']:.2f} ms**",
        "",
        "## Configuration",
        f"- Stop-word removal: `{cfg['remove_stopwords']}`",
        f"- Porter stemming: `{cfg['use_stemming']}`",
        f"- TF-IDF n-gram range: `({cfg['ngram_min']}, {cfg['ngram_max']})`",
        f"- Sublinear TF scaling: `{cfg['sublinear_tf']}`",
        f"- Passage matching: `{cfg['passage_mode']}` ({cfg['passage_ngram']}-grams, min Jaccard `{cfg['min_jaccard']}`)",
        "",
        "## Ranked Document Pairs",
        "",
        "| Rank | Document A | Document B | Cosine Similarity | Jaccard Baseline | Matched Passages | Screening Status |",
        "| ---: | --- | --- | ---: | ---: | ---: | --- |",
    ]

    for idx, pair in enumerate(analysis["pairs"], start=1):
        lines.append(
            f"| {idx} | {pair['document_a']} | {pair['document_b']} | "
            f"{pair['similarity']:.4f} | {pair['jaccard_baseline']:.4f} | "
            f"{pair['passage_match_count']} | {pair['overlap_level']} |"
        )

    flagged = [p for p in analysis["pairs"] if p["above_threshold"]]
    if flagged:
        lines.extend(["", "## Flagged Pairs — Candidate Overlapping Passages", ""])
        for pair in flagged:
            lines.append(
                f"### {pair['document_a']} vs {pair['document_b']} "
                f"(cosine={pair['similarity']:.4f})"
            )
            if not pair["passages"]:
                lines.append(
                    "_No passage exceeded the configured n-gram Jaccard threshold._"
                )
            for m_idx, match in enumerate(pair["passages"][:5], start=1):
                note = " [Contains quote/citation marker]" if match["has_quote_or_citation"] else ""
                lines.append(
                    f"- **Match {m_idx}** — Jaccard: `{match['overlap']:.4f}`, "
                    f"Containment: `{match['containment']:.4f}`{note}"
                )
                lines.append(f"  - Document A: {match['sentence_a']}")
                lines.append(f"  - Document B: {match['sentence_b']}")
            lines.append("")

    return "\n".join(lines)
