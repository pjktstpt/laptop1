"""Document Parser — orchestrates classification, text/table extraction, OCR, and structure."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.extraction.ocr_engine import OCREngine, OCRResult
from app.extraction.pdf_classifier import ExtractorType, PDFClassifier, PageClassification
from app.extraction.table_extractor import ExtractedTable, HybridTableExtractor
from app.extraction.table_structure import TableStructure, TableStructureRecognizer
from app.extraction.text_extractor import ExtractedText, TextExtractor

logger = logging.getLogger(__name__)


@dataclass
class ParsedPage:
    """All extracted artifacts for a single PDF page."""

    page_number: int
    classification: PageClassification
    text: Optional[ExtractedText] = None
    tables: List[ExtractedTable] = field(default_factory=list)
    ocr_result: Optional[OCRResult] = None
    structured_tables: List[TableStructure] = field(default_factory=list)


@dataclass
class ParsedDocument:
    """Combined extraction output across all pages of a PDF document."""

    file_path: str
    total_pages: int
    pages: List[ParsedPage] = field(default_factory=list)
    all_tables: List[ExtractedTable] = field(default_factory=list)
    structured_tables: List[TableStructure] = field(default_factory=list)
    full_text: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


class DocumentParser:
    """High-level PDF parsing orchestrator combining all extraction engines."""

    def __init__(
        self,
        classifier: Optional[PDFClassifier] = None,
        text_extractor: Optional[TextExtractor] = None,
        table_extractor: Optional[HybridTableExtractor] = None,
        ocr_engine: Optional[OCREngine] = None,
        structure_recognizer: Optional[TableStructureRecognizer] = None,
    ) -> None:
        self.classifier = classifier or PDFClassifier()
        self.text_extractor = text_extractor or TextExtractor()
        self.table_extractor = table_extractor or HybridTableExtractor()
        self.ocr_engine = ocr_engine or OCREngine()
        self.structure_recognizer = structure_recognizer or TableStructureRecognizer()

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        """Classify all pages of *pdf_path* and route each page to appropriate extractors."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        classifications = self.classifier.classify_pdf(path)
        parsed_pages: List[ParsedPage] = []
        all_tables: List[ExtractedTable] = []
        text_parts: List[str] = []

        for cls in classifications:
            pno = cls.page_number
            extracted_text: Optional[ExtractedText] = None
            ocr_result: Optional[OCRResult] = None
            page_tables: List[ExtractedTable] = []

            if cls.is_scanned or cls.recommended_extractor == ExtractorType.PADDLEOCR:
                ocr_result = self.ocr_engine.process_page(path, pno)
                if ocr_result.full_text:
                    text_parts.append(ocr_result.full_text)
            else:
                extracted_text = self.text_extractor.extract_page(path, pno)
                if extracted_text.full_text:
                    text_parts.append(extracted_text.full_text)

                if cls.has_tables or cls.recommended_extractor in (
                    ExtractorType.CAMELOT_LATTICE,
                    ExtractorType.CAMELOT_STREAM,
                    ExtractorType.PDFPLUMBER,
                    ExtractorType.TABLE_TRANSFORMER,
                ):
                    page_tables = self.table_extractor.extract_from_page(
                        path, pno, classification=cls
                    )
                    all_tables.extend(page_tables)

            page_structured = [
                self.structure_recognizer.normalize_table(tbl) for tbl in page_tables
            ]
            parsed_pages.append(
                ParsedPage(
                    page_number=pno,
                    classification=cls,
                    text=extracted_text,
                    tables=page_tables,
                    ocr_result=ocr_result,
                    structured_tables=page_structured,
                )
            )

        merged_structures = self.structure_recognizer.merge_multipage_tables(all_tables)

        return ParsedDocument(
            file_path=str(path),
            total_pages=len(classifications),
            pages=parsed_pages,
            all_tables=all_tables,
            structured_tables=merged_structures,
            full_text="\n\n".join(text_parts),
            metadata={
                "scanned_pages": [p.page_number for p in parsed_pages if p.classification.is_scanned],
                "table_pages": [p.page_number for p in parsed_pages if p.tables],
            },
        )
