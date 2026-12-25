"""Reproducible experimental evaluation for the Group 2 IRS similarity tool.

Runs:
1. Four comparative configurations (Jaccard baseline, Raw TF-IDF baseline,
   Proposed Preprocessed TF-IDF 1-2 gram, and Unigram Stemmed ablation).
2. Confusion matrix, Precision, Recall, F1-score, Specificity, Accuracy, and
   Average Precision (AP) against labeled ground truth in ``sample_data/``.
3. Threshold sweep (0.05 to 0.95) for precision/recall/F1 trade-off analysis.
4. Category-level recall breakdown (exact, near-duplicate, partial, paraphrased).
5. Passage-level comparison (sentence mode vs sliding-window mode).
6. Runtime benchmarking and environment metadata capture.

Outputs:
- ``results.json`` (top-level summary for quick access)
- ``results/evaluation_results.json`` (full experiment payload)
- ``results/baseline_comparison.csv``
- ``results/threshold_sweep.csv``
- ``results/ranked_pairs_proposed.csv``
"""

from __future__ import annotations

import csv
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

from ir_engine import (
    PreprocessingConfig,
    analyze_corpus,
    compute_tfidf_matrix,
    jaccard_similarity,
    passage_matches,
)
from preprocessing import preprocess_tokens

DATA_DIR = Path("sample_data")
MANIFEST_PATH = DATA_DIR / "corpus_manifest.json"
RESULTS_DIR = Path("results")


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def collect_environment() -> dict[str, Any]:
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "processor": platform.processor() or "unknown",
        "cpu_count": os.cpu_count(),
        "python_version": sys.version.split()[0],
        "packages": {
            "streamlit": _package_version("streamlit"),
            "scikit-learn": _package_version("scikit-learn"),
            "numpy": _package_version("numpy"),
            "pandas": _package_version("pandas"),
            "pypdf": _package_version("pypdf"),
            "python-docx": _package_version("python-docx"),
            "pillow": _package_version("pillow"),
        },
    }


def load_corpus() -> tuple[dict[str, str], dict[str, Any], dict[frozenset[str], str]]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    documents: dict[str, str] = {}
    for file in sorted(DATA_DIR.glob("*.txt")):
        documents[file.name] = file.read_text(encoding="utf-8")

    positive_labels: dict[frozenset[str], str] = {}
    for doc_a, doc_b, category in manifest["ground_truth_positive_pairs"]:
        positive_labels[frozenset((doc_a, doc_b))] = category
    return documents, manifest, positive_labels


def compute_metrics(
    pair_scores: list[dict[str, Any]],
    threshold: float,
) -> dict[str, Any]:
    tp = sum(1 for p in pair_scores if p["score"] >= threshold and p["is_positive"])
    fp = sum(1 for p in pair_scores if p["score"] >= threshold and not p["is_positive"])
    fn = sum(1 for p in pair_scores if p["score"] < threshold and p["is_positive"])
    tn = sum(1 for p in pair_scores if p["score"] < threshold and not p["is_positive"])

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    accuracy = (tp + tn) / (tp + fp + fn + tn) if pair_scores else 0.0

    return {
        "threshold": round(threshold, 2),
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "specificity": round(specificity, 4),
        "accuracy": round(accuracy, 4),
    }


def average_precision(pair_scores: list[dict[str, Any]]) -> float:
    ranked = sorted(pair_scores, key=lambda p: p["score"], reverse=True)
    total_pos = sum(1 for p in ranked if p["is_positive"])
    if total_pos == 0:
        return 0.0
    hits = 0
    precision_sum = 0.0
    for rank, item in enumerate(ranked, start=1):
        if item["is_positive"]:
            hits += 1
            precision_sum += hits / rank
    return round(precision_sum / total_pos, 4)


def category_recall(pair_scores: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for p in pair_scores:
        cat = p["category"]
        if cat != "negative":
            buckets.setdefault(cat, []).append(p)
    out: dict[str, Any] = {}
    for cat, items in sorted(buckets.items()):
        detected = sum(1 for i in items if i["score"] >= threshold)
        mean_score = statistics.mean(i["score"] for i in items)
        out[cat] = {
            "count": len(items),
            "detected": detected,
            "recall": round(detected / len(items), 4),
            "mean_score": round(mean_score, 4),
        }
    return out


def score_jaccard_baseline(
    documents: dict[str, str],
    positive_labels: dict[frozenset[str], str],
    repeats: int = 10,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    names = list(documents.keys())
    timings: list[float] = []
    pair_scores: list[dict[str, Any]] = []

    for run_idx in range(repeats):
        t0 = time.perf_counter()
        token_sets = {
            name: set(
                preprocess_tokens(
                    documents[name],
                    lowercase=True,
                    remove_stopwords=True,
                    use_stemming=True,
                )
            )
            for name in names
        }
        current: list[dict[str, Any]] = []
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                key = frozenset((names[i], names[j]))
                score = jaccard_similarity(token_sets[names[i]], token_sets[names[j]])
                current.append(
                    {
                        "document_a": names[i],
                        "document_b": names[j],
                        "score": round(score, 4),
                        "is_positive": key in positive_labels,
                        "category": positive_labels.get(key, "negative"),
                    }
                )
        timings.append((time.perf_counter() - t0) * 1000.0)
        if run_idx == 0:
            pair_scores = current

    pair_scores.sort(key=lambda p: p["score"], reverse=True)
    return pair_scores, {
        "mean_ms": round(statistics.mean(timings), 3),
        "std_ms": round(statistics.stdev(timings), 3) if len(timings) > 1 else 0.0,
    }


def score_tfidf_condition(
    documents: dict[str, str],
    positive_labels: dict[frozenset[str], str],
    config: PreprocessingConfig,
    repeats: int = 10,
) -> tuple[list[dict[str, Any]], dict[str, float], int]:
    timings: list[float] = []
    pair_scores: list[dict[str, Any]] = []
    vocab_size = 0

    for run_idx in range(repeats):
        t0 = time.perf_counter()
        names, sim_matrix, meta = compute_tfidf_matrix(documents, config)
        timings.append((time.perf_counter() - t0) * 1000.0)
        if run_idx == 0:
            vocab_size = meta["vocabulary_size"]
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    key = frozenset((names[i], names[j]))
                    pair_scores.append(
                        {
                            "document_a": names[i],
                            "document_b": names[j],
                            "score": round(float(sim_matrix[i, j]), 4),
                            "is_positive": key in positive_labels,
                            "category": positive_labels.get(key, "negative"),
                        }
                    )

    pair_scores.sort(key=lambda p: p["score"], reverse=True)
    return (
        pair_scores,
        {
            "mean_ms": round(statistics.mean(timings), 3),
            "std_ms": round(statistics.stdev(timings), 3) if len(timings) > 1 else 0.0,
        },
        vocab_size,
    )


def evaluate_passages(documents: dict[str, str]) -> list[dict[str, Any]]:
    probe_pairs = [
        ("doc01_ir_source.txt", "doc02_ir_exact_copy.txt", "exact_copy"),
        ("doc01_ir_source.txt", "doc03_ir_near_duplicate.txt", "near_duplicate"),
        ("doc01_ir_source.txt", "doc04_ir_partial_copy.txt", "partial_copy"),
        ("doc01_ir_source.txt", "doc05_ir_paraphrased.txt", "paraphrased"),
        ("doc01_ir_source.txt", "doc06_ir_cited_quote.txt", "legitimate_cited_quote"),
        ("doc01_ir_source.txt", "doc07_ir_same_topic.txt", "independent_same_topic"),
        ("doc01_ir_source.txt", "doc08_ir_common_phrases.txt", "boilerplate_phrases"),
        ("doc01_ir_source.txt", "doc10_cardiology_unrelated.txt", "unrelated"),
    ]
    rows: list[dict[str, Any]] = []
    for doc_a, doc_b, label in probe_pairs:
        sent_matches = passage_matches(
            documents[doc_a], documents[doc_b], n=5, min_jaccard=0.35, mode="sentence"
        )
        win_matches = passage_matches(
            documents[doc_a],
            documents[doc_b],
            n=5,
            min_jaccard=0.30,
            mode="window",
            window_size=25,
            window_step=10,
        )
        stemmed_sent = passage_matches(
            documents[doc_a],
            documents[doc_b],
            n=5,
            min_jaccard=0.30,
            mode="sentence",
            use_stemming=True,
        )
        rows.append(
            {
                "document_a": doc_a,
                "document_b": doc_b,
                "case_type": label,
                "sentence_matches": len(sent_matches),
                "sentence_max_overlap": sent_matches[0]["overlap"] if sent_matches else 0.0,
                "sentence_quoted_flags": sum(
                    1 for m in sent_matches if m["has_quote_or_citation"]
                ),
                "stemmed_sentence_matches": len(stemmed_sent),
                "window_matches": len(win_matches),
                "window_max_overlap": win_matches[0]["overlap"] if win_matches else 0.0,
            }
        )
    return rows


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    documents, manifest, positive_labels = load_corpus()
    default_threshold = 0.30

    conditions: list[dict[str, Any]] = []

    # 1. Baseline A: Token-set Jaccard
    jacc_scores, jacc_time = score_jaccard_baseline(documents, positive_labels)
    conditions.append(
        {
            "id": "baseline_jaccard",
            "label": "Baseline A: Token-Set Jaccard (stemmed, no stopwords)",
            "vocab_size": None,
            "runtime_ms": jacc_time,
            "scores": jacc_scores,
        }
    )

    # 2. Baseline B: Raw TF-IDF unigram (no stop-word removal, no stemming, raw TF)
    raw_cfg = PreprocessingConfig(
        remove_stopwords=False,
        use_stemming=False,
        ngram_min=1,
        ngram_max=1,
        sublinear_tf=False,
    )
    raw_scores, raw_time, raw_vocab = score_tfidf_condition(
        documents, positive_labels, raw_cfg
    )
    conditions.append(
        {
            "id": "baseline_tfidf_raw",
            "label": "Baseline B: Raw TF-IDF (unigram, no stopwords/stemming)",
            "vocab_size": raw_vocab,
            "runtime_ms": raw_time,
            "scores": raw_scores,
        }
    )

    # 3. Variant D: Preprocessed TF-IDF unigram only (ablation)
    uni_cfg = PreprocessingConfig(
        remove_stopwords=True,
        use_stemming=True,
        ngram_min=1,
        ngram_max=1,
        sublinear_tf=True,
    )
    uni_scores, uni_time, uni_vocab = score_tfidf_condition(
        documents, positive_labels, uni_cfg
    )
    conditions.append(
        {
            "id": "ablation_tfidf_unigram",
            "label": "Variant C: Preprocessed TF-IDF (unigram, stemmed, sublinear)",
            "vocab_size": uni_vocab,
            "runtime_ms": uni_time,
            "scores": uni_scores,
        }
    )

    # 4. Proposed: Preprocessed TF-IDF (1-2 gram, stemmed, sublinear TF)
    prop_cfg = PreprocessingConfig(
        remove_stopwords=True,
        use_stemming=True,
        ngram_min=1,
        ngram_max=2,
        sublinear_tf=True,
    )
    prop_scores, prop_time, prop_vocab = score_tfidf_condition(
        documents, positive_labels, prop_cfg
    )
    conditions.append(
        {
            "id": "proposed_tfidf_bigram",
            "label": "Proposed: Preprocessed TF-IDF (1-2 gram, stemmed, sublinear)",
            "vocab_size": prop_vocab,
            "runtime_ms": prop_time,
            "scores": prop_scores,
        }
    )

    summary_rows: list[dict[str, Any]] = []
    threshold_sweep: list[dict[str, Any]] = []

    for cond in conditions:
        pair_scores = cond["scores"]
        metrics_default = compute_metrics(pair_scores, default_threshold)
        ap = average_precision(pair_scores)
        pos_mean = statistics.mean(p["score"] for p in pair_scores if p["is_positive"])
        neg_mean = statistics.mean(p["score"] for p in pair_scores if not p["is_positive"])

        sweep = [
            compute_metrics(pair_scores, round(0.05 * k, 2))
            for k in range(1, 20)
        ]
        best = max(sweep, key=lambda m: (m["f1_score"], m["precision"], -m["threshold"]))

        row = {
            "id": cond["id"],
            "label": cond["label"],
            "vocab_size": cond["vocab_size"],
            "mean_ms": cond["runtime_ms"]["mean_ms"],
            "std_ms": cond["runtime_ms"]["std_ms"],
            "average_precision": ap,
            "mean_pos_score": round(pos_mean, 4),
            "mean_neg_score": round(neg_mean, 4),
            "score_gap": round(pos_mean - neg_mean, 4),
            "at_default_threshold": metrics_default,
            "best_f1_metrics": best,
            "category_recall_at_default": category_recall(pair_scores, default_threshold),
        }
        summary_rows.append(row)

        if cond["id"] == "proposed_tfidf_bigram":
            threshold_sweep = sweep

    # Full end-to-end analysis with proposed config for passage inspection & root results.json
    full_analysis = analyze_corpus(documents, threshold=default_threshold, config=prop_cfg)
    for pair in full_analysis["pairs"]:
        key = frozenset((pair["document_a"], pair["document_b"]))
        pair["ground_truth_related"] = key in positive_labels
        pair["category"] = positive_labels.get(key, "negative")

    passage_eval = evaluate_passages(documents)

    proposed_summary = next(r for r in summary_rows if r["id"] == "proposed_tfidf_bigram")
    # Also compute explicit failure cases at default threshold (FPs and FNs)
    false_positives = [
        p for p in prop_scores if p["score"] >= default_threshold and not p["is_positive"]
    ]
    false_negatives = [
        p for p in prop_scores if p["score"] < default_threshold and p["is_positive"]
    ]

    report = {
        "environment": collect_environment(),
        "corpus": {
            "name": manifest["corpus_name"],
            "document_count": len(documents),
            "total_pairs": len(prop_scores),
            "positive_pairs": len(positive_labels),
            "negative_pairs": len(prop_scores) - len(positive_labels),
            "default_threshold": default_threshold,
            "doc_stats": full_analysis["stats"]["doc_stats"],
        },
        "baseline_comparison": summary_rows,
        "threshold_sweep_proposed": threshold_sweep,
        "passage_evaluation": passage_eval,
        "error_analysis_at_default": {
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "hardest_negatives_top5": [
                p for p in prop_scores if not p["is_positive"]
            ][:5],
            "lowest_positives_top5": sorted(
                [p for p in prop_scores if p["is_positive"]],
                key=lambda x: x["score"],
            )[:5],
        },
        "similarity_matrix_proposed": {
            "names": full_analysis["names"],
            "matrix": full_analysis["matrix"],
        },
        "confusion_matrix": {
            k: proposed_summary["at_default_threshold"][k]
            for k in ("TP", "FP", "FN", "TN")
        },
        "precision": proposed_summary["at_default_threshold"]["precision"],
        "recall": proposed_summary["at_default_threshold"]["recall"],
        "f1_score": proposed_summary["at_default_threshold"]["f1_score"],
        "end_to_end_elapsed_ms": full_analysis["stats"]["elapsed_ms"],
        "ranked_pairs": full_analysis["pairs"],
    }

    (RESULTS_DIR / "evaluation_results.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    Path("results.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )

    # Write CSV tables for spreadsheets / report appendices.
    with (RESULTS_DIR / "baseline_comparison.csv").open(
        "w", newline="", encoding="utf-8"
    ) as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "Condition", "VocabSize", "MeanRuntimeMs", "StdRuntimeMs",
            "MeanPosScore", "MeanNegScore", "ScoreGap", "AvgPrecision",
            "TP_0.30", "FP_0.30", "FN_0.30", "TN_0.30",
            "Precision_0.30", "Recall_0.30", "F1_0.30",
            "BestThreshold", "BestF1", "BestPrecision", "BestRecall",
        ])
        for r in summary_rows:
            d = r["at_default_threshold"]
            b = r["best_f1_metrics"]
            writer.writerow([
                r["label"], r["vocab_size"] or "-", r["mean_ms"], r["std_ms"],
                r["mean_pos_score"], r["mean_neg_score"], r["score_gap"], r["average_precision"],
                d["TP"], d["FP"], d["FN"], d["TN"],
                d["precision"], d["recall"], d["f1_score"],
                b["threshold"], b["f1_score"], b["precision"], b["recall"],
            ])

    with (RESULTS_DIR / "threshold_sweep.csv").open(
        "w", newline="", encoding="utf-8"
    ) as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["threshold", "TP", "FP", "FN", "TN", "precision", "recall", "f1_score", "specificity", "accuracy"],
        )
        writer.writeheader()
        writer.writerows(threshold_sweep)

    with (RESULTS_DIR / "ranked_pairs_proposed.csv").open(
        "w", newline="", encoding="utf-8"
    ) as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "Rank", "DocumentA", "DocumentB", "CosineSimilarity", "JaccardBaseline",
            "AboveThreshold", "OverlapLevel", "PassageMatches", "MaxPassageOverlap",
            "QuotedFlags", "GroundTruthRelated", "Category",
        ])
        for idx, p in enumerate(full_analysis["pairs"], start=1):
            writer.writerow([
                idx, p["document_a"], p["document_b"], p["similarity"],
                p["jaccard_baseline"], p["above_threshold"], p["overlap_level"],
                p["passage_match_count"], p["max_passage_overlap"],
                p["quoted_passage_count"], p["ground_truth_related"], p["category"],
            ])

    print("=== Group 2 IRS Evaluation Summary (n=12 docs, 66 pairs, 10 positive) ===")
    print(f"Environment: Python {report['environment']['python_version']} on {report['environment']['os']}")
    print()
    for r in summary_rows:
        d = r["at_default_threshold"]
        b = r["best_f1_metrics"]
        print(
            f"- {r['label']}\n"
            f"  @t=0.30 -> P={d['precision']:.4f} R={d['recall']:.4f} F1={d['f1_score']:.4f} "
            f"(TP={d['TP']} FP={d['FP']} FN={d['FN']} TN={d['TN']})\n"
            f"  AP={r['average_precision']:.4f} | PosMean={r['mean_pos_score']:.4f} NegMean={r['mean_neg_score']:.4f} "
            f"| BestF1={b['f1_score']:.4f} @ t={b['threshold']:.2f} | Time={r['mean_ms']:.3f} ms"
        )
    print()
    print(f"Saved full results to {RESULTS_DIR / 'evaluation_results.json'} and results.json")


if __name__ == "__main__":
    main()
