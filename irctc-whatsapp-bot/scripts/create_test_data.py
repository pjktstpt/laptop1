"""Synthetic test PDF generator using PyMuPDF.

Creates clearly labeled synthetic PDF brochures in backend/tests/fixtures/pdfs/
for crawler, classifier, text, OCR, and table extraction unit tests.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Sequence

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]


BANNER = "SYNTHETIC TEST DATA - NOT REAL IRCTC INFORMATION"


def _draw_bordered_table(
    page: "pymupdf.Page",
    top_x: float,
    top_y: float,
    col_widths: Sequence[float],
    row_height: float,
    rows: Sequence[Sequence[str]],
    header_fill: tuple[float, float, float] = (0.88, 0.92, 0.98),
) -> float:
    """Draw a vector-bordered table with text inside each cell and return bottom y."""
    y = top_y
    for r_idx, row in enumerate(rows):
        x = top_x
        for c_idx, cell_text in enumerate(row):
            w = col_widths[c_idx]
            rect = pymupdf.Rect(x, y, x + w, y + row_height)
            shape = page.new_shape()
            shape.draw_rect(rect)
            if r_idx == 0:
                shape.finish(color=(0.15, 0.25, 0.45), fill=header_fill, width=1.0)
            else:
                shape.finish(color=(0.25, 0.25, 0.25), width=0.8)
            shape.commit()

            page.insert_textbox(
                pymupdf.Rect(x + 4, y + 4, x + w - 4, y + row_height - 4),
                str(cell_text),
                fontsize=9.5 if r_idx > 0 else 10,
                fontname="helv",
            )
            x += w
        y += row_height
    return y


def create_simple_package_pdf(output_path: Path) -> Path:
    """Create 2-page PDF with selectable text and a bordered pricing table."""
    doc = pymupdf.open()

    # Page 1: Overview + bordered pricing table
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((40, 42), BANNER, fontsize=11, color=(0.75, 0.1, 0.1))
    p1.insert_text(
        (40, 72),
        "TEST DATA - Goa Beach Paradise Tour (TEST-GOA-001)",
        fontsize=15,
    )
    p1.insert_text(
        (40, 102),
        "Duration: 5 Nights / 6 Days | Category: Domestic Rail Tour | Destination: Goa",
        fontsize=10.5,
    )
    p1.insert_text(
        (40, 128),
        "Overview: Synthetic package brochure generated purely for automated PDF extraction tests.",
        fontsize=10,
    )

    p1.insert_text((40, 170), "Package Tariff (Per Person in INR)", fontsize=12)
    price_rows = [
        ["Category", "Occupancy", "Price (INR)", "Notes"],
        ["Adult", "Double Sharing", "15,000.00", "2AC Train + 3-Star Hotel"],
        ["Single Occupancy", "Single", "18,000.00", "Private room supplement"],
        ["Child (5-12 yrs)", "With Bed", "10,000.00", "Age proof mandatory"],
    ]
    _draw_bordered_table(p1, 40, 185, [140, 110, 95, 170], 28, price_rows)

    # Page 2: Inclusions, Exclusions & Cancellation Policy
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((40, 42), BANNER, fontsize=11, color=(0.75, 0.1, 0.1))
    p2.insert_text((40, 72), "Inclusions and Cancellation Rules", fontsize=14)
    p2.insert_text(
        (40, 105),
        "Inclusions: Confirmed 2AC train tickets, 5 nights AC accommodation, daily breakfast.",
        fontsize=10,
    )
    p2.insert_text(
        (40, 125),
        "Exclusions: Airfare, monument entry tickets, water sports, personal expenses.",
        fontsize=10,
    )
    cancel_rows = [
        ["Days Before Departure", "Deduction (%)", "Remarks"],
        ["30 days", "10", "Minimal administrative fee"],
        ["15 days", "25", "Quarter package cost"],
        ["7 days", "50", "Half package cost"],
    ]
    _draw_bordered_table(p2, 40, 160, [180, 120, 215], 26, cancel_rows)

    doc.save(str(output_path))
    doc.close()
    return output_path


def create_itinerary_pdf(output_path: Path) -> Path:
    """Create 3-page PDF with multi-page itinerary table and departure dates."""
    doc = pymupdf.open()

    # Page 1
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((40, 42), BANNER, fontsize=11, color=(0.75, 0.1, 0.1))
    p1.insert_text(
        (40, 72),
        "TEST DATA - Kashi Yatra Pilgrimage (TEST-KASHI-001)",
        fontsize=15,
    )
    p1.insert_text((40, 105), "Day-Wise Tour Itinerary (Part 1)", fontsize=12)
    rows_p1 = [
        ["Day", "Destination", "Activities", "Hotel"],
        ["Day 1", "Varanasi", "Arrival; Hotel check-in; Ganga Aarti", "Hotel Kashi Plaza"],
        ["Day 2", "Varanasi", "Kashi Vishwanath Darshan; Sarnath", "Hotel Kashi Plaza"],
        ["Day 3", "Prayagraj", "Triveni Sangam; Anand Bhawan", "Hotel Sangam View"],
    ]
    _draw_bordered_table(p1, 40, 125, [65, 105, 225, 120], 34, rows_p1)

    # Page 2 (continuation of itinerary table with same headers)
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((40, 42), BANNER, fontsize=11, color=(0.75, 0.1, 0.1))
    p2.insert_text((40, 72), "Day-Wise Tour Itinerary (Part 2)", fontsize=12)
    rows_p2 = [
        ["Day", "Destination", "Activities", "Hotel"],
        ["Day 4", "Ayodhya", "Ram Janmabhoomi; Hanuman Garhi", "Hotel Saryu Inn"],
        ["Day 5", "Varanasi", "Morning boat ride; Return train", "N/A"],
    ]
    _draw_bordered_table(p2, 40, 95, [65, 105, 225, 120], 34, rows_p2)

    # Page 3: Departure dates table
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text((40, 42), BANNER, fontsize=11, color=(0.75, 0.1, 0.1))
    p3.insert_text((40, 72), "Upcoming Departure Schedule", fontsize=12)
    dep_rows = [
        ["Departure Date", "Boarding Station", "Available Seats"],
        ["2025-01-20", "New Delhi (NDLS)", "45"],
        ["2025-02-15", "New Delhi (NDLS)", "60"],
        ["2025-03-10", "Lucknow (LKO)", "32"],
    ]
    _draw_bordered_table(p3, 40, 95, [150, 210, 155], 28, dep_rows)

    doc.save(str(output_path))
    doc.close()
    return output_path


def create_scanned_pdf(output_path: Path) -> Path:
    """Create a simulated scanned (image-only, no selectable text) PDF."""
    src_doc = pymupdf.open()
    src_page = src_doc.new_page(width=595, height=842)
    src_page.insert_text((40, 50), BANNER, fontsize=12, color=(0.75, 0.1, 0.1))
    src_page.insert_text((40, 90), "SCANNED TEST BROCHURE - TEST-GOA-001", fontsize=16)
    src_page.insert_text(
        (40, 130),
        "Adult Double Sharing: Rs. 15,000/- | Single Occupancy: Rs. 18,000/-",
        fontsize=11,
    )
    pix = src_page.get_pixmap(dpi=150)
    png_bytes = pix.tobytes("png")
    src_doc.close()

    scanned_doc = pymupdf.open()
    img_page = scanned_doc.new_page(width=595, height=842)
    img_page.insert_image(img_page.rect, stream=png_bytes)
    scanned_doc.save(str(output_path))
    scanned_doc.close()
    return output_path


def generate_all(output_dir: Path | None = None) -> List[Path]:
    """Generate all synthetic fixture PDFs and return their paths."""
    base_dir = output_dir or (
        Path(__file__).resolve().parent.parent / "backend" / "tests" / "fixtures" / "pdfs"
    )
    base_dir.mkdir(parents=True, exist_ok=True)
    return [
        create_simple_package_pdf(base_dir / "test_package_simple.pdf"),
        create_itinerary_pdf(base_dir / "test_package_itinerary.pdf"),
        create_scanned_pdf(base_dir / "test_package_scanned.pdf"),
    ]


if __name__ == "__main__":
    paths = generate_all()
    for p in paths:
        print(f"Generated: {p}")
