"""Hybrid Table Extractor — Camelot lattice/stream, pdfplumber, PyMuPDF, coordinate fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import pdfplumber

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

from app.extraction.pdf_classifier import ExtractorType, PDFClassifier, PageClassification

logger = logging.getLogger(__name__)


@dataclass
class ExtractedTable:
    """Normalized representation of a raw table extracted from a PDF page."""

    headers: List[str]
    rows: List[List[str]]
    bounding_box: Dict[str, float]
    page_number: int
    table_index: int = 0
    extraction_method: str = "pdfplumber"
    confidence: float = 0.85


class HybridTableExtractor:
    """Extracts tables using a cascading hybrid strategy based on page features."""

    def __init__(self) -> None:
        self.classifier = PDFClassifier()

    def extract_tables(
        self,
        pdf_path: str | Path,
        page_classifications: Optional[List[PageClassification]] = None,
        pages: Optional[List[int]] = None,
    ) -> List[ExtractedTable]:
        """Extract all tables from *pdf_path* (optionally filtered by 1-indexed *pages*)."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        if page_classifications is None:
            page_classifications = self.classifier.classify_pdf(path)

        all_tables: List[ExtractedTable] = []
        for cls in page_classifications:
            if pages is not None and cls.page_number not in pages:
                continue
            if cls.is_scanned:
                continue
            page_tables = self.extract_from_page(path, cls.page_number, classification=cls)
            all_tables.extend(page_tables)

        return all_tables

    def extract_from_page(
        self,
        pdf_path: str | Path,
        page_number: int,
        classification: Optional[PageClassification] = None,
    ) -> List[ExtractedTable]:
        """Extract tables from a single 1-indexed *page_number*."""
        path = Path(pdf_path)

        # 1. Try Camelot when available and recommended
        if classification is None or classification.table_has_borders or (
            classification.recommended_extractor == ExtractorType.CAMELOT_LATTICE
        ):
            tables = self._try_camelot(path, page_number, flavor="lattice")
            if tables:
                return tables

        if classification is not None and (
            classification.recommended_extractor == ExtractorType.CAMELOT_STREAM
            or (classification.has_tables and not classification.table_has_borders)
        ):
            tables = self._try_camelot(path, page_number, flavor="stream")
            if tables:
                return tables

        # 2. pdfplumber (bordered first, then text/stream)
        tables = self._try_pdfplumber(
            path,
            page_number,
            bordered=True if classification is None else classification.table_has_borders,
        )
        if tables:
            return tables

        # 3. PyMuPDF built-in table finder
        tables = self._try_pymupdf(path, page_number)
        if tables:
            return tables

        # 4. Coordinate-based clustering fallback for borderless tables
        return self._try_coordinate_clustering(path, page_number)

    # ------------------------------------------------------------------
    # Extraction backends
    # ------------------------------------------------------------------

    @staticmethod
    def _try_camelot(
        path: Path, page_number: int, flavor: str = "lattice"
    ) -> List[ExtractedTable]:
        try:
            import camelot  # type: ignore[import-not-found]
        except ImportError:
            return []

        try:
            tables = camelot.read_pdf(str(path), pages=str(page_number), flavor=flavor)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Camelot (%s) failed on page %d: %s", flavor, page_number, exc)
            return []

        results: List[ExtractedTable] = []
        for idx, tbl in enumerate(tables):
            df = tbl.df
            if df.empty or len(df) < 2:
                continue
            raw_rows = [[str(c).strip() for c in row] for row in df.values.tolist()]
            headers = raw_rows[0]
            rows = [r for r in raw_rows[1:] if any(cell for cell in r)]
            if not rows:
                continue
            bbox = getattr(tbl, "_bbox", (0.0, 0.0, 0.0, 0.0))
            results.append(
                ExtractedTable(
                    headers=headers,
                    rows=rows,
                    bounding_box={
                        "x0": float(bbox[0]),
                        "y0": float(bbox[1]),
                        "x1": float(bbox[2]),
                        "y1": float(bbox[3]),
                    },
                    page_number=page_number,
                    table_index=idx,
                    extraction_method=f"camelot_{flavor}",
                    confidence=round(float(getattr(tbl, "accuracy", 85.0)) / 100.0, 3),
                )
            )
        return results

    @classmethod
    def _try_pdfplumber(
        cls, path: Path, page_number: int, bordered: bool = True
    ) -> List[ExtractedTable]:
        results: List[ExtractedTable] = []
        settings_candidates: List[Dict[str, Any]] = (
            [
                {"vertical_strategy": "lines", "horizontal_strategy": "lines"},
                {"vertical_strategy": "text", "horizontal_strategy": "text"},
            ]
            if bordered
            else [
                {"vertical_strategy": "text", "horizontal_strategy": "text"},
                {"vertical_strategy": "lines", "horizontal_strategy": "lines"},
            ]
        )

        try:
            with pdfplumber.open(str(path)) as pdf:
                if page_number < 1 or page_number > len(pdf.pages):
                    return []
                page = pdf.pages[page_number - 1]
                for table_settings in settings_candidates:
                    found = page.find_tables(table_settings=table_settings) or []
                    if not found:
                        continue
                    for idx, tbl in enumerate(found):
                        raw = tbl.extract() or []
                        cleaned = cls._clean_raw_matrix(raw)
                        if not cleaned:
                            continue
                        headers, rows = cleaned
                        if not rows:
                            continue
                        bbox = tbl.bbox or (0.0, 0.0, 0.0, 0.0)
                        results.append(
                            ExtractedTable(
                                headers=headers,
                                rows=rows,
                                bounding_box={
                                    "x0": float(bbox[0]),
                                    "y0": float(bbox[1]),
                                    "x1": float(bbox[2]),
                                    "y1": float(bbox[3]),
                                },
                                page_number=page_number,
                                table_index=idx,
                                extraction_method="pdfplumber",
                                confidence=0.9 if table_settings["vertical_strategy"] == "lines" else 0.78,
                            )
                        )
                    if results:
                        break
        except Exception as exc:  # noqa: BLE001
            logger.debug("pdfplumber failed on page %d: %s", page_number, exc)
        return results

    @classmethod
    def _try_pymupdf(cls, path: Path, page_number: int) -> List[ExtractedTable]:
        results: List[ExtractedTable] = []
        try:
            with pymupdf.open(str(path)) as doc:
                if page_number < 1 or page_number > len(doc):
                    return []
                page = doc[page_number - 1]
                finder = page.find_tables()
                for idx, tbl in enumerate(getattr(finder, "tables", []) or []):
                    raw = tbl.extract() or []
                    cleaned = cls._clean_raw_matrix(raw)
                    if not cleaned:
                        continue
                    headers, rows = cleaned
                    if not rows:
                        continue
                    bbox = getattr(tbl, "bbox", (0.0, 0.0, 0.0, 0.0))
                    results.append(
                        ExtractedTable(
                            headers=headers,
                            rows=rows,
                            bounding_box={
                                "x0": float(bbox[0]),
                                "y0": float(bbox[1]),
                                "x1": float(bbox[2]),
                                "y1": float(bbox[3]),
                            },
                            page_number=page_number,
                            table_index=idx,
                            extraction_method="pymupdf",
                            confidence=0.82,
                        )
                    )
        except Exception as exc:  # noqa: BLE001
            logger.debug("PyMuPDF find_tables failed on page %d: %s", page_number, exc)
        return results

    @classmethod
    def _try_coordinate_clustering(
        cls, path: Path, page_number: int
    ) -> List[ExtractedTable]:
        """Reconstruct a borderless table by clustering word coordinates into rows/columns."""
        try:
            with pymupdf.open(str(path)) as doc:
                if page_number < 1 or page_number > len(doc):
                    return []
                page = doc[page_number - 1]
                words = page.get_text("words") or []
        except Exception as exc:  # noqa: BLE001
            logger.debug("Coordinate fallback failed on page %d: %s", page_number, exc)
            return []

        if len(words) < 6:
            return []

        # Group words into horizontal lines by y0 proximity
        words_sorted = sorted(words, key=lambda w: (round(w[1] / 5.0), w[0]))
        row_groups: List[List[tuple]] = []
        for w in words_sorted:
            if not row_groups or abs(w[1] - row_groups[-1][0][1]) > 5.0:
                row_groups.append([w])
            else:
                row_groups[-1].append(w)

        # Split each line into column cells separated by large x-gaps (> 14pt)
        tabular_rows: List[List[tuple]] = []
        for grp in row_groups:
            grp.sort(key=lambda w: w[0])
            cells: List[tuple] = []
            cur_words = [grp[0]]
            for prev, nxt in zip(grp, grp[1:]):
                if nxt[0] - prev[2] > 14.0:
                    cells.append(
                        (
                            cur_words[0][0],
                            " ".join(cw[4] for cw in cur_words),
                        )
                    )
                    cur_words = [nxt]
                else:
                    cur_words.append(nxt)
            cells.append((cur_words[0][0], " ".join(cw[4] for cw in cur_words)))
            if len(cells) >= 3:
                tabular_rows.append(cells)

        if len(tabular_rows) < 2:
            return []

        # Cluster x-positions across rows into column buckets
        col_anchors: List[float] = []
        for r in tabular_rows:
            for x, _ in r:
                if not any(abs(x - a) <= 25.0 for a in col_anchors):
                    col_anchors.append(x)
        col_anchors.sort()
        if len(col_anchors) < 2:
            return []

        matrix: List[List[str]] = []
        for r in tabular_rows:
            row_cells = [""] * len(col_anchors)
            for x, txt in r:
                col_idx = min(range(len(col_anchors)), key=lambda i: abs(col_anchors[i] - x))
                row_cells[col_idx] = (row_cells[col_idx] + " " + txt).strip()
            matrix.append(row_cells)

        headers = matrix[0]
        rows = matrix[1:]
        return [
            ExtractedTable(
                headers=headers,
                rows=rows,
                bounding_box={"x0": 0.0, "y0": 0.0, "x1": 0.0, "y1": 0.0},
                page_number=page_number,
                table_index=0,
                extraction_method="coordinate",
                confidence=0.68,
            )
        ]

    @staticmethod
    def _clean_raw_matrix(raw: List[List[Any]]) -> Optional[tuple[List[str], List[List[str]]]]:
        if not raw or len(raw) < 2:
            return None
        cleaned: List[List[str]] = []
        for row in raw:
            norm_row = [
                " ".join(str(cell).split()) if cell is not None else ""
                for cell in row
            ]
            if any(norm_row):
                cleaned.append(norm_row)
        if len(cleaned) < 2:
            return None
        headers = cleaned[0]
        rows = cleaned[1:]
        return headers, rows
