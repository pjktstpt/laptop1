"""
SQLAlchemy ORM models for all 20 database tables.
Uses SQLAlchemy 2.0 declarative style with async support.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid() -> str:
    return str(uuid.uuid4())


# ─────────────────────────────────────────────────────────────────────────────
# 1. Package
# ─────────────────────────────────────────────────────────────────────────────
class Package(Base):
    __tablename__ = "packages"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(200))
    destination: Mapped[Optional[str]] = mapped_column(String(300))
    description: Mapped[Optional[str]] = mapped_column(Text)
    source_url: Mapped[Optional[str]] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active",
        comment="active | inactive | withdrawn"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    # Relationships
    documents: Mapped[List["PackageDocument"]] = relationship("PackageDocument", back_populates="package", cascade="all, delete-orphan")
    prices: Mapped[List["PackagePrice"]] = relationship("PackagePrice", back_populates="package", cascade="all, delete-orphan")
    itinerary_days: Mapped[List["Itinerary"]] = relationship("Itinerary", back_populates="package", cascade="all, delete-orphan")
    accommodations: Mapped[List["Accommodation"]] = relationship("Accommodation", back_populates="package", cascade="all, delete-orphan")
    transport_details: Mapped[List["TransportDetail"]] = relationship("TransportDetail", back_populates="package", cascade="all, delete-orphan")
    meals: Mapped[List["Meal"]] = relationship("Meal", back_populates="package", cascade="all, delete-orphan")
    inclusions: Mapped[List["Inclusion"]] = relationship("Inclusion", back_populates="package", cascade="all, delete-orphan")
    exclusions: Mapped[List["Exclusion"]] = relationship("Exclusion", back_populates="package", cascade="all, delete-orphan")
    departure_dates: Mapped[List["DepartureDate"]] = relationship("DepartureDate", back_populates="package", cascade="all, delete-orphan")
    cancellation_policies: Mapped[List["CancellationPolicy"]] = relationship("CancellationPolicy", back_populates="package", cascade="all, delete-orphan")
    faqs: Mapped[List["PackageFaq"]] = relationship("PackageFaq", back_populates="package", cascade="all, delete-orphan")
    source_records: Mapped[List["SourceRecord"]] = relationship("SourceRecord", back_populates="package", cascade="all, delete-orphan")
    source_chunks: Mapped[List["SourceChunk"]] = relationship("SourceChunk", back_populates="package", cascade="all, delete-orphan")
    conversations: Mapped[List["Conversation"]] = relationship("Conversation", back_populates="selected_package")

    __table_args__ = (
        Index("ix_packages_status", "status"),
        Index("ix_packages_category", "category"),
        Index("ix_packages_destination", "destination"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. PackageDocument
# ─────────────────────────────────────────────────────────────────────────────
class PackageDocument(Base):
    __tablename__ = "package_documents"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    original_url: Mapped[Optional[str]] = mapped_column(String(1000))
    file_path: Mapped[Optional[str]] = mapped_column(String(1000))
    sha256_hash: Mapped[Optional[str]] = mapped_column(String(64))
    file_size: Mapped[Optional[int]] = mapped_column(Integer)
    version_number: Mapped[int] = mapped_column(Integer, default=1)
    download_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    extraction_status: Mapped[str] = mapped_column(
        String(20), default="pending",
        comment="pending | processing | completed | failed | quarantined"
    )
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    package: Mapped["Package"] = relationship("Package", back_populates="documents")
    prices: Mapped[List["PackagePrice"]] = relationship("PackagePrice", back_populates="document")
    itinerary_days: Mapped[List["Itinerary"]] = relationship("Itinerary", back_populates="document")
    accommodations: Mapped[List["Accommodation"]] = relationship("Accommodation", back_populates="document")
    transport_details: Mapped[List["TransportDetail"]] = relationship("TransportDetail", back_populates="document")
    meals: Mapped[List["Meal"]] = relationship("Meal", back_populates="document")
    inclusions: Mapped[List["Inclusion"]] = relationship("Inclusion", back_populates="document")
    exclusions: Mapped[List["Exclusion"]] = relationship("Exclusion", back_populates="document")
    departure_dates: Mapped[List["DepartureDate"]] = relationship("DepartureDate", back_populates="document")
    cancellation_policies: Mapped[List["CancellationPolicy"]] = relationship("CancellationPolicy", back_populates="document")
    source_records: Mapped[List["SourceRecord"]] = relationship("SourceRecord", back_populates="document")
    extraction_records: Mapped[List["ExtractionRecord"]] = relationship("ExtractionRecord", back_populates="document")
    source_chunks: Mapped[List["SourceChunk"]] = relationship("SourceChunk", back_populates="document")

    __table_args__ = (
        Index("ix_package_documents_package_id", "package_id"),
        Index("ix_package_documents_extraction_status", "extraction_status"),
        Index("ix_package_documents_is_current", "is_current"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. PackagePrice
# ─────────────────────────────────────────────────────────────────────────────
class PackagePrice(Base):
    __tablename__ = "package_prices"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    price_type: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="adult_per_person | child | single_occ | double_occ | triple_occ | gst | total"
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    occupancy_type: Mapped[Optional[str]] = mapped_column(String(50))
    age_range: Mapped[Optional[str]] = mapped_column(String(50))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    source_table: Mapped[Optional[int]] = mapped_column(Integer)
    row_number: Mapped[Optional[int]] = mapped_column(Integer)
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="prices")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="prices")

    __table_args__ = (
        Index("ix_package_prices_package_id", "package_id"),
        Index("ix_package_prices_price_type", "price_type"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 4. Itinerary
# ─────────────────────────────────────────────────────────────────────────────
class Itinerary(Base):
    __tablename__ = "itineraries"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    destination: Mapped[Optional[str]] = mapped_column(String(300))
    activities: Mapped[Optional[List[Any]]] = mapped_column(JSONB)
    meals_included: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB)
    hotel_name: Mapped[Optional[str]] = mapped_column(String(300))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    source_table: Mapped[Optional[int]] = mapped_column(Integer)
    row_number: Mapped[Optional[int]] = mapped_column(Integer)
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="itinerary_days")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="itinerary_days")

    __table_args__ = (
        Index("ix_itineraries_package_id", "package_id"),
        Index("ix_itineraries_day_number", "day_number"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 5. Accommodation
# ─────────────────────────────────────────────────────────────────────────────
class Accommodation(Base):
    __tablename__ = "accommodations"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    city: Mapped[Optional[str]] = mapped_column(String(200))
    hotel_name: Mapped[Optional[str]] = mapped_column(String(300))
    hotel_category: Mapped[Optional[str]] = mapped_column(String(50), comment="stars rating e.g. 3*, 4*, 5*")
    room_type: Mapped[Optional[str]] = mapped_column(String(100))
    num_nights: Mapped[Optional[int]] = mapped_column(Integer)
    check_in_day: Mapped[Optional[int]] = mapped_column(Integer)
    check_out_day: Mapped[Optional[int]] = mapped_column(Integer)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="accommodations")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="accommodations")

    __table_args__ = (
        Index("ix_accommodations_package_id", "package_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 6. TransportDetail
# ─────────────────────────────────────────────────────────────────────────────
class TransportDetail(Base):
    __tablename__ = "transport_details"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    transport_type: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="train | flight | bus | cab"
    )
    train_number: Mapped[Optional[str]] = mapped_column(String(20))
    train_name: Mapped[Optional[str]] = mapped_column(String(200))
    boarding_station: Mapped[Optional[str]] = mapped_column(String(200))
    deboarding_station: Mapped[Optional[str]] = mapped_column(String(200))
    departure_time: Mapped[Optional[str]] = mapped_column(String(50))
    arrival_time: Mapped[Optional[str]] = mapped_column(String(50))
    class_type: Mapped[Optional[str]] = mapped_column(String(50))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="transport_details")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="transport_details")

    __table_args__ = (
        Index("ix_transport_details_package_id", "package_id"),
        Index("ix_transport_details_transport_type", "transport_type"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 7. Meal
# ─────────────────────────────────────────────────────────────────────────────
class Meal(Base):
    __tablename__ = "meals"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    meal_type: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="breakfast | lunch | dinner | all"
    )
    day_number: Mapped[Optional[int]] = mapped_column(Integer)
    location: Mapped[Optional[str]] = mapped_column(String(300))
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_included: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="meals")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="meals")

    __table_args__ = (
        Index("ix_meals_package_id", "package_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 8. Inclusion
# ─────────────────────────────────────────────────────────────────────────────
class Inclusion(Base):
    __tablename__ = "inclusions"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    item_description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    row_number: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="inclusions")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="inclusions")

    __table_args__ = (
        Index("ix_inclusions_package_id", "package_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 9. Exclusion
# ─────────────────────────────────────────────────────────────────────────────
class Exclusion(Base):
    __tablename__ = "exclusions"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    item_description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    row_number: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="exclusions")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="exclusions")

    __table_args__ = (
        Index("ix_exclusions_package_id", "package_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 10. DepartureDate
# ─────────────────────────────────────────────────────────────────────────────
class DepartureDate(Base):
    __tablename__ = "departure_dates"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    boarding_station: Mapped[Optional[str]] = mapped_column(String(200))
    available_seats: Mapped[Optional[int]] = mapped_column(Integer)
    booking_deadline: Mapped[Optional[date]] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="departure_dates")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="departure_dates")

    __table_args__ = (
        Index("ix_departure_dates_package_id", "package_id"),
        Index("ix_departure_dates_departure_date", "departure_date"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 11. CancellationPolicy
# ─────────────────────────────────────────────────────────────────────────────
class CancellationPolicy(Base):
    __tablename__ = "cancellation_policies"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    days_before_departure_min: Mapped[int] = mapped_column(Integer, nullable=False)
    days_before_departure_max: Mapped[Optional[int]] = mapped_column(Integer)
    charge_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    charge_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    description: Mapped[Optional[str]] = mapped_column(Text)
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    row_number: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="cancellation_policies")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="cancellation_policies")

    __table_args__ = (
        Index("ix_cancellation_policies_package_id", "package_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 12. PackageFaq
# ─────────────────────────────────────────────────────────────────────────────
class PackageFaq(Base):
    __tablename__ = "package_faqs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[Optional[str]] = mapped_column(Text)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    source_page: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="faqs")

    __table_args__ = (
        Index("ix_package_faqs_package_id", "package_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 13. SourceRecord
# ─────────────────────────────────────────────────────────────────────────────
class SourceRecord(Base):
    __tablename__ = "source_records"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    page_number: Mapped[Optional[int]] = mapped_column(Integer)
    table_number: Mapped[Optional[int]] = mapped_column(Integer)
    row_number: Mapped[Optional[int]] = mapped_column(Integer)
    col_number: Mapped[Optional[int]] = mapped_column(Integer)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    raw_value: Mapped[Optional[str]] = mapped_column(Text)
    normalized_value: Mapped[Optional[str]] = mapped_column(Text)
    bounding_box: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB)
    extraction_method: Mapped[Optional[str]] = mapped_column(String(50))
    confidence_score: Mapped[Optional[float]] = mapped_column(Float)
    validation_status: Mapped[Optional[str]] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="source_records")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="source_records")

    __table_args__ = (
        Index("ix_source_records_package_id", "package_id"),
        Index("ix_source_records_document_id", "document_id"),
        Index("ix_source_records_field_name", "field_name"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 14. ExtractionRecord
# ─────────────────────────────────────────────────────────────────────────────
class ExtractionRecord(Base):
    __tablename__ = "extraction_records"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="CASCADE"), nullable=False)
    page_number: Mapped[Optional[int]] = mapped_column(Integer)
    extraction_method: Mapped[str] = mapped_column(String(50), nullable=False)
    table_count: Mapped[Optional[int]] = mapped_column(Integer)
    text_length: Mapped[Optional[int]] = mapped_column(Integer)
    has_tables: Mapped[bool] = mapped_column(Boolean, default=False)
    has_images: Mapped[bool] = mapped_column(Boolean, default=False)
    is_scanned: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped["PackageDocument"] = relationship("PackageDocument", back_populates="extraction_records")

    __table_args__ = (
        Index("ix_extraction_records_document_id", "document_id"),
        Index("ix_extraction_records_status", "status"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 15. SourceChunk
# ─────────────────────────────────────────────────────────────────────────────
class SourceChunk(Base):
    __tablename__ = "source_chunks"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    package_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="CASCADE"), nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("package_documents.id", ondelete="SET NULL"))
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_type: Mapped[Optional[str]] = mapped_column(String(50))
    page_number: Mapped[Optional[int]] = mapped_column(Integer)
    section_name: Mapped[Optional[str]] = mapped_column(String(200))
    embedding: Mapped[Optional[Any]] = mapped_column(Vector(1536))
    token_count: Mapped[Optional[int]] = mapped_column(Integer)
    metadata_: Mapped[Optional[Dict[str, Any]]] = mapped_column("metadata", JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped["Package"] = relationship("Package", back_populates="source_chunks")
    document: Mapped[Optional["PackageDocument"]] = relationship("PackageDocument", back_populates="source_chunks")

    __table_args__ = (
        Index("ix_source_chunks_package_id", "package_id"),
        Index("ix_source_chunks_document_id", "document_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 16. WhatsAppUser
# ─────────────────────────────────────────────────────────────────────────────
class WhatsAppUser(Base):
    __tablename__ = "whatsapp_users"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(200))
    wa_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    total_conversations: Mapped[int] = mapped_column(Integer, default=0)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)

    conversations: Mapped[List["Conversation"]] = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_whatsapp_users_phone_number", "phone_number"),
        Index("ix_whatsapp_users_wa_id", "wa_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 17. Conversation
# ─────────────────────────────────────────────────────────────────────────────
class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("whatsapp_users.id", ondelete="CASCADE"), nullable=False)
    selected_package_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("packages.id", ondelete="SET NULL"))
    session_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    session_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(20), default="active",
        comment="active | closed | abandoned"
    )
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["WhatsAppUser"] = relationship("WhatsAppUser", back_populates="conversations")
    selected_package: Mapped[Optional["Package"]] = relationship("Package", back_populates="conversations")
    messages: Mapped[List["ChatMessage"]] = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_conversations_user_id", "user_id"),
        Index("ix_conversations_status", "status"),
        Index("ix_conversations_session_start", "session_start"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 18. ChatMessage
# ─────────────────────────────────────────────────────────────────────────────
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    direction: Mapped[str] = mapped_column(
        String(10), nullable=False,
        comment="inbound | outbound"
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    intent_category: Mapped[Optional[str]] = mapped_column(String(100))
    intent_confidence: Mapped[Optional[float]] = mapped_column(Float)
    wa_message_id: Mapped[Optional[str]] = mapped_column(String(200), unique=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")

    __table_args__ = (
        Index("ix_chat_messages_conversation_id", "conversation_id"),
        Index("ix_chat_messages_wa_message_id", "wa_message_id"),
        Index("ix_chat_messages_direction", "direction"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 19. SynchronizationLog
# ─────────────────────────────────────────────────────────────────────────────
class SynchronizationLog(Base):
    __tablename__ = "synchronization_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    sync_type: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="running")
    packages_discovered: Mapped[int] = mapped_column(Integer, default=0)
    packages_updated: Mapped[int] = mapped_column(Integer, default=0)
    documents_downloaded: Mapped[int] = mapped_column(Integer, default=0)
    extraction_failures: Mapped[int] = mapped_column(Integer, default=0)
    validation_failures: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_synchronization_logs_status", "status"),
        Index("ix_synchronization_logs_started_at", "started_at"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 20. AuditLog
# ─────────────────────────────────────────────────────────────────────────────
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(100))
    old_values: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB)
    new_values: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB)
    performed_by: Mapped[Optional[str]] = mapped_column(String(200))
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_entity_type", "entity_type"),
        Index("ix_audit_logs_entity_id", "entity_id"),
        Index("ix_audit_logs_created_at", "created_at"),
    )


# Expose all models for Alembic autogenerate
__all__ = [
    "Base",
    "Package",
    "PackageDocument",
    "PackagePrice",
    "Itinerary",
    "Accommodation",
    "TransportDetail",
    "Meal",
    "Inclusion",
    "Exclusion",
    "DepartureDate",
    "CancellationPolicy",
    "PackageFaq",
    "SourceRecord",
    "ExtractionRecord",
    "SourceChunk",
    "WhatsAppUser",
    "Conversation",
    "ChatMessage",
    "SynchronizationLog",
    "AuditLog",
]
