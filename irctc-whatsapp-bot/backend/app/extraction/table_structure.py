"""Table Structure Recognizer — reconstructs merged cells, multi-row headers, multi-page tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.extraction.table_extractor import ExtractedTable


@dataclass
class TableCell:
    """Single cell within a reconstructed table grid."""

    row: int
    col: int
    row_span: int = 1
    col_span: int = 1
    text: str = ""
    bbox: Optional[Dict[str, float]] = None
    is_header: bool = False


@dataclass
class TableStructure:
    """Normalized table structure supporting merged cells and multi-page spans."""

    headers: List[str]
    rows: List[List[str]]
    cells: List[TableCell] = field(default_factory=list)
    num_rows: int = 0
    num_cols: int = 0
    has_merged_cells: bool = False
    page_numbers: List[int] = field(default_factory=list)
    merged_header_rows: int = 1


class TableStructureRecognizer:
    """Reconstructs clean rectangular grids from complex or multi-page PDF tables."""

    def normalize_table(self, table: ExtractedTable) -> TableStructure:
        """Normalize an :class:`ExtractedTable`, handling merged/empty cells & multi-row headers."""
        raw_headers = list(table.headers)
        raw_rows = [list(r) for r in table.rows]
        num_cols = max(
            [len(raw_headers)] + [len(r) for r in raw_rows] + [1]
        )

        # Pad ragged rows
        headers = raw_headers + [""] * (num_cols - len(raw_headers))
        padded_rows = [r + [""] * (num_cols - len(r)) for r in raw_rows]

        # Detect merged-cell patterns (empty cells where adjacent horizontal/vertical value applies)
        has_merged = any(cell == "" for cell in headers) or any(
            cell == "" for row in padded_rows for cell in row
        )

        # Detect multi-row headers: if headers contain blanks AND first data row is non-numeric subheaders
        merged_header_rows = 1
        if padded_rows and self._is_subheader_row(headers, padded_rows[0]):
            sub = padded_rows.pop(0)
            headers = self._merge_header_rows(headers, sub)
            merged_header_rows = 2

        # Forward-fill empty header cells if parent spanned columns
        for c in range(1, num_cols):
            if not headers[c] and headers[c - 1]:
                headers[c] = f"{headers[c - 1]}_{c + 1}"

        # Forward-fill vertical merged cells in the first label column when row has other populated values
        cleaned_rows: List[List[str]] = []
        for idx, row in enumerate(padded_rows):
            filled = list(row)
            if idx > 0 and not filled[0] and any(filled[1:]):
                filled[0] = cleaned_rows[-1][0]
            cleaned_rows.append(filled)

        cells: List[TableCell] = []
        for c_idx, h in enumerate(headers):
            cells.append(TableCell(row=0, col=c_idx, text=h, is_header=True))
        for r_idx, row in enumerate(cleaned_rows, start=1):
            for c_idx, val in enumerate(row):
                cells.append(TableCell(row=r_idx, col=c_idx, text=val, is_header=False))

        return TableStructure(
            headers=headers,
            rows=cleaned_rows,
            cells=cells,
            num_rows=len(cleaned_rows),
            num_cols=num_cols,
            has_merged_cells=has_merged,
            page_numbers=[table.page_number],
            merged_header_rows=merged_header_rows,
        )

    def reconstruct_from_cells(
        self, raw_cells: List[Dict[str, Any]], page_number: int = 1
    ) -> TableStructure:
        """Reconstruct a table grid from raw cell dicts containing bbox/text/spans."""
        if not raw_cells:
            return TableStructure(headers=[], rows=[], page_numbers=[page_number])

        y_centers = sorted({round((c["y0"] + c["y1"]) / 2.0, 1) for c in raw_cells})
        x_starts = sorted({round(c["x0"], 1) for c in raw_cells})

        row_bands = self._cluster_positions(y_centers, tolerance=8.0)
        col_bands = self._cluster_positions(x_starts, tolerance=12.0)
        n_rows = len(row_bands)
        n_cols = len(col_bands)

        grid: List[List[str]] = [["" for _ in range(n_cols)] for _ in range(n_rows)]
        cells: List[TableCell] = []
        has_merged = False

        for cell in raw_cells:
            yc = (cell["y0"] + cell["y1"]) / 2.0
            r_idx = min(range(n_rows), key=lambda i: abs(row_bands[i] - yc))
            c_idx = min(range(n_cols), key=lambda i: abs(col_bands[i] - cell["x0"]))
            row_span = int(cell.get("row_span", 1))
            col_span = int(cell.get("col_span", 1))
            if row_span > 1 or col_span > 1:
                has_merged = True
            text = " ".join(str(cell.get("text", "")).split())
            for dr in range(row_span):
                for dc in range(col_span):
                    rr, cc = r_idx + dr, c_idx + dc
                    if rr < n_rows and cc < n_cols and not grid[rr][cc]:
                        grid[rr][cc] = text
            cells.append(
                TableCell(
                    row=r_idx,
                    col=c_idx,
                    row_span=row_span,
                    col_span=col_span,
                    text=text,
                    bbox={
                        "x0": float(cell["x0"]),
                        "y0": float(cell["y0"]),
                        "x1": float(cell["x1"]),
                        "y1": float(cell["y1"]),
                    },
                    is_header=(r_idx == 0),
                )
            )

        headers = grid[0] if grid else []
        rows = grid[1:] if len(grid) > 1 else []
        return TableStructure(
            headers=headers,
            rows=rows,
            cells=cells,
            num_rows=len(rows),
            num_cols=n_cols,
            has_merged_cells=has_merged,
            page_numbers=[page_number],
        )

    def merge_multipage_tables(
        self, tables: List[ExtractedTable]
    ) -> List[TableStructure]:
        """Merge consecutive-page tables that represent a single table split across pages."""
        if not tables:
            return []

        structures = [self.normalize_table(t) for t in tables]
        merged: List[TableStructure] = [structures[0]]

        for nxt in structures[1:]:
            prev = merged[-1]
            consecutive_pages = (
                nxt.page_numbers[0] == prev.page_numbers[-1] + 1
                and nxt.num_cols == prev.num_cols
            )
            if consecutive_pages and self._headers_compatible(prev.headers, nxt.headers):
                prev.rows.extend(nxt.rows)
                prev.num_rows = len(prev.rows)
                for p in nxt.page_numbers:
                    if p not in prev.page_numbers:
                        prev.page_numbers.append(p)
                prev.has_merged_cells = prev.has_merged_cells or nxt.has_merged_cells
            else:
                merged.append(nxt)

        return merged

    @staticmethod
    def _is_subheader_row(top: List[str], candidate: List[str]) -> bool:
        if any(not h for h in top) and all(
            not any(ch.isdigit() for ch in c) for c in candidate if c
        ):
            return any(c for c in candidate)
        return False

    @staticmethod
    def _merge_header_rows(top: List[str], sub: List[str]) -> List[str]:
        merged: List[str] = []
        last_parent = ""
        for p, s in zip(top, sub):
            if p:
                last_parent = p
            parent = p or last_parent
            if parent and s and parent.lower() != s.lower():
                merged.append(f"{parent} - {s}")
            else:
                merged.append(s or parent)
        return merged

    @staticmethod
    def _cluster_positions(vals: List[float], tolerance: float) -> List[float]:
        clusters: List[float] = []
        for v in vals:
            if not clusters or abs(v - clusters[-1]) > tolerance:
                clusters.append(v)
        return clusters

    @staticmethod
    def _headers_compatible(h1: List[str], h2: List[str]) -> bool:
        norm1 = [c.strip().lower() for c in h1]
        norm2 = [c.strip().lower() for c in h2]
        return norm1 == norm2
