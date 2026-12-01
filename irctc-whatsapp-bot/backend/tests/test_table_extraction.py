"""Tests for hybrid table extraction on synthetic PDFs."""
from pathlib import Path

from app.extraction.table_extractor import HybridTableExtractor, ExtractedTable
from app.extraction.table_structure import TableStructureRecognizer

FIXTURES_PDF_DIR = Path(__file__).parent / "fixtures" / "pdfs"


def test_table_extractor_finds_pricing_table():
    extractor = HybridTableExtractor()
    simple_pdf = FIXTURES_PDF_DIR / "test_package_simple.pdf"
    tables = extractor.extract_tables(simple_pdf)
    assert len(tables) >= 1
    all_text = " ".join(
        " ".join(t.headers) + " " + " ".join(" ".join(r) for r in t.rows)
        for t in tables
    )
    assert "15,000" in all_text or "15000" in all_text


def test_table_extractor_finds_itinerary_table():
    extractor = HybridTableExtractor()
    itinerary_pdf = FIXTURES_PDF_DIR / "test_package_itinerary.pdf"
    tables = extractor.extract_tables(itinerary_pdf)
    assert len(tables) >= 1
    all_text = " ".join(
        " ".join(t.headers) + " " + " ".join(" ".join(r) for r in t.rows)
        for t in tables
    )
    assert "Day" in all_text or "Goa" in all_text


def test_table_structure_recognizer_preserves_columns():
    recognizer = TableStructureRecognizer()
    raw = ExtractedTable(
        headers=["Day", "Destination", "Activities", "Hotel"],
        rows=[
            ["1", "Goa", "Arrival & Check-in", "Test Resort"],
            ["2", "North Goa", "Beach Sightseeing", "Test Resort"],
        ],
        bounding_box={"x0": 0, "y0": 0, "x1": 500, "y1": 200},
        page_number=1,
        extraction_method="pdfplumber",
        confidence=0.95,
    )
    structured = recognizer.normalize_table(raw)
    assert structured is not None
    assert len(structured.headers) == 4
    assert len(structured.rows) == 2
