"""PDF Classifier — inspects each page to choose the best extraction strategy."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import List, Optional

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

logger = logging.getLogger(__name__)


class ExtractorType(str, Enum):
    """Supported extraction strategies recommended per page."""

    PYMUPDF = "PYMUPDF"
    CAMELOT_LATTICE = "CAMELOT_LATTICE"
    CAMELOT_STREAM = "CAMELOT_STREAM"
    PDFPLUMBER = "PDFPLUMBER"
    PADDLEOCR = "PADDLEOCR"
    TABLE_TRANSFORMER = "TABLE_TRANSFORMER"


@dataclass
class PageClassification:
    """Classification metadata for a single PDF page."""

    page_number: int
    has_selectable_text: bool
    is_scanned: bool
    has_tables: bool
    table_has_borders: bool
    has_merged_cells: bool
    num_tables: int
    has_images: bool
    is_complex_layout: bool
    recommended_extractor: ExtractorType
    text_length: int = 0
    image_count: int = 0


class PDFClassifier:
    """Classifies PDF pages using PyMuPDF geometry, text, and table heuristics."""

    def __init__(self, min_text_chars: int = 20) -> None:
        self.min_text_chars = min_text_chars

    def classify_pdf(self, pdf_path: str | Path) -> List[PageClassification]:
        """Classify every page in *pdf_path* (1-indexed page numbers)."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        classifications: List[PageClassification] = []
        with pymupdf.open(str(path)) as doc:
            for idx, page in enumerate(doc, start=1):
                classifications.append(self.classify_page(page, page_number=idx))
        return classifications

    def classify_page(
        self, page: "pymupdf.Page", page_number: int = 1
    ) -> PageClassification:
        """Analyze a single PyMuPDF page and return its :class:`PageClassification`."""
        raw_text = (page.get_text("text") or "").strip()
        text_length = len(raw_text)
        has_selectable_text = text_length >= self.min_text_chars

        images = page.get_images(full=True) or []
        image_count = len(images)
        has_images = image_count > 0

        is_scanned = (not has_selectable_text) and has_images

        drawings = page.get_drawings() or []
        has_grid_lines = self._has_table_borders(drawings)

        num_tables = 0
        has_merged_cells = False
        if has_selectable_text:
            try:
                finder = page.find_tables()
                found_tables = getattr(finder, "tables", []) or []
                num_tables = len(found_tables)
                has_merged_cells = self._detect_merged_cells(found_tables)
            except Exception as exc:  # noqa: BLE001
                logger.debug("PyMuPDF find_tables failed on page %d: %s", page_number, exc)

        # Fallback heuristic: aligned multi-space / tab lines can indicate borderless tables
        if num_tables == 0 and has_selectable_text and self._looks_like_borderless_table(raw_text):
            num_tables = 1

        has_tables = num_tables > 0
        table_has_borders = has_tables and has_grid_lines
        is_complex_layout = (
            has_merged_cells
            or num_tables > 2
            or (has_tables and has_images and text_length > 200)
            or self._is_multi_column(page)
        )

        recommended = self._choose_extractor(
            is_scanned=is_scanned,
            has_tables=has_tables,
            table_has_borders=table_has_borders,
            has_merged_cells=has_merged_cells,
            is_complex_layout=is_complex_layout,
        )

        return PageClassification(
            page_number=page_number,
            has_selectable_text=has_selectable_text,
            is_scanned=is_scanned,
            has_tables=has_tables,
            table_has_borders=table_has_borders,
            has_merged_cells=has_merged_cells,
            num_tables=num_tables,
            has_images=has_images,
            is_complex_layout=is_complex_layout,
            recommended_extractor=recommended,
            text_length=text_length,
            image_count=image_count,
        )

    @staticmethod
    def _has_table_borders(drawings: list) -> bool:
        """Detect whether vector drawings contain horizontal & vertical lines or rectangles."""
        horiz = 0
        vert = 0
        rects = 0
        for d in drawings:
            for item in d.get("items", []):
                kind = item[0]
                if kind == "re":
                    rect = item[1]
                    if getattr(rect, "width", 0) > 10 and getattr(rect, "height", 0) > 5:
                        rects += 1
                elif kind == "l":
                    p1, p2 = item[1], item[2]
                    dx = abs(p1.x - p2.x)
                    dy = abs(p1.y - p2.y)
                    if dy < 2.0 and dx > 15.0:
                        horiz += 1
                    elif dx < 2.0 and dy > 10.0:
                        vert += 1
        return rects >= 2 or (horiz >= 2 and vert >= 2)

    @staticmethod
    def _detect_merged_cells(tables: list) -> bool:
        """Check whether extracted PyMuPDF tables contain None cells typical of spans."""
        for tbl in tables:
            try:
                rows = tbl.extract()
                for row in rows:
                    if row and any(cell is None for cell in row) and any(cell for cell in row):
                        return True
            except Exception:  # noqa: BLE001
                continue
        return False

    @staticmethod
    def _looks_like_borderless_table(raw_text: str) -> bool:
        """Heuristic for borderless tables: multiple lines with >=2 multi-space column gaps."""
        tabular_lines = 0
        for line in raw_text.splitlines():
            parts = [p.strip() for p in line.split("  ") if p.strip()]
            if len(parts) >= 3:
                tabular_lines += 1
        return tabular_lines >= 3

    @staticmethod
    def _is_multi_column(page: "pymupdf.Page") -> bool:
        blocks = page.get_text("blocks") or []
        text_blocks = [b for b in blocks if len(b) >= 5 and str(b[4]).strip()]
        if len(text_blocks) < 4:
            return False
        mid_x = page.rect.width / 2.0
        left = sum(1 for b in text_blocks if b[2] < mid_x + 20)
        right = sum(1 for b in text_blocks if b[0] > mid_x - 20)
        return left >= 2 and right >= 2

    @staticmethod
    def _choose_extractor(
        *,
        is_scanned: bool,
        has_tables: bool,
        table_has_borders: bool,
        has_merged_cells: bool,
        is_complex_layout: bool,
    ) -> ExtractorType:
        if is_scanned:
            return ExtractorType.PADDLEOCR
        if has_tables and has_merged_cells:
            return ExtractorType.TABLE_TRANSFORMER
        if has_tables and table_has_borders:
            return ExtractorType.CAMELOT_LATTICE
        if has_tables and is_complex_layout:
            return ExtractorType.PDFPLUMBER
        if has_tables:
            return ExtractorType.CAMELOT_STREAM
        return ExtractorType.PYMUPDF
