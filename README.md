# Group 2: Academic Document Similarity Screening System

An offline, reproducible Information Retrieval Systems (IRS) application built with Python and Streamlit for **academic text-similarity screening and passage-overlap analysis**.

> **Responsible-use notice:** Similarity scores indicate *potential lexical overlap* only. They do **not** prove plagiarism, intent, or academic misconduct. All flagged document pairs and highlighted passages require qualified human review. Uploaded documents are processed strictly locally and are never sent to external services.

---

## Features

- **Multi-format document ingestion:** Plain text (`.txt` with UTF-8/CP1252 fallback), PDF (`.pdf` with selectable text via `pypdf`), and Word documents (`.docx` paragraphs and table cells via `python-docx`).
- **Transparent, offline preprocessing pipeline (`preprocessing.py`):**
  - Unicode NFKC normalization and typographic quote/dash cleanup
  - Lowercase folding and alphanumeric tokenization
  - Configurable English stop-word removal (`scikit-learn`'s built-in 318-word list)
  - Configurable pure-Python Porter (1980) stemming (zero external downloads required)
  - Abbreviation-aware sentence segmentation and character-offset token tracking
  - Informational quotation/inline-citation marker detection (never auto-excludes text)
- **Document-level similarity (`ir_engine.py`):**
  - `TfidfVectorizer` with configurable n-gram range (`1–1`, `1–2`, `1–3`) and sublinear TF scaling
  - Pairwise cosine similarity matrix and ranked pair list with configurable threshold
  - Token-set Jaccard baseline computed alongside cosine similarity
- **Passage-level overlap & highlighting:**
  - Sentence-level or sliding-window n-gram overlap (configurable `n` and minimum Jaccard)
  - Jaccard overlap and containment scores
  - Native inline span highlighting directly on original document text
  - Quote/citation marker badges to aid responsible reviewer judgment
- **Interactive Streamlit interface (`app.py`):**
  - One-click **Sample corpus** demonstration (plus optional DOCX/PDF format demos)
  - Multi-file upload for custom assignments
  - Interactive Apache ECharts similarity matrix **heatmap**, top-pairs bar chart, and method-comparison chart
  - Downloadable **JSON**, **CSV**, and **Markdown** screening reports
  - Dual light/dark theme via `.streamlit/config.toml`
- **Reproducible evaluation & testing:**
  - `evaluate.py` compares 4 methods against a 12-document (66-pair) labeled corpus, runs a threshold sweep (0.05–0.95), evaluates sentence vs. sliding-window passage matching, records timing & environment metadata, and writes JSON/CSV artifacts to `results/`.
  - `tests/test_ir_engine.py` verifies normal, boundary, and error cases with Python's built-in `unittest`.

---

## Project Structure

```text
Group2_IR_Project/
├── .streamlit/
│   └── config.toml                # Light/dark theme configuration
├── docs/
│   ├── Group2_IR_Project_Report.docx
│   └── Group2_IR_Project_Report.pdf
├── results/                       # Generated evaluation tables & charts
│   ├── evaluation_results.json
│   ├── baseline_comparison.csv
│   ├── threshold_sweep.csv
│   ├── ranked_pairs_proposed.csv
│   └── fig1_*.png ... fig6_*.png
├── sample_data/                   # Non-confidential original sample corpus
│   ├── corpus_manifest.json       # Metadata, license, and ground-truth labels
│   ├── doc01_ir_source.txt ... doc12_agriculture_unrelated.txt
│   └── format_demos/
│       ├── demo_ir_submission.docx
│       └── demo_ir_submission.pdf
├── tests/
│   └── test_ir_engine.py          # 16 unit tests (normal, boundary, error)
├── app.py                         # Streamlit interactive dashboard
├── preprocessing.py               # Normalization, tokenization, Porter stemmer
├── ir_engine.py                   # TF-IDF, cosine, Jaccard, passage matching
├── evaluate.py                    # Comparative evaluation & benchmarking
├── generate_charts.py             # Reproducible report figures (Pillow)
├── generate_report.py             # Automated DOCX + PDF report builder
├── requirements.txt               # Python package dependencies
├── results.json                   # Top-level copy of evaluation summary
└── README.md
```

---

## Setup & Installation

**Prerequisites:** Python 3.10 or later (tested on Python 3.14.11).

```powershell
# 1. Create and activate a virtual environment (recommended)
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
```

On macOS/Linux:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## Running the Application

```powershell
streamlit run app.py
```

Open the local URL displayed in the terminal (default `http://localhost:8501`).

### Quick Demonstration Walkthrough

1. Leave **Document source** set to **Sample corpus** in the sidebar.
2. Inspect the **Similarity matrix** tab to view the 12 × 12 heatmap and top ranked pairs relative to the threshold line (`0.30` by default).
3. Switch to **Ranked pairs & passages** to inspect highlighted matches for:
   - `doc01_ir_source.txt` vs `doc02_ir_exact_copy.txt` (exact duplicate, similarity `1.00`)
   - `doc01_ir_source.txt` vs `doc04_ir_partial_copy.txt` (copied paragraphs highlighted)
   - `doc01_ir_source.txt` vs `doc06_ir_cited_quote.txt` (quoted excerpt flagged with a **Quote / citation marker** badge)
   - `doc01_ir_source.txt` vs `doc05_ir_paraphrased.txt` (demonstrates lexical false-negative limitation)
4. Toggle **Remove English stop words**, **Apply Porter stemming**, or **TF-IDF n-gram range**, or switch to **Method comparison** to observe baseline vs. proposed differences live.
5. Switch to **Upload files** to test `.txt`, `.pdf`, and `.docx` files (for example, `sample_data/format_demos/demo_ir_submission.docx` and `.pdf` alongside `sample_data/doc01_ir_source.txt`).
6. Open **Stats & export** to download JSON, CSV, or Markdown screening reports.

---

## Running Tests & Evaluation

```powershell
# Functional tests (normal, boundary, error cases)
python -m unittest discover -s tests -v

# Comparative evaluation & benchmarking
python evaluate.py

# Regenerate publication figures in results/
python generate_charts.py
```

### Summary of Measured Results (Sample Corpus: 12 docs, 66 pairs, 10 positive)

| Method | Precision (t=0.30) | Recall (t=0.30) | F1 (t=0.30) | Avg. Precision | Mean Pos | Mean Neg | Runtime (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline A: Token-Set Jaccard | 1.0000 | 0.6000 | 0.7500 | 0.8335 | 0.3876 | 0.0367 | 18.78 |
| Baseline B: Raw TF-IDF (unigram) | 1.0000 | 0.6000 | 0.7500 | 0.7229 | 0.4781 | 0.0855 | 11.82 |
| Variant C: Preprocessed TF-IDF (unigram) | 1.0000 | 0.6000 | 0.7500 | 0.7814 | 0.4489 | 0.0474 | 30.57 |
| Proposed: Preprocessed TF-IDF (1–2 gram) | 1.0000 | 0.6000 | 0.7500 | 0.7814 | 0.3747 | 0.0241 | 28.64 |

All four lexical methods detected 100% of exact, near-duplicate, and partial copies (`TP=6, FP=0, TN=56`) and missed all 4 heavily paraphrased pairs (`FN=4`), demonstrating the classic semantic blind spot of lexical similarity. Preprocessing reduced mean negative-pair noise from `0.0855` (raw TF-IDF) to `0.0241` (proposed 1–2 gram TF-IDF).

---

## Sample Corpus Documentation

- **Source:** Authored originally for this assignment (`sample_data/`); no confidential student or employee records are used.
- **License:** CC0-1.0 / educational use within Group 2 IRS project.
- **Size & Format:** 12 English UTF-8 `.txt` essays (~136–188 tokens each) producing 66 unordered pairs (10 labeled positive, 56 labeled negative), plus 2 format-demo files (`.docx` and `.pdf`) in `sample_data/format_demos/`.
- **Categories Covered:** Exact copy, near-duplicate, partial/mosaic copy, heavy paraphrase (hard false-negative test), properly cited quotation (false-positive trap), independent same-topic essay (false-positive trap), boilerplate academic phrases (false-positive trap), related CS topic (databases), and 3 unrelated topics (cardiology, renewable energy, agriculture).
- **Limitations:** Small synthetic English-only benchmark designed for controlled evaluation and failure-mode analysis rather than large-scale statistical generalization. Scanned image-only PDFs require OCR before extraction.

---

## Known Limitations

- **Paraphrasing:** Lexical TF-IDF and n-gram overlap cannot reliably match heavily paraphrased passages that replace terms with synonyms.
- **Quotations & Common Phrases:** Properly attributed quotes and standard academic phrases increase raw overlap; reviewers must verify context and citations.
- **Short Documents & Small Corpora:** IDF weights estimated from very small corpora are noisier than weights from large institutional collections.
- **OCR:** Image-only PDFs and encrypted PDFs cannot be extracted without preprocessing.

---

## Acknowledgements

Built using [Streamlit](https://streamlit.io/), [scikit-learn](https://scikit-learn.org/), [NumPy](https://numpy.org/), [pandas](https://pandas.pydata.org/), [pypdf](https://pypdf.readthedocs.io/), [python-docx](https://python-docx.readthedocs.io/), and [Pillow](https://python-pillow.org/). Pure-Python stemmer implements the Porter (1980) suffix-stripping algorithm.
