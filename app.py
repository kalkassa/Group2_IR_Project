"""Streamlit interface for academic document similarity screening.

Run with:
    streamlit run app.py

Important: All processing runs locally. Similarity scores highlight potential
lexical overlap only and never prove plagiarism or misconduct. Human review is
always required.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from ir_engine import (
    PreprocessingConfig,
    analyze_corpus,
    extract_text,
    format_highlighted_markdown,
    format_screening_markdown,
)

SAMPLE_DIR = Path("sample_data")
SAMPLE_DEMO_DIR = SAMPLE_DIR / "format_demos"


def _short_label(filename: str, max_len: int = 18) -> str:
    stem = Path(filename).stem
    return stem if len(stem) <= max_len else stem[: max_len - 1] + "…"


@st.cache_data(ttl="15m")
def load_sample_corpus(include_format_demos: bool = False) -> dict[str, str]:
    docs: dict[str, str] = {}
    if SAMPLE_DIR.exists():
        for path in sorted(SAMPLE_DIR.glob("*.txt")):
            docs[path.name] = path.read_text(encoding="utf-8")
    if include_format_demos and SAMPLE_DEMO_DIR.exists():
        for path in sorted(SAMPLE_DEMO_DIR.iterdir()):
            if path.suffix.lower() in {".pdf", ".docx"}:
                docs[path.name] = extract_text(path)
    return docs


@st.cache_data(max_entries=32)
def run_cached_analysis(
    doc_items: tuple[tuple[str, str], ...],
    threshold: float,
    config_dict: dict[str, Any],
) -> dict[str, Any]:
    documents = dict(doc_items)
    cfg = PreprocessingConfig(**config_dict)
    return analyze_corpus(documents, threshold=threshold, config=cfg)


st.set_page_config(
    page_title="Academic similarity screening",
    page_icon=":material/compare_arrows:",
    layout="wide",
)

st.title("Academic document similarity screening", icon=":material/compare_arrows:")
st.caption(
    "Group 2 IRS project — local TF-IDF cosine similarity and n-gram text-overlap analysis."
)

st.warning(
    "Similarity scores highlight potential lexical overlap only and never prove "
    "plagiarism, intent, or misconduct. All flagged pairs require human instructor review. "
    "Uploaded files are processed strictly locally and are never sent to external services.",
    title="Screening aid only — human review required",
    icon=":material/policy:",
)

with st.sidebar:
    st.header("Screening controls", icon=":material/tune:")

    source_mode = st.segmented_control(
        "Document source",
        options=["Sample corpus", "Upload files"],
        default="Sample corpus",
        key="source_mode",
    )
    if source_mode is None:
        source_mode = "Sample corpus"

    include_demos = False
    uploaded_files = None
    if source_mode == "Sample corpus":
        include_demos = st.checkbox(
            "Include DOCX & PDF demo files",
            value=False,
            key="include_demos",
            help="Adds sample_data/format_demos/ files to demonstrate multi-format extraction.",
        )
    else:
        uploaded_files = st.file_uploader(
            "Upload assignment documents",
            type=["txt", "pdf", "docx"],
            accept_multiple_files=True,
            key="uploader",
            help="Supports UTF-8/CP1252 TXT, selectable-text PDF, and DOCX files.",
        )

    threshold = st.slider(
        "Review threshold (cosine similarity)",
        min_value=0.0,
        max_value=1.0,
        value=0.30,
        step=0.01,
        key="threshold_slider",
        help="Pairs at or above this threshold are flagged for human review.",
    )

    st.subheader("Preprocessing")
    remove_stopwords = st.toggle(
        "Remove English stop words",
        value=True,
        key="remove_stopwords",
    )
    use_stemming = st.toggle(
        "Apply Porter stemming",
        value=True,
        key="use_stemming",
    )
    ngram_choice = st.segmented_control(
        "TF-IDF n-gram range",
        options=["1-gram", "1–2 gram", "1–3 gram"],
        default="1–2 gram",
        key="ngram_choice",
    )
    ngram_max = {"1-gram": 1, "1–2 gram": 2, "1–3 gram": 3}.get(
        ngram_choice or "1–2 gram", 2
    )
    sublinear_tf = st.toggle(
        "Use sublinear TF scaling",
        value=True,
        key="sublinear_tf",
        help="Applies 1 + log(tf) to reduce dominance of repeated terms.",
    )

    with st.expander("Passage overlap settings", icon=":material/subject:"):
        passage_mode_label = st.segmented_control(
            "Segmentation mode",
            options=["Sentence", "Sliding window"],
            default="Sentence",
            key="passage_mode",
        )
        passage_mode = (
            "window" if passage_mode_label == "Sliding window" else "sentence"
        )
        passage_ngram = st.slider(
            "Passage n-gram size (words)",
            min_value=3,
            max_value=8,
            value=5,
            step=1,
            key="passage_ngram",
        )
        min_jaccard = st.slider(
            "Minimum passage Jaccard overlap",
            min_value=0.10,
            max_value=0.80,
            value=0.35,
            step=0.05,
            key="min_jaccard",
        )
        use_stemmed_passages = st.toggle(
            "Stem tokens during passage matching",
            value=False,
            key="use_stemmed_passages",
            help="Catches lightly inflected near-matches in sentences.",
        )
        flag_quotations = st.toggle(
            "Flag quoted/cited passages",
            value=True,
            key="flag_quotations",
            help="Adds a review note when quotes or citations are present (never auto-excludes).",
        )
        window_size = 25
        window_step = 10
        if passage_mode == "window":
            window_size = st.slider(
                "Window size (words)",
                min_value=12,
                max_value=50,
                value=25,
                step=1,
                key="window_size",
            )
            window_step = st.slider(
                "Window step (words)",
                min_value=5,
                max_value=25,
                value=10,
                step=1,
                key="window_step",
            )

    st.caption("All processing executes locally in Python.")

# Load documents from selected source.
documents: dict[str, str] = {}
load_errors: list[str] = []

if source_mode == "Sample corpus":
    documents = load_sample_corpus(include_format_demos=include_demos)
    if not documents:
        st.error(
            "No sample files found in `sample_data/`. Switch to **Upload files** or restore the sample corpus.",
            icon=":material/folder_off:",
        )
        st.stop()
else:
    if not uploaded_files:
        st.info(
            "Upload at least two TXT, PDF, or DOCX documents from the sidebar, "
            "or switch to **Sample corpus** to run the interactive demonstration.",
            icon=":material/upload_file:",
        )
        st.stop()

    with tempfile.TemporaryDirectory() as tmp_dir:
        seen_names: dict[str, int] = {}
        for file in uploaded_files:
            base_name = Path(file.name).name
            count = seen_names.get(base_name, 0) + 1
            seen_names[base_name] = count
            display_name = (
                base_name
                if count == 1
                else f"{Path(base_name).stem}_{count}{Path(base_name).suffix}"
            )
            temp_path = Path(tmp_dir) / display_name
            temp_path.write_bytes(file.getbuffer())
            try:
                documents[display_name] = extract_text(temp_path)
            except Exception as exc:
                load_errors.append(f"{display_name}: {exc}")

for err in load_errors:
    st.error(f"Could not read document — {err}", icon=":material/error:")

if len(documents) < 2:
    st.info(
        "Please provide at least two readable documents to compute pairwise similarity.",
        icon=":material/info:",
    )
    st.stop()

config = PreprocessingConfig(
    remove_stopwords=remove_stopwords,
    use_stemming=use_stemming,
    ngram_min=1,
    ngram_max=ngram_max,
    sublinear_tf=sublinear_tf,
    passage_mode=passage_mode,
    passage_ngram=passage_ngram,
    min_jaccard=min_jaccard,
    window_size=window_size,
    window_step=window_step,
    use_stemmed_passages=use_stemmed_passages,
    flag_quotations=flag_quotations,
)

doc_items = tuple(documents.items())

try:
    with st.skeleton(height=120):
        analysis = run_cached_analysis(doc_items, threshold, config.to_dict())
except Exception as exc:
    st.error(f"Analysis failed: {exc}", icon=":material/error:")
    st.stop()

stats = analysis["stats"]
for warn_msg in stats["warnings"]:
    st.warning(warn_msg, icon=":material/description:")

# KPI Summary Row
k1, k2, k3, k4 = st.columns(4)
k1.metric(
    "Documents analyzed",
    stats["document_count"],
    delta=f"{stats['vocabulary_size']} terms",
    delta_color="off",
    border=True,
    height="stretch",
)
k2.metric(
    "Pairs flagged for review",
    f"{stats['flagged_pairs']} / {stats['pair_count']}",
    delta=f"Threshold ≥ {threshold:.2f}",
    delta_color="off",
    border=True,
    height="stretch",
)
k3.metric(
    "Highest cosine similarity",
    f"{stats['max_similarity']:.2%}",
    delta=f"Mean {stats['mean_similarity']:.2%}",
    delta_color="off",
    border=True,
    height="stretch",
)
k4.metric(
    "Processing time",
    f"{stats['elapsed_ms']:.1f} ms",
    delta=f"{passage_mode.capitalize()} ({passage_ngram}-gram)",
    delta_color="off",
    border=True,
    height="stretch",
)

# Tabs for organized exploration
tab_matrix, tab_pairs, tab_compare, tab_export = st.tabs(
    [
        ":material/grid_on: Similarity matrix",
        ":material/manage_search: Ranked pairs & passages",
        ":material/analytics: Method comparison",
        ":material/download: Stats & export",
    ],
    on_change="rerun",
)

with tab_matrix:
    names = analysis["names"]
    short_names = [_short_label(n, 16) for n in names]
    matrix = analysis["matrix"]

    heatmap_rows = []
    for i, row_name in enumerate(short_names):
        for j, col_name in enumerate(short_names):
            heatmap_rows.append(
                {
                    "Document X": col_name,
                    "Document Y": row_name,
                    "Cosine similarity": round(float(matrix[i][j]), 3),
                }
            )
    heatmap_df = pd.DataFrame(heatmap_rows)

    chart_height = max(380, min(680, 120 + 36 * len(names)))
    show_labels = len(names) <= 14

    st.subheader("Pairwise cosine similarity heatmap")
    st.caption(
        "Diagonal entries equal 1.00 (self-comparison). Off-diagonal values closer to 1.00 "
        "indicate higher TF-IDF lexical overlap."
    )
    st.echarts_chart(
        {
            "dataset": {"source": heatmap_df},
            "tooltip": {"position": "top"},
            "grid": {"left": "18%", "right": "12%", "top": "6%", "bottom": "22%"},
            "xAxis": {
                "type": "category",
                "data": short_names,
                "axisLabel": {"rotate": 35, "interval": 0},
                "splitArea": {"show": True},
            },
            "yAxis": {
                "type": "category",
                "data": list(reversed(short_names)),
                "axisLabel": {"interval": 0},
                "splitArea": {"show": True},
            },
            "visualMap": {
                "min": 0,
                "max": 1,
                "calculable": True,
                "orient": "vertical",
                "right": 8,
                "top": "middle",
                "inRange": {
                    "color": [
                        "#F1F5F9",
                        "#BFDBFE",
                        "#60A5FA",
                        "#2563EB",
                        "#1E3A8A",
                    ]
                },
            },
            "series": [
                {
                    "name": "Cosine similarity",
                    "type": "heatmap",
                    "encode": {
                        "x": "Document X",
                        "y": "Document Y",
                        "value": "Cosine similarity",
                    },
                    "label": {"show": show_labels, "fontSize": 10},
                }
            ],
        },
        height=chart_height,
        alt=(
            f"Heatmap of pairwise TF-IDF cosine similarity across {len(names)} documents; "
            f"highest off-diagonal score is {stats['max_similarity']:.2f}"
        ),
    )

    top_pairs = analysis["pairs"][:12]
    if top_pairs:
        st.subheader("Top ranked document pairs")
        top_df = pd.DataFrame(
            [
                {
                    "Pair": f"{_short_label(p['document_a'], 15)} vs {_short_label(p['document_b'], 15)}",
                    "Cosine similarity": p["similarity"],
                }
                for p in reversed(top_pairs)
            ]
        )
        st.echarts_chart(
            {
                "dataset": {"source": top_df},
                "tooltip": {"trigger": "axis"},
                "grid": {"left": "34%", "right": "10%", "top": "6%", "bottom": "12%"},
                "xAxis": {"type": "value", "min": 0, "max": 1},
                "yAxis": {"type": "category", "axisLabel": {"interval": 0}},
                "series": [
                    {
                        "name": "Cosine similarity",
                        "type": "bar",
                        "encode": {"x": "Cosine similarity", "y": "Pair"},
                        "markLine": {
                            "silent": True,
                            "symbol": "none",
                            "data": [
                                {
                                    "xAxis": threshold,
                                    "name": f"Threshold {threshold:.2f}",
                                }
                            ],
                        },
                    }
                ],
            },
            height=max(260, 48 + 28 * len(top_df)),
            alt=(
                f"Horizontal bar chart of the top {len(top_df)} most similar document pairs "
                f"compared with the review threshold of {threshold:.2f}"
            ),
        )

    raw_mat_exp = st.expander("View numeric similarity matrix table", icon=":material/table_chart:")
    with raw_mat_exp:
        mat_df = pd.DataFrame(matrix, index=names, columns=names)

        def _shade_similarity(val: object) -> str:
            if not isinstance(val, (int, float)):
                return ""
            score = max(0.0, min(1.0, float(val)))
            # Pure-CSS linear tint avoiding any matplotlib dependency.
            if score >= 0.75:
                return "background-color: #1E40AF; color: #FFFFFF"
            if score >= 0.50:
                return "background-color: #60A5FA; color: #0F172A"
            if score >= 0.25:
                return "background-color: #DBEAFE; color: #0F172A"
            return ""

        st.dataframe(
            mat_df.style.map(_shade_similarity),
            column_config={
                col: st.column_config.NumberColumn(format="%.3f")
                for col in mat_df.columns
            },
            alt="Numeric pairwise cosine similarity matrix across all documents",
        )

with tab_pairs:
    pairs = analysis["pairs"]
    st.subheader("Ranked document pairs")
    table_rows = [
        {
            "Rank": idx,
            "Document A": p["document_a"],
            "Document B": p["document_b"],
            "Cosine similarity": p["similarity"],
            "Jaccard baseline": p["jaccard_baseline"],
            "Flagged": "Review" if p["above_threshold"] else "Below threshold",
            "Matched passages": p["passage_match_count"],
            "Quote markers": p["quoted_passage_count"],
            "Screening status": p["overlap_level"],
        }
        for idx, p in enumerate(pairs, start=1)
    ]
    pairs_df = pd.DataFrame(table_rows)

    st.dataframe(
        pairs_df,
        hide_index=True,
        column_config={
            "Cosine similarity": st.column_config.ProgressColumn(
                "Cosine similarity",
                min_value=0.0,
                max_value=1.0,
                format="%.3f",
            ),
            "Jaccard baseline": st.column_config.NumberColumn(
                "Jaccard baseline",
                format="%.3f",
            ),
        },
        alt="Ranked table of all document pairs with cosine similarity, Jaccard baseline, passage match counts, and review status",
    )

    st.subheader("Inspect highlighted matching passages")
    pair_options = [
        f"#{idx}: {p['document_a']} vs {p['document_b']} ({p['similarity']:.2%}, {p['passage_match_count']} matches)"
        for idx, p in enumerate(pairs, start=1)
    ]
    selected_label = st.selectbox(
        "Select a document pair to inspect",
        options=pair_options,
        index=0,
        key="selected_pair_inspector",
    )
    selected_idx = pair_options.index(selected_label)
    selected_pair = pairs[selected_idx]

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Cosine similarity", f"{selected_pair['similarity']:.2%}")
        c2.metric("Jaccard baseline", f"{selected_pair['jaccard_baseline']:.2%}")
        c3.metric("Matched passages", selected_pair["passage_match_count"])
        c4.metric(
            "Status",
            "Review" if selected_pair["above_threshold"] else "Below",
        )
        st.caption(
            f"Screening note: {selected_pair['overlap_level']}. "
            f"Highlighted words belong to shared {passage_ngram}-grams ({passage_mode} mode)."
        )

    passages = selected_pair["passages"]
    if not passages:
        st.info(
            "No passages exceeded the configured n-gram Jaccard threshold. "
            "Try lowering **Minimum passage Jaccard overlap**, reducing n-gram size, "
            "or enabling **Stem tokens during passage matching** to check near-matches. "
            "Note that heavily paraphrased text may still evade lexical n-gram detection.",
            icon=":material/search_off:",
        )
    else:
        for p_idx, match in enumerate(passages, start=1):
            with st.container(border=True):
                header_cols = st.columns([3, 1])
                with header_cols[0]:
                    st.markdown(
                        f"**Candidate match {p_idx}** — "
                        f"Jaccard: `{match['overlap']:.2f}` | "
                        f"Containment: `{match['containment']:.2f}` | "
                        f"Shared {passage_ngram}-grams: `{match['shared_ngram_count']}`"
                    )
                with header_cols[1]:
                    if match["has_quote_or_citation"]:
                        st.badge(
                            "Quote / citation marker",
                            icon=":material/format_quote:",
                            color="blue",
                        )
                col_a, col_b = st.columns(2)
                with col_a:
                    st.caption(f"Document A: {selected_pair['document_a']}")
                    st.markdown(
                        format_highlighted_markdown(
                            match["sentence_a"], match["spans_a"], color="orange"
                        )
                    )
                with col_b:
                    st.caption(f"Document B: {selected_pair['document_b']}")
                    st.markdown(
                        format_highlighted_markdown(
                            match["sentence_b"], match["spans_b"], color="orange"
                        )
                    )
                if match["has_quote_or_citation"]:
                    st.caption(
                        "Review note: Quotation marks or an inline citation pattern were detected. "
                        "Verify whether the excerpt is properly attributed rather than assuming misconduct."
                    )

if tab_compare.open:
    with tab_compare:
        st.subheader("Baseline vs current configuration comparison")
        st.caption(
            "Compares your active preprocessing configuration against a raw unigram TF-IDF "
            "baseline (no stop-word removal, no stemming, linear TF) and token-set Jaccard overlap "
            "on the currently loaded documents."
        )

        raw_cfg = PreprocessingConfig(
            remove_stopwords=False,
            use_stemming=False,
            ngram_min=1,
            ngram_max=1,
            sublinear_tf=False,
            passage_mode=passage_mode,
            passage_ngram=passage_ngram,
            min_jaccard=min_jaccard,
        )
        baseline_analysis = run_cached_analysis(doc_items, threshold, raw_cfg.to_dict())

        base_map = {
            frozenset((p["document_a"], p["document_b"])): p["similarity"]
            for p in baseline_analysis["pairs"]
        }

        comp_rows = []
        for p in analysis["pairs"][:12]:
            key = frozenset((p["document_a"], p["document_b"]))
            base_score = base_map.get(key, 0.0)
            comp_rows.append(
                {
                    "Pair": f"{_short_label(p['document_a'], 12)} vs {_short_label(p['document_b'], 12)}",
                    "Current TF-IDF": p["similarity"],
                    "Raw TF-IDF baseline": base_score,
                    "Jaccard baseline": p["jaccard_baseline"],
                    "Diff (Current − Raw)": round(p["similarity"] - base_score, 4),
                }
            )
        comp_df = pd.DataFrame(comp_rows)

        st.echarts_chart(
            {
                "legend": {},
                "tooltip": {"trigger": "axis"},
                "dataset": {
                    "source": comp_df[
                        ["Pair", "Current TF-IDF", "Raw TF-IDF baseline", "Jaccard baseline"]
                    ]
                },
                "grid": {"left": "8%", "right": "4%", "top": "14%", "bottom": "28%"},
                "xAxis": {
                    "type": "category",
                    "axisLabel": {"rotate": 30, "interval": 0},
                },
                "yAxis": {"type": "value", "min": 0, "max": 1},
                "series": [
                    {"type": "bar", "name": "Current TF-IDF"},
                    {"type": "bar", "name": "Raw TF-IDF baseline"},
                    {"type": "bar", "name": "Jaccard baseline"},
                ],
            },
            height=400,
            alt="Grouped bar chart comparing current TF-IDF, raw TF-IDF baseline, and Jaccard similarity across top document pairs",
        )

        st.dataframe(
            comp_df,
            hide_index=True,
            column_config={
                "Current TF-IDF": st.column_config.NumberColumn(format="%.4f"),
                "Raw TF-IDF baseline": st.column_config.NumberColumn(format="%.4f"),
                "Jaccard baseline": st.column_config.NumberColumn(format="%.4f"),
                "Diff (Current − Raw)": st.column_config.NumberColumn(format="%+.4f"),
            },
            alt="Comparison table of similarity scores under current TF-IDF, raw TF-IDF baseline, and token-set Jaccard",
        )

if tab_export.open:
    with tab_export:
        st.subheader("Document preprocessing statistics")
        doc_stats_df = pd.DataFrame(stats["doc_stats"])
        st.dataframe(
            doc_stats_df,
            hide_index=True,
            alt="Per-document character, raw token, processed token, unique term, and sentence counts",
        )

        st.subheader("Export screening reports")
        report_md = format_screening_markdown(analysis)
        csv_data = pd.DataFrame(
            [
                {
                    "rank": idx,
                    "document_a": p["document_a"],
                    "document_b": p["document_b"],
                    "cosine_similarity": p["similarity"],
                    "jaccard_baseline": p["jaccard_baseline"],
                    "above_threshold": p["above_threshold"],
                    "overlap_level": p["overlap_level"],
                    "passage_match_count": p["passage_match_count"],
                    "max_passage_overlap": p["max_passage_overlap"],
                    "quoted_passage_count": p["quoted_passage_count"],
                }
                for idx, p in enumerate(analysis["pairs"], start=1)
            ]
        ).to_csv(index=False)

        with st.container(horizontal=True):
            st.download_button(
                "Download JSON results",
                data=json.dumps(analysis, indent=2),
                file_name="similarity_results.json",
                mime="application/json",
                icon=":material/data_object:",
            )
            st.download_button(
                "Download CSV ranked pairs",
                data=csv_data,
                file_name="ranked_pairs.csv",
                mime="text/csv",
                icon=":material/table_view:",
            )
            st.download_button(
                "Download Markdown report",
                data=report_md,
                file_name="screening_report.md",
                mime="text/markdown",
                icon=":material/description:",
            )

        with st.expander("Interpretation notes & known limitations", icon=":material/menu_book:"):
            st.markdown(
                """
- **Paraphrasing (false negatives):** TF-IDF and n-gram overlap measure lexical similarity, not meaning.
  Heavily reworded passages using synonyms can score low even when expressing the same ideas.
- **Quotations and citations (false positives):** Properly quoted and cited excerpts share exact words
  with their source and therefore inflate similarity. The tool flags quote/citation patterns as review
  notes rather than auto-excluding them.
- **Common phrases and domain vocabulary (false positives):** Independent essays covering the same topic
  naturally share discipline terms and boilerplate academic transitions.
- **Document extraction limits:** Scanned image-only PDFs contain no selectable text without OCR.
- **Ethical use:** Scores are strictly screening signals for qualified human reviewers, never automated verdicts.
                """
            )
