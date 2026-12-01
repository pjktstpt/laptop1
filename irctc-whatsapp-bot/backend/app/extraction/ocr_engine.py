"""OCR Engine — PaddleOCR with graceful fallback to pytesseract / PyMuPDF."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

logger = logging.getLogger(__name__)


@dataclass
class OCRTextBlock:
    """Single text block recognized by OCR."""

    text: str
    confidence: float
    bbox: Dict[str, float]


@dataclass
class OCRResult:
    """OCR output for a single page."""

    page_number: int
    text_blocks: List[OCRTextBlock] = field(default_factory=list)
    full_text: str = ""
    average_confidence: float = 0.0
    method: str = "pymupdf_fallback"
    language: str = "en+hi"


class OCREngine:
    """Extracts text from scanned PDF pages using PaddleOCR with safe fallbacks."""

    def __init__(self, lang: str = "en", dpi: int = 200) -> None:
        self.lang = lang
        self.dpi = dpi
        self._paddle_ocr: Any = None
        self._paddle_checked = False

    def _get_paddle(self) -> Any:
        if self._paddle_checked:
            return self._paddle_ocr
        self._paddle_checked = True
        try:
            from paddleocr import PaddleOCR  # type: ignore[import-not-found]

            self._paddle_ocr = PaddleOCR(use_angle_cls=True, lang=self.lang, show_log=False)
        except Exception as exc:  # noqa: BLE001
            logger.info("PaddleOCR unavailable (%s) — using fallback OCR/PyMuPDF.", exc)
            self._paddle_ocr = None
        return self._paddle_ocr

    def process_pdf(
        self, pdf_path: str | Path, page_numbers: Optional[List[int]] = None
    ) -> List[OCRResult]:
        """Run OCR on selected (or all) pages of *pdf_path*."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        results: List[OCRResult] = []
        with pymupdf.open(str(path)) as doc:
            for idx, page in enumerate(doc, start=1):
                if page_numbers is not None and idx not in page_numbers:
                    continue
                results.append(self.process_pymupdf_page(page, page_number=idx))
        return results

    def process_page(self, pdf_path: str | Path, page_number: int) -> OCRResult:
        """Run OCR on a single 1-indexed *page_number*."""
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")

        with pymupdf.open(str(path)) as doc:
            if page_number < 1 or page_number > len(doc):
                raise IndexError(f"Page {page_number} out of range for {path}")
            return self.process_pymupdf_page(doc[page_number - 1], page_number=page_number)

    def process_pymupdf_page(
        self, page: "pymupdf.Page", page_number: int = 1
    ) -> OCRResult:
        """Process a PyMuPDF Page via PaddleOCR, pytesseract, or PyMuPDF fallback."""
        paddle = self._get_paddle()
        if paddle is not None:
            result = self._run_paddle(paddle, page, page_number)
            if result is not None:
                return result

        tesseract_result = self._try_pytesseract(page, page_number)
        if tesseract_result is not None:
            return tesseract_result

        return self._pymupdf_fallback(page, page_number)

    def _run_paddle(
        self, paddle: Any, page: "pymupdf.Page", page_number: int
    ) -> Optional[OCRResult]:
        try:
            import numpy as np

            pix = page.get_pixmap(dpi=self.dpi)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width, pix.n
            )
            if pix.n == 4:
                img = img[:, :, :3]
            raw = paddle.ocr(img, cls=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("PaddleOCR failed on page %d: %s", page_number, exc)
            return None

        blocks: List[OCRTextBlock] = []
        confs: List[float] = []
        lines = raw[0] if raw and isinstance(raw, list) and raw[0] else []
        for item in lines:
            coords, (text, conf) = item[0], item[1]
            xs = [float(p[0]) for p in coords]
            ys = [float(p[1]) for p in coords]
            blocks.append(
                OCRTextBlock(
                    text=str(text).strip(),
                    confidence=float(conf),
                    bbox={"x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys)},
                )
            )
            confs.append(float(conf))

        avg_conf = sum(confs) / len(confs) if confs else 0.0
        return OCRResult(
            page_number=page_number,
            text_blocks=blocks,
            full_text="\n".join(b.text for b in blocks),
            average_confidence=round(avg_conf, 4),
            method="paddleocr",
            language=self.lang,
        )

    def _try_pytesseract(
        self, page: "pymupdf.Page", page_number: int
    ) -> Optional[OCRResult]:
        try:
            import io
            from PIL import Image
            import pytesseract  # type: ignore[import-not-found]

            pix = page.get_pixmap(dpi=self.dpi)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            text = pytesseract.image_to_string(img, lang="eng")
        except Exception:  # noqa: BLE001
            return None

        cleaned = text.strip()
        if not cleaned:
            return None
        blocks = [
            OCRTextBlock(
                text=line.strip(),
                confidence=0.75,
                bbox={"x0": 0.0, "y0": 0.0, "x1": 0.0, "y1": 0.0},
            )
            for line in cleaned.splitlines()
            if line.strip()
        ]
        return OCRResult(
            page_number=page_number,
            text_blocks=blocks,
            full_text=cleaned,
            average_confidence=0.75,
            method="pytesseract",
            language="en",
        )

    @staticmethod
    def _pymupdf_fallback(page: "pymupdf.Page", page_number: int) -> OCRResult:
        blocks: List[OCRTextBlock] = []
        for blk in page.get_text("blocks") or []:
            if len(blk) >= 5 and str(blk[4]).strip():
                blocks.append(
                    OCRTextBlock(
                        text=str(blk[4]).strip(),
                        confidence=0.9 if len(str(blk[4]).strip()) > 0 else 0.0,
                        bbox={
                            "x0": float(blk[0]),
                            "y0": float(blk[1]),
                            "x1": float(blk[2]),
                            "y1": float(blk[3]),
                        },
                    )
                )
        full_text = "\n".join(b.text for b in blocks)
        avg_conf = 0.9 if blocks else 0.0
        return OCRResult(
            page_number=page_number,
            text_blocks=blocks,
            full_text=full_text,
            average_confidence=avg_conf,
            method="pymupdf_fallback",
            language="en",
        )
