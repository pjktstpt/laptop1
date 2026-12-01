"""Extraction Pipeline — end-to-end orchestration of PDF parsing, validation, and DB persistence."""

from __future__ import annotations

import logging
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from app.config import get_settings
from app.database.connection import db_session
from app.database.models import (
    Accommodation,
    CancellationPolicy,
    DepartureDate,
    Exclusion,
    ExtractionRecord,
    Inclusion,
    Itinerary,
    Meal,
    PackageDocument,
    PackagePrice,
    SourceChunk,
    SourceRecord,
    TransportDetail,
)
from app.extraction.data_normalizer import DataNormalizer, NormalizedPackageDocument
from app.extraction.document_parser import DocumentParser, ParsedDocument
from app.extraction.table_validator import TableValidator, ValidationResult

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    """Outcome summary returned by :class:`ExtractionPipeline`."""

    document_id: str
    status: str  # "completed" | "failed" | "quarantined"
    validation_status: str  # "verified" | "warning" | "failed"
    pages_processed: int = 0
    tables_extracted: int = 0
    records_saved: int = 0
    issues: List[str] = field(default_factory=list)
    error: Optional[str] = None
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_id": self.document_id,
            "status": self.status,
            "validation_status": self.validation_status,
            "pages_processed": self.pages_processed,
            "tables_extracted": self.tables_extracted,
            "records_saved": self.records_saved,
            "issues": self.issues,
            "error": self.error,
            "duration_seconds": self.duration_seconds,
        }


class ExtractionPipeline:
    """Orchestrates PDF classification, extraction, OCR, normalization, validation, and DB write."""

    def __init__(
        self,
        parser: Optional[DocumentParser] = None,
        normalizer: Optional[DataNormalizer] = None,
        validator: Optional[TableValidator] = None,
    ) -> None:
        self.parser = parser or DocumentParser()
        self.normalizer = normalizer or DataNormalizer()
        self.validator = validator or TableValidator()
        self.settings = get_settings()

    def run_on_file(
        self, pdf_path: str | Path, document_id: str = "local"
    ) -> tuple[ParsedDocument, NormalizedPackageDocument, List[ValidationResult]]:
        """Run parsing, normalization, and table validation on a PDF file without DB access."""
        parsed = self.parser.parse(pdf_path)
        normalized = self.normalizer.normalize_document(parsed)
        validations = [self.validator.validate_table(t) for t in parsed.all_tables]
        return parsed, normalized, validations

    async def process_document(self, document_id: str) -> Dict[str, Any]:
        """Process a persisted :class:`PackageDocument` end-to-end and return a summary dict."""
        result = await self.process_document_result(document_id)
        return result.to_dict()

    async def process_document_result(self, document_id: str) -> ExtractionResult:
        """Process a :class:`PackageDocument` and return an :class:`ExtractionResult`."""
        started = time.monotonic()

        async with db_session() as session:
            doc_res = await session.execute(
                select(PackageDocument).where(PackageDocument.id == document_id)
            )
            doc = doc_res.scalar_one_or_none()
            if doc is None:
                return ExtractionResult(
                    document_id=document_id,
                    status="failed",
                    validation_status="failed",
                    error=f"Document {document_id} not found",
                    duration_seconds=round(time.monotonic() - started, 3),
                )

            if not doc.file_path or not Path(doc.file_path).exists():
                doc.extraction_status = "failed"
                doc.validation_status = "failed"
                session.add(
                    ExtractionRecord(
                        document_id=doc.id,
                        extraction_method="pipeline",
                        status="failed",
                        error_message=f"File missing: {doc.file_path}",
                        duration_seconds=round(time.monotonic() - started, 3),
                    )
                )
                return ExtractionResult(
                    document_id=document_id,
                    status="failed",
                    validation_status="failed",
                    error=f"File missing: {doc.file_path}",
                    duration_seconds=round(time.monotonic() - started, 3),
                )

            doc.extraction_status = "processing"
            await session.flush()

            try:
                parsed, normalized, validations = self.run_on_file(
                    doc.file_path, document_id=doc.id
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Extraction crashed for document %s", document_id)
                doc.extraction_status = "quarantined"
                doc.validation_status = "failed"
                self._quarantine_file(Path(doc.file_path))
                session.add(
                    ExtractionRecord(
                        document_id=doc.id,
                        extraction_method="pipeline",
                        status="failed",
                        error_message=str(exc),
                        duration_seconds=round(time.monotonic() - started, 3),
                    )
                )
                return ExtractionResult(
                    document_id=document_id,
                    status="quarantined",
                    validation_status="failed",
                    error=str(exc),
                    duration_seconds=round(time.monotonic() - started, 3),
                )

            issues: List[str] = []
            has_validation_failure = False
            has_warnings = False
            for val in validations:
                if not val.is_valid:
                    has_validation_failure = True
                elif val.overall_status == "warning":
                    has_warnings = True
                for issue in val.issues:
                    issues.append(f"[{issue.severity}:{issue.code}] {issue.message}")

            overall_val_status = (
                "failed"
                if has_validation_failure
                else ("warning" if has_warnings else "verified")
            )

            # Persist per-page ExtractionRecord rows
            for page in parsed.pages:
                cls = page.classification
                text_len = (
                    len(page.text.full_text)
                    if page.text
                    else (len(page.ocr_result.full_text) if page.ocr_result else 0)
                )
                session.add(
                    ExtractionRecord(
                        document_id=doc.id,
                        page_number=page.page_number,
                        extraction_method=cls.recommended_extractor.value,
                        table_count=len(page.tables),
                        text_length=text_len,
                        has_tables=cls.has_tables,
                        has_images=cls.has_images,
                        is_scanned=cls.is_scanned,
                        ocr_confidence=(
                            page.ocr_result.average_confidence if page.ocr_result else None
                        ),
                        status="completed" if not has_validation_failure else "failed",
                        duration_seconds=round(time.monotonic() - started, 3),
                    )
                )

            if has_validation_failure:
                doc.extraction_status = "quarantined"
                doc.validation_status = "failed"
                self._quarantine_file(Path(doc.file_path))
                return ExtractionResult(
                    document_id=document_id,
                    status="quarantined",
                    validation_status="failed",
                    pages_processed=parsed.total_pages,
                    tables_extracted=len(parsed.all_tables),
                    records_saved=0,
                    issues=issues,
                    duration_seconds=round(time.monotonic() - started, 3),
                )

            records_saved = self._persist_normalized(
                session=session,
                doc=doc,
                parsed=parsed,
                normalized=normalized,
                validation_status=overall_val_status,
            )

            doc.extraction_status = "completed"
            doc.validation_status = overall_val_status
            elapsed = round(time.monotonic() - started, 3)

            return ExtractionResult(
                document_id=document_id,
                status="completed",
                validation_status=overall_val_status,
                pages_processed=parsed.total_pages,
                tables_extracted=len(parsed.all_tables),
                records_saved=records_saved,
                issues=issues,
                duration_seconds=elapsed,
            )

    def _persist_normalized(
        self,
        *,
        session: Any,
        doc: PackageDocument,
        parsed: ParsedDocument,
        normalized: NormalizedPackageDocument,
        validation_status: str,
    ) -> int:
        count = 0
        pkg_id = doc.package_id

        for p in normalized.prices:
            session.add(
                PackagePrice(
                    package_id=pkg_id,
                    document_id=doc.id,
                    price_type=p.price_type,
                    amount=p.amount,
                    currency=p.currency,
                    occupancy_type=p.occupancy_type,
                    age_range=p.age_range,
                    notes=p.notes,
                    source_page=p.source_page,
                    source_table=p.source_table,
                    row_number=p.row_number,
                    validation_status=validation_status,
                )
            )
            session.add(
                SourceRecord(
                    package_id=pkg_id,
                    document_id=doc.id,
                    page_number=p.source_page,
                    table_number=p.source_table,
                    row_number=p.row_number,
                    col_number=p.col_number,
                    field_name=f"price:{p.price_type}",
                    raw_value=str(p.amount),
                    normalized_value=str(p.amount),
                    extraction_method="table_extractor",
                    validation_status=validation_status,
                )
            )
            count += 1

        for it in normalized.itinerary:
            session.add(
                Itinerary(
                    package_id=pkg_id,
                    document_id=doc.id,
                    day_number=it.day_number,
                    destination=it.destination,
                    activities=it.activities,
                    meals_included=it.meals_included,
                    hotel_name=it.hotel_name,
                    notes=it.notes,
                    source_page=it.source_page,
                    source_table=it.source_table,
                    row_number=it.row_number,
                    validation_status=validation_status,
                )
            )
            count += 1

        for acc in normalized.accommodations:
            session.add(
                Accommodation(
                    package_id=pkg_id,
                    document_id=doc.id,
                    city=acc.city,
                    hotel_name=acc.hotel_name,
                    hotel_category=acc.hotel_category,
                    room_type=acc.room_type,
                    num_nights=acc.num_nights,
                    check_in_day=acc.check_in_day,
                    check_out_day=acc.check_out_day,
                    notes=acc.notes,
                    validation_status=validation_status,
                    source_page=acc.source_page,
                )
            )
            count += 1

        for tr in normalized.transports:
            session.add(
                TransportDetail(
                    package_id=pkg_id,
                    document_id=doc.id,
                    transport_type=tr.transport_type,
                    train_number=tr.train_number,
                    train_name=tr.train_name,
                    boarding_station=tr.boarding_station,
                    deboarding_station=tr.deboarding_station,
                    departure_time=tr.departure_time,
                    arrival_time=tr.arrival_time,
                    class_type=tr.class_type,
                    notes=tr.notes,
                    source_page=tr.source_page,
                    validation_status=validation_status,
                )
            )
            count += 1

        for m in normalized.meals:
            session.add(
                Meal(
                    package_id=pkg_id,
                    document_id=doc.id,
                    meal_type=m.meal_type,
                    day_number=m.day_number,
                    location=m.location,
                    description=m.description,
                    is_included=m.is_included,
                    notes=m.notes,
                    source_page=m.source_page,
                )
            )
            count += 1

        for inc_exc in normalized.inclusions_exclusions:
            if inc_exc.item_type == "inclusion":
                session.add(
                    Inclusion(
                        package_id=pkg_id,
                        document_id=doc.id,
                        item_description=inc_exc.item_description,
                        category=inc_exc.category,
                        source_page=inc_exc.source_page,
                        row_number=inc_exc.row_number,
                    )
                )
            else:
                session.add(
                    Exclusion(
                        package_id=pkg_id,
                        document_id=doc.id,
                        item_description=inc_exc.item_description,
                        category=inc_exc.category,
                        source_page=inc_exc.source_page,
                        row_number=inc_exc.row_number,
                    )
                )
            count += 1

        for dep in normalized.departure_dates:
            session.add(
                DepartureDate(
                    package_id=pkg_id,
                    document_id=doc.id,
                    departure_date=dep.departure_date,
                    boarding_station=dep.boarding_station,
                    available_seats=dep.available_seats,
                    booking_deadline=dep.booking_deadline,
                    notes=dep.notes,
                    validation_status=validation_status,
                    source_page=dep.source_page,
                )
            )
            count += 1

        for cp in normalized.cancellation_policies:
            session.add(
                CancellationPolicy(
                    package_id=pkg_id,
                    document_id=doc.id,
                    days_before_departure_min=cp.days_before_departure_min,
                    days_before_departure_max=cp.days_before_departure_max,
                    charge_percentage=cp.charge_percentage,
                    charge_amount=cp.charge_amount,
                    description=cp.description,
                    source_page=cp.source_page,
                    row_number=cp.row_number,
                )
            )
            count += 1

        # Store page text chunks for RAG retrieval
        for page in parsed.pages:
            text = (
                page.text.full_text
                if page.text
                else (page.ocr_result.full_text if page.ocr_result else "")
            ).strip()
            if text:
                session.add(
                    SourceChunk(
                        package_id=pkg_id,
                        document_id=doc.id,
                        chunk_text=text,
                        chunk_type="page_text",
                        page_number=page.page_number,
                        section_name=f"Page {page.page_number}",
                        token_count=len(text.split()),
                    )
                )
                count += 1

        return count

    def _quarantine_file(self, src_path: Path) -> None:
        try:
            quarantine_dir = Path(self.settings.quarantine_path)
            quarantine_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, quarantine_dir / src_path.name)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to copy %s to quarantine: %s", src_path, exc)
