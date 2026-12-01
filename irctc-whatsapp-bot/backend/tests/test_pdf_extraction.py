"""Tests for PDF classifier, text extractor, and data normalizer."""
from pathlib import Path

from app.extraction.pdf_classifier import PDFClassifier
from app.extraction.text_extractor import TextExtractor
from app.extraction.data_normalizer import DataNormalizer
from app.extraction.table_extractor import ExtractedTable

FIXTURES_PDF_DIR = Path(__file__).parent / "fixtures" / "pdfs"


def test_pdf_classifier_text_based_vs_scanned():
    classifier = PDFClassifier()
    simple_pdf = FIXTURES_PDF_DIR / "test_package_simple.pdf"
    scanned_pdf = FIXTURES_PDF_DIR / "test_package_scanned.pdf"

    assert simple_pdf.exists()
    assert scanned_pdf.exists()

    simple_pages = classifier.classify_pdf(simple_pdf)
    assert len(simple_pages) == 2
    assert simple_pages[0].has_selectable_text is True
    assert simple_pages[0].is_scanned is False

    scanned_pages = classifier.classify_pdf(scanned_pdf)
    assert len(scanned_pages) >= 1
    assert scanned_pages[0].is_scanned is True


def test_text_extractor_reads_synthetic_pdf():
    extractor = TextExtractor()
    simple_pdf = FIXTURES_PDF_DIR / "test_package_simple.pdf"
    pages = extractor.extract_pdf(simple_pdf)
    assert len(pages) == 2
    full_text = "\n".join(b.text for p in pages for b in p.blocks)
    assert "SYNTHETIC TEST DATA" in full_text
    assert "TEST-GOA-001" in full_text


def test_data_normalizer_pricing_indian_format():
    normalizer = DataNormalizer()
    table = ExtractedTable(
        headers=["Category", "Occupancy", "Price (INR)"],
        rows=[
            ["Adult", "Double", "Rs. 15,000/-"],
            ["Adult", "Single", "18000.00"],
            ["Child (5-12 yrs)", "Without Bed", "10,000"],
        ],
        bounding_box={},
        page_number=2,
    )
    prices = normalizer.normalize_pricing_table(table)
    assert len(prices) == 3
    assert float(prices[0].amount) == 15000.0
    assert float(prices[1].amount) == 18000.0
    assert prices[0].source_page == 2
