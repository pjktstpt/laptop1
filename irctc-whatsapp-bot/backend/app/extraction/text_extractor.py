"""Text Extractor — extracts text blocks with layout & reading order via PyMuPDF."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

logger = logging.getLogger(__name__)


@dataclass
class TextBlock:
    """Single positioned text block on a page."""

    text: str
    bbox: Dict[str, float]
    block_number: int
    column: int = 0
    font_size: Optional[float] = None
    is_heading: bool = False


@dataclass
class ExtractedText:
    """Extracted text content and block positions for a single page."""

    page_number: int
    full_text: str
    blocks: List[TextBlock] = field(default_factory=list)
    source_method: str = "pymupdf"
    is_multi_column: bool = False


class TextExtractor:
    """Extracts text from PDF pages while preserving multi-column reading order."""

    def extract_pdf(self, pdf_path: str | Path) -> List[ExtractedText]:
        """Extract text from every page in *pdf_path*."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        results: List[ExtractedText] = []
        with pymupdf.open(str(path)) as doc:
            for idx, page in enumerate(doc, start=1):
                results.append(self.extract_from_page(page, page_number=idx))
        return results

    def extract_page(self, pdf_path: str | Path, page_number: int) -> ExtractedText:
        """Extract text from a specific 1-indexed *page_number* in *pdf_path*."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        with pymupdf.open(str(path)) as doc:
            if page_number < 1 or page_number > len(doc):
                raise IndexError(
                    f"Page {page_number} out of range for {path} (1..{len(doc)})"
                )
            return self.extract_from_page(doc[page_number - 1], page_number=page_number)

    def extract_from_page(
        self, page: "pymupdf.Page", page_number: int = 1
    ) -> ExtractedText:
        """Extract positioned text blocks from a PyMuPDF Page object."""
        page_dict = page.get_text("dict") or {}
        raw_blocks = page_dict.get("blocks", [])
        page_width = float(page.rect.width) if page.rect else 595.0
        mid_x = page_width / 2.0

        extracted_blocks: List[TextBlock] = []
        font_sizes: List[float] = []

        for idx, blk in enumerate(raw_blocks):
            if blk.get("type", 0) != 0:  # skip image blocks
                continue

            lines_text: List[str] = []
            block_sizes: List[float] = []
            for line in blk.get("lines", []):
                span_texts: List[str] = []
                for span in line.get("spans", []):
                    t = span.get("text", "")
                    if t:
                        span_texts.append(t)
                    sz = span.get("size")
                    if isinstance(sz, (int, float)) and sz > 0:
                        block_sizes.append(float(sz))
                line_str = "".join(span_texts).strip()
                if line_str:
                    lines_text.append(line_str)

            text = "\n".join(lines_text).strip()
            if not text:
                continue

            x0, y0, x1, y1 = (float(c) for c in blk.get("bbox", (0, 0, 0, 0)))
            avg_size = sum(block_sizes) / len(block_sizes) if block_sizes else None
            if avg_size is not None:
                font_sizes.append(avg_size)

            extracted_blocks.append(
                TextBlock(
                    text=text,
                    bbox={"x0": x0, "y0": y0, "x1": x1, "y1": y1},
                    block_number=idx,
                    font_size=round(avg_size, 2) if avg_size is not None else None,
                )
            )

        body_size = sorted(font_sizes)[len(font_sizes) // 2] if font_sizes else 11.0
        for b in extracted_blocks:
            if b.font_size is not None and b.font_size >= body_size * 1.2:
                b.is_heading = True

        # Detect multi-column layout and sort in natural reading order
        left_cols = [b for b in extracted_blocks if b.bbox["x1"] <= mid_x + 15]
        right_cols = [b for b in extracted_blocks if b.bbox["x0"] >= mid_x - 15]
        is_multi_column = len(left_cols) >= 2 and len(right_cols) >= 2

        if is_multi_column:
            for b in extracted_blocks:
                if b.bbox["x0"] >= mid_x - 15 and b.bbox["x1"] > mid_x + 15:
                    b.column = 1
                else:
                    b.column = 0
            extracted_blocks.sort(key=lambda b: (b.column, b.bbox["y0"], b.bbox["x0"]))
        else:
            extracted_blocks.sort(key=lambda b: (b.bbox["y0"], b.bbox["x0"]))

        full_text = "\n\n".join(b.text for b in extracted_blocks)
        return ExtractedText(
            page_number=page_number,
            full_text=full_text,
            blocks=extracted_blocks,
            source_method="pymupdf",
            is_multi_column=is_multi_column,
        )
