"""Functional tests (normal, boundary, and error cases) for the IR engine."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docx import Document

from ir_engine import (
    PreprocessingConfig,
    analyze_corpus,
    compare_documents,
    extract_text,
    format_highlighted_markdown,
    format_screening_markdown,
    make_ngrams,
    passage_matches,
)
from preprocessing import (
    PorterStemmer,
    has_quote_or_citation,
    normalize_text,
    preprocess_tokens,
    split_sentences,
    tokenize_with_spans,
)


def _write_minimal_pdf(path: Path, text: str) -> None:
    """Write a minimal valid PDF 1.4 file with selectable ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1")
        + stream
        + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    path.write_bytes(bytes(out))


class TestPreprocessing(unittest.TestCase):
    def test_normalize_handles_smart_punctuation_and_spaces(self) -> None:
        raw = "  \u201cInformation\u201d\u00a0Retrieval\u2014System\tTest  "
        self.assertEqual(normalize_text(raw), '"information" retrieval system test')

    def test_porter_stemmer_morphological_variants(self) -> None:
        stemmer = PorterStemmer()
        self.assertEqual(stemmer.stem("retrieving"), stemmer.stem("retrieved"))
        self.assertEqual(stemmer.stem("documents"), "document")
        self.assertEqual(stemmer.stem("studies"), "studi")

    def test_stop_word_removal_toggle(self) -> None:
        text = "The system is in the library for students"
        with_sw = preprocess_tokens(text, remove_stopwords=False, use_stemming=False)
        without_sw = preprocess_tokens(text, remove_stopwords=True, use_stemming=False)
        self.assertIn("the", with_sw)
        self.assertNotIn("the", without_sw)
        self.assertIn("library", without_sw)

    def test_split_sentences_respects_abbreviations(self) -> None:
        text = "Dr. Smith studied search models, e.g. TF-IDF. Next we evaluate recall."
        sents = split_sentences(text)
        self.assertEqual(len(sents), 2)
        self.assertTrue(sents[0].startswith("Dr. Smith"))

    def test_quote_and_citation_detection(self) -> None:
        self.assertTrue(has_quote_or_citation('As noted, "information retrieval systems rank documents" (Smith, 2024).'))
        self.assertTrue(has_quote_or_citation("Prior work reports high recall [12]."))
        self.assertFalse(has_quote_or_citation("This sentence has no quotation or citation marker."))

    def test_token_spans_match_original_text(self) -> None:
        text = "TF-IDF weights, cosine similarity!"
        for tok, start, end in tokenize_with_spans(text):
            self.assertEqual(text[start:end].lower(), tok)


class TestIREngineNormalCases(unittest.TestCase):
    def setUp(self) -> None:
        self.doc_a = (
            "Information retrieval finds relevant documents inside large collections. "
            "TF-IDF weights emphasize distinctive terms across the indexed corpus. "
            "Cosine similarity compares normalized vectors regardless of essay length."
        )
        self.doc_exact = self.doc_a
        self.doc_partial = (
            "User interfaces improve exploration for university library visitors. "
            "TF-IDF weights emphasize distinctive terms across the indexed corpus. "
            "Interactive dashboards allow instructors to export structured review notes."
        )
        self.doc_unrelated = (
            "Myocardial cells contract rhythmically to pump oxygenated blood. "
            "Coronary arteries nourish cardiac muscle tissue during diastole."
        )

    def test_exact_copy_similarity_is_one(self) -> None:
        analysis = analyze_corpus(
            {"a.txt": self.doc_a, "b.txt": self.doc_exact, "c.txt": self.doc_unrelated},
            threshold=0.30,
        )
        top = analysis["pairs"][0]
        self.assertEqual({top["document_a"], top["document_b"]}, {"a.txt", "b.txt"})
        self.assertAlmostEqual(top["similarity"], 1.0, places=4)
        self.assertTrue(top["above_threshold"])

    def test_ordering_exact_above_partial_above_unrelated(self) -> None:
        pairs = compare_documents(
            {
                "source.txt": self.doc_a,
                "exact.txt": self.doc_exact,
                "partial.txt": self.doc_partial,
                "unrelated.txt": self.doc_unrelated,
            },
            threshold=0.25,
        )
        score_map = {
            frozenset((p["document_a"], p["document_b"])): p["similarity"]
            for p in pairs
        }
        s_exact = score_map[frozenset(("source.txt", "exact.txt"))]
        s_partial = score_map[frozenset(("source.txt", "partial.txt"))]
        s_unrel = score_map[frozenset(("source.txt", "unrelated.txt"))]
        self.assertGreater(s_exact, s_partial)
        self.assertGreater(s_partial, s_unrel)

    def test_passage_matches_and_highlighting(self) -> None:
        matches = passage_matches(self.doc_a, self.doc_partial, n=5, min_jaccard=0.50)
        self.assertGreaterEqual(len(matches), 1)
        m = matches[0]
        self.assertEqual(m["overlap"], 1.0)
        self.assertTrue(m["spans_a"])
        highlighted = format_highlighted_markdown(m["sentence_a"], m["spans_a"])
        self.assertIn(":orange-background[", highlighted)

    def test_sliding_window_mode(self) -> None:
        matches = passage_matches(
            self.doc_a,
            self.doc_partial,
            n=4,
            min_jaccard=0.15,
            mode="window",
            window_size=18,
            window_step=6,
        )
        self.assertGreaterEqual(len(matches), 1)

    def test_markdown_report_contains_responsible_use_notice(self) -> None:
        analysis = analyze_corpus({"a.txt": self.doc_a, "b.txt": self.doc_exact})
        md = format_screening_markdown(analysis)
        self.assertIn("Responsible-use notice", md)
        self.assertIn("human review", md)


class TestExtractionAndErrorCases(unittest.TestCase):
    def test_txt_pdf_docx_extraction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            txt_file = tmp_path / "sample.txt"
            txt_file.write_text("Plain text academic sample.", encoding="utf-8")
            self.assertEqual(extract_text(txt_file), "Plain text academic sample.")

            latin_file = tmp_path / "latin.txt"
            latin_file.write_bytes("Caf\xe9 retrieval study.".encode("cp1252"))
            self.assertIn("retrieval study", extract_text(latin_file))

            docx_file = tmp_path / "sample.docx"
            doc = Document()
            doc.add_paragraph("DOCX paragraph content.")
            table = doc.add_table(rows=1, cols=1)
            table.cell(0, 0).text = "DOCX table cell content."
            doc.save(str(docx_file))
            extracted_docx = extract_text(docx_file)
            self.assertIn("DOCX paragraph content.", extracted_docx)
            self.assertIn("DOCX table cell content.", extracted_docx)

            pdf_file = tmp_path / "sample.pdf"
            _write_minimal_pdf(pdf_file, "Selectable PDF retrieval text.")
            self.assertIn("Selectable PDF retrieval text.", extract_text(pdf_file))

    def test_boundary_single_or_empty_documents(self) -> None:
        self.assertEqual(compare_documents({"only.txt": "hello world"}), [])
        with self.assertRaises(ValueError):
            analyze_corpus({"only.txt": "hello world"})
        with self.assertRaises(ValueError):
            analyze_corpus({"a.txt": "   ", "b.txt": ""})

        # One empty doc beside a valid doc warns gracefully instead of crashing.
        res = analyze_corpus({"empty.txt": "", "valid.txt": "Information retrieval ranking system."})
        self.assertEqual(res["pairs"][0]["similarity"], 0.0)
        self.assertTrue(res["stats"]["warnings"])

    def test_unsupported_missing_and_corrupt_files(self) -> None:
        with self.assertRaises(FileNotFoundError):
            extract_text("does_not_exist_12345.txt")
        with tempfile.TemporaryDirectory() as tmp:
            bad_ext = Path(tmp) / "archive.zip"
            bad_ext.write_bytes(b"PK")
            with self.assertRaises(ValueError):
                extract_text(bad_ext)

            bad_pdf = Path(tmp) / "broken.pdf"
            bad_pdf.write_bytes(b"not a real pdf")
            with self.assertRaises(ValueError):
                extract_text(bad_pdf)

    def test_invalid_config_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            PreprocessingConfig(ngram_min=3, ngram_max=1).validate()
        with self.assertRaises(ValueError):
            PreprocessingConfig(min_jaccard=1.5).validate()
        with self.assertRaises(ValueError):
            analyze_corpus({"a.txt": "foo bar", "b.txt": "bar baz"}, threshold=1.2)

    def test_ngrams_short_sequence_and_markdown_escape(self) -> None:
        self.assertEqual(make_ngrams(["one", "two"], n=5), set())
        escaped = format_highlighted_markdown("array[0] * 2", [(0, 8)])
        self.assertIn("\\[0\\]", escaped)


if __name__ == "__main__":
    unittest.main()
