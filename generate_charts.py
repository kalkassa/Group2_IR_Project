"""Generate crisp, publication-quality PNG figures from real evaluation results.

Uses Pillow with 2x supersampling and Windows TrueType fonts (with safe fallback)
so no additional plotting library is required.

Inputs:
    results/evaluation_results.json
Outputs:
    results/fig1_system_architecture.png
    results/fig2_similarity_heatmap.png
    results/fig3_baseline_comparison.png
    results/fig4_threshold_sweep.png
    results/fig5_category_scores.png
    results/fig6_positive_vs_negative.png
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

RESULTS_DIR = Path("results")
EVAL_JSON = RESULTS_DIR / "evaluation_results.json"

SCALE = 2  # 2x supersampling for crisp anti-aliased rendering


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/calibrib.ttf", "C:/Windows/Fonts/DejaVuSans-Bold.ttf"]
        if bold
        else ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/DejaVuSans.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size * SCALE)
    return ImageFont.load_default()


def _canvas(w: int, h: int, bg: str = "#FFFFFF") -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (w * SCALE, h * SCALE), bg)
    return img, ImageDraw.Draw(img)


def _save(img: Image.Image, out_path: Path, w: int, h: int) -> None:
    resized = img.resize((w, h), Image.Resampling.LANCZOS)
    resized.save(str(out_path), format="PNG", dpi=(180, 180))


def _text_size(draw: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _draw_centered(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str, font, fill: str) -> None:
    tw, th = _text_size(draw, text, font)
    draw.text((cx - tw // 2, cy - th // 2), text, font=font, fill=fill)


def _short_doc(name: str) -> str:
    stem = name.replace(".txt", "")
    mapping = {
        "doc01_ir_source": "D01 Source",
        "doc02_ir_exact_copy": "D02 Exact",
        "doc03_ir_near_duplicate": "D03 NearDup",
        "doc04_ir_partial_copy": "D04 Partial",
        "doc05_ir_paraphrased": "D05 Paraphr",
        "doc06_ir_cited_quote": "D06 Quote",
        "doc07_ir_same_topic": "D07 SameTop",
        "doc08_ir_common_phrases": "D08 Phrases",
        "doc09_database_systems": "D09 DB",
        "doc10_cardiology_unrelated": "D10 Cardio",
        "doc11_climate_unrelated": "D11 Solar",
        "doc12_agriculture_unrelated": "D12 Agri",
    }
    return mapping.get(stem, stem[:12])


def _lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _blue_cmap(val: float) -> tuple[int, int, int]:
    stops = [
        (0.00, (241, 245, 249)),
        (0.25, (191, 219, 254)),
        (0.50, (96, 165, 250)),
        (0.75, (37, 99, 235)),
        (1.00, (30, 58, 138)),
    ]
    for i in range(len(stops) - 1):
        v0, c0 = stops[i]
        v1, c1 = stops[i + 1]
        if val <= v1:
            return _lerp_color(c0, c1, (val - v0) / (v1 - v0))
    return stops[-1][1]


def make_fig1_architecture() -> None:
    W, H = 1000, 420
    img, draw = _canvas(W, H)
    f_title = _font(18, bold=True)
    f_box_t = _font(13, bold=True)
    f_box_s = _font(11)
    f_note = _font(10)

    _draw_centered(draw, W * SCALE // 2, 32 * SCALE, "Group 2 Document Similarity Screening Pipeline", f_title, "#0F172A")

    stages = [
        ("1. Document\nIngestion", "TXT (UTF-8/CP1252)\nPDF (pypdf)\nDOCX (para + tables)", "#EFF6FF", "#1D4ED8"),
        ("2. Preprocessing\nPipeline", "NFKC + Lowercase\nAlphanum Tokenizer\nStop Words + Porter", "#F0FDFA", "#0F766E"),
        ("3. Vectorization\n& Similarity", "TF-IDF (1-2 gram)\nSublinear TF Scaling\nPairwise Cosine Matrix", "#EEF2FF", "#4338CA"),
        ("4. Ranking &\nPassage Overlap", "Configurable Threshold\n5-gram Jaccard/Window\nQuote/Citation Flag", "#FFFBEB", "#B45309"),
        ("5. Human Review\n& Exports", "Interactive Heatmap\nHighlighted Spans\nJSON / CSV / MD", "#F8FAFC", "#334155"),
    ]

    box_w = 166
    box_h = 168
    gap = 24
    start_x = (W - (5 * box_w + 4 * gap)) // 2
    y0 = 105

    for idx, (title, body, fill, border) in enumerate(stages):
        x0 = start_x + idx * (box_w + gap)
        x1 = x0 + box_w
        y1 = y0 + box_h
        draw.rounded_rectangle(
            [x0 * SCALE, y0 * SCALE, x1 * SCALE, y1 * SCALE],
            radius=12 * SCALE,
            fill=fill,
            outline=border,
            width=2 * SCALE,
        )
        # Header band
        draw.rounded_rectangle(
            [x0 * SCALE, y0 * SCALE, x1 * SCALE, (y0 + 54) * SCALE],
            radius=12 * SCALE,
            fill=border,
        )
        draw.rectangle(
            [x0 * SCALE, (y0 + 40) * SCALE, x1 * SCALE, (y0 + 54) * SCALE],
            fill=border,
        )
        t_lines = title.split("\n")
        for li, line in enumerate(t_lines):
            _draw_centered(draw, (x0 + box_w // 2) * SCALE, (y0 + 18 + li * 17) * SCALE, line, f_box_t, "#FFFFFF")

        b_lines = body.split("\n")
        for li, line in enumerate(b_lines):
            _draw_centered(draw, (x0 + box_w // 2) * SCALE, (y0 + 82 + li * 22) * SCALE, line, f_box_s, "#1E293B")

        if idx < 4:
            ax0 = x1 + 2
            ax1 = x1 + gap - 2
            ay = y0 + box_h // 2
            draw.line([(ax0 * SCALE, ay * SCALE), ((ax1 - 6) * SCALE, ay * SCALE)], fill="#475569", width=3 * SCALE)
            draw.polygon(
                [
                    (ax1 * SCALE, ay * SCALE),
                    ((ax1 - 8) * SCALE, (ay - 6) * SCALE),
                    ((ax1 - 8) * SCALE, (ay + 6) * SCALE),
                ],
                fill="#475569",
            )

    # Bottom parallel baseline + ethics bar
    draw.rounded_rectangle(
        [start_x * SCALE, 305 * SCALE, (start_x + 5 * box_w + 4 * gap) * SCALE, 355 * SCALE],
        radius=8 * SCALE,
        fill="#FEF3C7",
        outline="#D97706",
        width=2 * SCALE,
    )
    _draw_centered(
        draw,
        W * SCALE // 2,
        330 * SCALE,
        "Responsible-Use Safeguard: Local-only execution | Similarity = potential overlap (not misconduct verdict) | Mandatory human review",
        f_box_s,
        "#78350F",
    )

    _draw_centered(
        draw,
        W * SCALE // 2,
        390 * SCALE,
        "Source: Group 2 IRS Project implementation (preprocessing.py, ir_engine.py, app.py). Evaluated with evaluate.py and tests/test_ir_engine.py.",
        f_note,
        "#64748B",
    )
    _save(img, RESULTS_DIR / "fig1_system_architecture.png", W, H)


def make_fig2_heatmap(report: dict) -> None:
    names = report["similarity_matrix_proposed"]["names"]
    matrix = report["similarity_matrix_proposed"]["matrix"]
    n = len(names)
    short = [_short_doc(x) for x in names]

    W, H = 920, 810
    img, draw = _canvas(W, H)
    f_title = _font(17, bold=True)
    f_axis = _font(11, bold=True)
    f_val = _font(10, bold=True)
    f_note = _font(10)

    _draw_centered(
        draw,
        (W - 60) * SCALE // 2,
        28 * SCALE,
        "Pairwise Cosine Similarity Matrix (Proposed TF-IDF 1–2 gram, Stemmed)",
        f_title,
        "#0F172A",
    )

    left = 135
    top = 68
    cell = 46
    grid_w = n * cell
    grid_h = n * cell

    for i in range(n):
        for j in range(n):
            val = float(matrix[i][j])
            rgb = _blue_cmap(val)
            x0 = left + j * cell
            y0 = top + i * cell
            draw.rectangle(
                [x0 * SCALE, y0 * SCALE, (x0 + cell) * SCALE, (y0 + cell) * SCALE],
                fill=rgb,
                outline="#FFFFFF",
                width=SCALE,
            )
            txt_color = "#FFFFFF" if val >= 0.55 else "#0F172A"
            _draw_centered(
                draw,
                (x0 + cell // 2) * SCALE,
                (y0 + cell // 2) * SCALE,
                f"{val:.2f}",
                f_val,
                txt_color,
            )

    # Row labels
    for i, label in enumerate(short):
        tw, th = _text_size(draw, label, f_axis)
        draw.text(
            ((left - 10) * SCALE - tw, (top + i * cell + cell // 2) * SCALE - th // 2),
            label,
            font=f_axis,
            fill="#1E293B",
        )

    # Column labels (rotated 40 deg)
    for j, label in enumerate(short):
        tmp = Image.new("RGBA", (140 * SCALE, 36 * SCALE), (255, 255, 255, 0))
        td = ImageDraw.Draw(tmp)
        td.text((4 * SCALE, 8 * SCALE), label, font=f_axis, fill="#1E293B")
        rot = tmp.rotate(45, expand=True, resample=Image.Resampling.BICUBIC)
        px = (left + j * cell + cell // 2) * SCALE - rot.width // 2 + 12 * SCALE
        py = (top + grid_h + 6) * SCALE
        img.paste(rot, (px, py), rot)

    # Colorbar
    cb_x = left + grid_w + 32
    cb_w = 24
    steps = 120
    for s in range(steps):
        t = 1.0 - s / (steps - 1)
        y_a = top + int(s * grid_h / steps)
        y_b = top + int((s + 1) * grid_h / steps) + 1
        draw.rectangle(
            [cb_x * SCALE, y_a * SCALE, (cb_x + cb_w) * SCALE, y_b * SCALE],
            fill=_blue_cmap(t),
        )
    draw.rectangle(
        [cb_x * SCALE, top * SCALE, (cb_x + cb_w) * SCALE, (top + grid_h) * SCALE],
        outline="#334155",
        width=SCALE,
    )
    for tick in [0.0, 0.25, 0.5, 0.75, 1.0]:
        ty = top + int((1.0 - tick) * grid_h)
        draw.text(((cb_x + cb_w + 8) * SCALE, ty * SCALE - 7 * SCALE), f"{tick:.2f}", font=f_axis, fill="#334155")

    _draw_centered(
        draw,
        W * SCALE // 2,
        H * SCALE - 22 * SCALE,
        "Scale: 0.00 (no shared TF-IDF terms) to 1.00 (identical normalized term vector). Diagonal = self-similarity. Source: results/evaluation_results.json.",
        f_note,
        "#64748B",
    )
    _save(img, RESULTS_DIR / "fig2_similarity_heatmap.png", W, H)


def make_fig3_baseline_comparison(report: dict) -> None:
    rows = report["baseline_comparison"]
    W, H = 940, 480
    img, draw = _canvas(W, H)
    f_title = _font(17, bold=True)
    f_label = _font(11, bold=True)
    f_tick = _font(10)
    f_note = _font(10)

    _draw_centered(draw, W * SCALE // 2, 28 * SCALE, "Comparison of Similarity Methods on Sample Corpus (n = 66 pairs)", f_title, "#0F172A")

    left, top, right, bottom = 80, 96, W - 40, H - 108
    plot_w = right - left
    plot_h = bottom - top

    # Grid lines
    for tick in [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]:
        yy = bottom - int(tick * plot_h)
        draw.line([(left * SCALE, yy * SCALE), (right * SCALE, yy * SCALE)], fill="#E2E8F0", width=SCALE)
        tw, th = _text_size(draw, f"{tick:.1f}", f_tick)
        draw.text(((left - 10) * SCALE - tw, yy * SCALE - th // 2), f"{tick:.1f}", font=f_tick, fill="#475569")

    draw.line([(left * SCALE, top * SCALE), (left * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)
    draw.line([(left * SCALE, bottom * SCALE), (right * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)

    metrics = [
        ("Precision\n(t=0.30)", lambda r: r["at_default_threshold"]["precision"], "#1D4ED8"),
        ("Recall\n(t=0.30)", lambda r: r["at_default_threshold"]["recall"], "#0F766E"),
        ("F1-score\n(t=0.30)", lambda r: r["at_default_threshold"]["f1_score"], "#D97706"),
        ("Avg. Precision\n(ranking)", lambda r: r["average_precision"], "#7C3AED"),
    ]

    short_labels = [
        "Baseline A\nJaccard",
        "Baseline B\nRaw TF-IDF",
        "Variant C\nUnigram Stem",
        "Proposed\n1–2g Stem",
    ]

    group_w = plot_w / len(rows)
    bar_w = 32
    bar_gap = 6
    total_bars_w = len(metrics) * bar_w + (len(metrics) - 1) * bar_gap

    for gi, row in enumerate(rows):
        gcx = left + (gi + 0.5) * group_w
        bx_start = gcx - total_bars_w / 2
        for mi, (m_name, getter, color) in enumerate(metrics):
            val = float(getter(row))
            x0 = bx_start + mi * (bar_w + bar_gap)
            x1 = x0 + bar_w
            y1 = bottom
            y0 = bottom - int(val * plot_h)
            draw.rectangle([x0 * SCALE, y0 * SCALE, x1 * SCALE, y1 * SCALE], fill=color)
            _draw_centered(draw, int((x0 + x1) / 2 * SCALE), (y0 - 11) * SCALE, f"{val:.2f}", _font(9, bold=True), "#1E293B")

        for li, line in enumerate(short_labels[gi].split("\n")):
            _draw_centered(draw, int(gcx * SCALE), (bottom + 18 + li * 15) * SCALE, line, f_label, "#1E293B")

    # Legend
    lx = left + 75
    ly = 62
    for m_name, _, color in metrics:
        clean_name = m_name.replace("\n", " ")
        draw.rectangle([lx * SCALE, (ly - 6) * SCALE, (lx + 14) * SCALE, (ly + 8) * SCALE], fill=color)
        draw.text(((lx + 20) * SCALE, (ly - 7) * SCALE), clean_name, font=f_tick, fill="#1E293B")
        lx += 180

    # Y-axis label
    _draw_centered(draw, 30 * SCALE, (top + bottom) * SCALE // 2, "Score", f_label, "#334155")
    _draw_centered(
        draw,
        W * SCALE // 2,
        H * SCALE - 18 * SCALE,
        "All methods achieve 1.00 precision and 0.60 recall at t=0.30; preprocessing raises AP from 0.72 to 0.78. Source: evaluate.py.",
        f_note,
        "#64748B",
    )
    _save(img, RESULTS_DIR / "fig3_baseline_comparison.png", W, H)


def make_fig4_threshold_sweep(report: dict) -> None:
    sweep = report["threshold_sweep_proposed"]
    W, H = 920, 460
    img, draw = _canvas(W, H)
    f_title = _font(17, bold=True)
    f_label = _font(11, bold=True)
    f_tick = _font(10)
    f_note = _font(10)

    _draw_centered(draw, W * SCALE // 2, 28 * SCALE, "Threshold Sensitivity Analysis — Proposed TF-IDF (1–2 gram)", f_title, "#0F172A")

    left, top, right, bottom = 80, 92, W - 45, H - 90
    plot_w = right - left
    plot_h = bottom - top

    for tick in [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]:
        yy = bottom - int(tick * plot_h)
        draw.line([(left * SCALE, yy * SCALE), (right * SCALE, yy * SCALE)], fill="#E2E8F0", width=SCALE)
        tw, th = _text_size(draw, f"{tick:.1f}", f_tick)
        draw.text(((left - 10) * SCALE - tw, yy * SCALE - th // 2), f"{tick:.1f}", font=f_tick, fill="#475569")

    for tick in [0.05, 0.15, 0.30, 0.45, 0.60, 0.75, 0.90]:
        xx = left + int(((tick - 0.05) / 0.90) * plot_w)
        draw.line([(xx * SCALE, bottom * SCALE), (xx * SCALE, (bottom + 5) * SCALE)], fill="#334155", width=SCALE)
        _draw_centered(draw, xx * SCALE, (bottom + 18) * SCALE, f"{tick:.2f}", f_tick, "#475569")

    # Default threshold vertical dashed line at 0.30
    tx = left + int(((0.30 - 0.05) / 0.90) * plot_w)
    for y_step in range(top, bottom, 10):
        draw.line([(tx * SCALE, y_step * SCALE), (tx * SCALE, min(bottom, y_step + 5) * SCALE)], fill="#DC2626", width=2 * SCALE)
    draw.text(((tx + 8) * SCALE, (top + 6) * SCALE), "Default t = 0.30\n(F1 = 0.75, FP = 0)", font=f_tick, fill="#DC2626")

    draw.line([(left * SCALE, top * SCALE), (left * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)
    draw.line([(left * SCALE, bottom * SCALE), (right * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)

    series = [
        ("Precision", "precision", "#1D4ED8"),
        ("Recall", "recall", "#0F766E"),
        ("F1-score", "f1_score", "#D97706"),
    ]
    for name, key, color in series:
        pts = []
        for row in sweep:
            x = left + ((row["threshold"] - 0.05) / 0.90) * plot_w
            y = bottom - row[key] * plot_h
            pts.append((x * SCALE, y * SCALE))
        draw.line(pts, fill=color, width=3 * SCALE)
        for px, py in pts:
            r = 4 * SCALE
            draw.ellipse([px - r, py - r, px + r, py + r], fill=color, outline="#FFFFFF", width=SCALE)

    lx = left + 180
    ly = 60
    for name, _, color in series:
        draw.line([(lx * SCALE, ly * SCALE), ((lx + 24) * SCALE, ly * SCALE)], fill=color, width=4 * SCALE)
        draw.text(((lx + 30) * SCALE, (ly - 7) * SCALE), name, font=f_label, fill="#1E293B")
        lx += 140

    _draw_centered(draw, (left + right) * SCALE // 2, (bottom + 42) * SCALE, "Cosine Similarity Review Threshold (t)", f_label, "#334155")
    _draw_centered(draw, 30 * SCALE, (top + bottom) * SCALE // 2, "Score", f_label, "#334155")
    _draw_centered(
        draw,
        W * SCALE // 2,
        H * SCALE - 18 * SCALE,
        "Optimal F1 plateau spans t = 0.15 to 0.30 (FP = 0, TP = 6, FN = 4). Source: results/threshold_sweep.csv.",
        f_note,
        "#64748B",
    )
    _save(img, RESULTS_DIR / "fig4_threshold_sweep.png", W, H)


def make_fig5_category_scores(report: dict) -> None:
    pairs = report["ranked_pairs"]
    buckets: dict[str, list[float]] = {
        "Exact copy\n(n=1)": [],
        "Near-duplicate\n(n=2)": [],
        "Partial copy\n(n=3)": [],
        "Cited quote\n(neg trap)": [],
        "Same topic\n(neg trap)": [],
        "Paraphrased\n(pos, hard FN)": [],
        "Common phrases\n(neg trap)": [],
        "Unrelated\n(baseline neg)": [],
    }
    for p in pairs:
        a, b = p["document_a"], p["document_b"]
        cat = p["category"]
        s = float(p["similarity"])
        if cat == "exact_copy":
            buckets["Exact copy\n(n=1)"].append(s)
        elif cat == "near_duplicate":
            buckets["Near-duplicate\n(n=2)"].append(s)
        elif cat == "partial_copy":
            buckets["Partial copy\n(n=3)"].append(s)
        elif cat == "paraphrased":
            buckets["Paraphrased\n(pos, hard FN)"].append(s)
        elif "doc06_ir_cited_quote.txt" in (a, b) and a[:5] in ("doc01", "doc02", "doc03", "doc04"):
            buckets["Cited quote\n(neg trap)"].append(s)
        elif "doc07_ir_same_topic.txt" in (a, b) and a[:5] in ("doc01", "doc02", "doc03", "doc04"):
            buckets["Same topic\n(neg trap)"].append(s)
        elif "doc08_ir_common_phrases.txt" in (a, b) and a[:5] in ("doc01", "doc02", "doc03", "doc04"):
            buckets["Common phrases\n(neg trap)"].append(s)
        elif any(x.startswith(("doc10", "doc11", "doc12")) for x in (a, b)):
            buckets["Unrelated\n(baseline neg)"].append(s)

    items = [
        (k, sum(v) / len(v) if v else 0.0, "#1D4ED8" if k.startswith(("Exact", "Near", "Partial")) else ("#DC2626" if k.startswith("Paraphrased") else "#64748B"))
        for k, v in buckets.items()
    ]

    W, H = 940, 460
    img, draw = _canvas(W, H)
    f_title = _font(17, bold=True)
    f_label = _font(11, bold=True)
    f_tick = _font(10)
    f_note = _font(10)

    _draw_centered(draw, W * SCALE // 2, 28 * SCALE, "Mean Cosine Similarity by Document-Pair Category (Proposed TF-IDF)", f_title, "#0F172A")

    left, top, right, bottom = 155, 72, W - 70, H - 72
    plot_w = right - left
    plot_h = bottom - top

    for tick in [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]:
        xx = left + int(tick * plot_w)
        draw.line([(xx * SCALE, top * SCALE), (xx * SCALE, bottom * SCALE)], fill="#E2E8F0", width=SCALE)
        _draw_centered(draw, xx * SCALE, (bottom + 16) * SCALE, f"{tick:.1f}", f_tick, "#475569")

    # Threshold line
    tx = left + int(0.30 * plot_w)
    for y_step in range(top, bottom, 10):
        draw.line([(tx * SCALE, y_step * SCALE), (tx * SCALE, min(bottom, y_step + 5) * SCALE)], fill="#D97706", width=2 * SCALE)
    draw.text(((tx + 6) * SCALE, (top - 16) * SCALE), "Threshold 0.30", font=f_tick, fill="#B45309")

    row_h = plot_h / len(items)
    for idx, (label, val, color) in enumerate(items):
        cy = top + (idx + 0.5) * row_h
        y0 = cy - 13
        y1 = cy + 13
        x1 = left + max(3, int(val * plot_w))
        draw.rectangle([left * SCALE, y0 * SCALE, x1 * SCALE, y1 * SCALE], fill=color)
        draw.text(((x1 + 8) * SCALE, (cy - 7) * SCALE), f"{val:.4f}", font=_font(10, bold=True), fill="#0F172A")
        lines = label.split("\n")
        for li, ln in enumerate(lines):
            tw, th = _text_size(draw, ln, f_tick)
            draw.text(((left - 10) * SCALE - tw, int((cy - 12 + li * 13) * SCALE)), ln, font=f_tick, fill="#1E293B")

    draw.line([(left * SCALE, top * SCALE), (left * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)
    _draw_centered(draw, (left + right) * SCALE // 2, (bottom + 36) * SCALE, "Mean Pairwise Cosine Similarity", f_label, "#334155")
    _draw_centered(
        draw,
        W * SCALE // 2,
        H * SCALE - 16 * SCALE,
        "Blue = detected positive categories; Red = paraphrased positive missed (false negative); Gray = negative/trap categories. Source: evaluate.py.",
        f_note,
        "#64748B",
    )
    _save(img, RESULTS_DIR / "fig5_category_scores.png", W, H)


def make_fig6_positive_vs_negative(report: dict) -> None:
    rows = report["baseline_comparison"]
    W, H = 900, 440
    img, draw = _canvas(W, H)
    f_title = _font(17, bold=True)
    f_label = _font(11, bold=True)
    f_tick = _font(10)
    f_note = _font(10)

    _draw_centered(draw, W * SCALE // 2, 28 * SCALE, "Mean Positive vs. Negative Similarity Scores (Background Noise Reduction)", f_title, "#0F172A")

    left, top, right, bottom = 100, 92, W - 40, H - 96
    plot_w = right - left
    plot_h = bottom - top
    max_y = 0.60

    for tick in [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6]:
        yy = bottom - int((tick / max_y) * plot_h)
        draw.line([(left * SCALE, yy * SCALE), (right * SCALE, yy * SCALE)], fill="#E2E8F0", width=SCALE)
        tw, th = _text_size(draw, f"{tick:.1f}", f_tick)
        draw.text(((left - 10) * SCALE - tw, yy * SCALE - th // 2), f"{tick:.1f}", font=f_tick, fill="#475569")

    draw.line([(left * SCALE, top * SCALE), (left * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)
    draw.line([(left * SCALE, bottom * SCALE), (right * SCALE, bottom * SCALE)], fill="#334155", width=2 * SCALE)

    short_labels = ["Baseline A\nJaccard", "Baseline B\nRaw TF-IDF", "Variant C\nUnigram Stem", "Proposed\n1–2g Stem"]
    group_w = plot_w / len(rows)
    bar_w = 54
    gap = 12

    for gi, row in enumerate(rows):
        gcx = left + (gi + 0.5) * group_w
        pos = float(row["mean_pos_score"])
        neg = float(row["mean_neg_score"])

        # Positive bar
        px0 = gcx - bar_w - gap / 2
        py0 = bottom - int((pos / max_y) * plot_h)
        draw.rectangle([px0 * SCALE, py0 * SCALE, (px0 + bar_w) * SCALE, bottom * SCALE], fill="#1D4ED8")
        _draw_centered(draw, int((px0 + bar_w / 2) * SCALE), (py0 - 11) * SCALE, f"{pos:.3f}", _font(10, bold=True), "#1E3A8A")

        # Negative bar
        nx0 = gcx + gap / 2
        ny0 = bottom - int((neg / max_y) * plot_h)
        draw.rectangle([nx0 * SCALE, ny0 * SCALE, (nx0 + bar_w) * SCALE, bottom * SCALE], fill="#94A3B8")
        _draw_centered(draw, int((nx0 + bar_w / 2) * SCALE), (ny0 - 11) * SCALE, f"{neg:.3f}", _font(10, bold=True), "#334155")

        for li, ln in enumerate(short_labels[gi].split("\n")):
            _draw_centered(draw, int(gcx * SCALE), (bottom + 18 + li * 15) * SCALE, ln, f_label, "#1E293B")

    # Legend
    lx = left + 210
    ly = 60
    draw.rectangle([lx * SCALE, (ly - 6) * SCALE, (lx + 16) * SCALE, (ly + 8) * SCALE], fill="#1D4ED8")
    draw.text(((lx + 24) * SCALE, (ly - 7) * SCALE), "Mean positive pairs (n=10)", font=f_label, fill="#1E293B")
    lx += 240
    draw.rectangle([lx * SCALE, (ly - 6) * SCALE, (lx + 16) * SCALE, (ly + 8) * SCALE], fill="#94A3B8")
    draw.text(((lx + 24) * SCALE, (ly - 7) * SCALE), "Mean negative pairs (n=56)", font=f_label, fill="#1E293B")

    _draw_centered(draw, 32 * SCALE, (top + bottom) * SCALE // 2, "Score", f_label, "#334155")
    _draw_centered(
        draw,
        W * SCALE // 2,
        H * SCALE - 18 * SCALE,
        "Stop-word removal, stemming, and bigrams reduce negative-pair background noise by 3.5x (0.086 to 0.024). Source: evaluate.py.",
        f_note,
        "#64748B",
    )
    _save(img, RESULTS_DIR / "fig6_positive_vs_negative.png", W, H)


def main() -> None:
    report = json.loads(EVAL_JSON.read_text(encoding="utf-8"))
    make_fig1_architecture()
    make_fig2_heatmap(report)
    make_fig3_baseline_comparison(report)
    make_fig4_threshold_sweep(report)
    make_fig5_category_scores(report)
    make_fig6_positive_vs_negative(report)
    print("Generated 6 figures in results/")


if __name__ == "__main__":
    main()
