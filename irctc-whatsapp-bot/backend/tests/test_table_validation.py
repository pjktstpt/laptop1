"""Tests for schema-aware table validation."""
from app.extraction.table_validator import TableValidator
from app.extraction.table_extractor import ExtractedTable


def test_valid_pricing_table_passes():
    validator = TableValidator()
    table = ExtractedTable(
        headers=["Category", "Occupancy", "Price"],
        rows=[
            ["Adult", "Double", "15000"],
            ["Adult", "Single", "18000"],
            ["Child", "With Bed", "10000"],
        ],
        bounding_box={},
        page_number=1,
    )
    result = validator.validate_table(table, table_type="pricing")
    assert result.is_valid is True
    assert result.overall_status in ("verified", "warning")


def test_missing_headers_fails_validation():
    validator = TableValidator()
    table = ExtractedTable(
        headers=[],
        rows=[["Adult", "15000"]],
        bounding_box={},
        page_number=1,
    )
    result = validator.validate_table(table, table_type="pricing")
    assert result.is_valid is False
    assert result.overall_status == "failed"
    assert any(i.code == "MISSING_HEADERS" for i in result.issues)


def test_missing_required_column_detected():
    validator = TableValidator()
    table = ExtractedTable(
        headers=["Notes", "Remarks"],
        rows=[["Some note", "Some remark"]],
        bounding_box={},
        page_number=1,
    )
    result = validator.validate_table(table, table_type="pricing")
    assert result.is_valid is False
    assert any(i.code == "MISSING_REQUIRED_COLUMN" for i in result.issues)


def test_empty_rows_detected():
    validator = TableValidator()
    table = ExtractedTable(
        headers=["Category", "Price"],
        rows=[],
        bounding_box={},
        page_number=1,
    )
    result = validator.validate_table(table, table_type="pricing")
    assert result.is_valid is False
    assert any(i.code == "EMPTY_ROWS" for i in result.issues)
