"""
Pydantic v2 schemas for all database models.
Provides request/response validation and serialization.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# ─── Shared Config ────────────────────────────────────────────────────────────
class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ─────────────────────────────────────────────────────────────────────────────
# Package
# ─────────────────────────────────────────────────────────────────────────────
class PackageBase(ORMBase):
    package_code: str
    name: str
    category: Optional[str] = None
    destination: Optional[str] = None
    description: Optional[str] = None
    source_url: Optional[str] = None
    status: str = "active"


class PackageCreate(PackageBase):
    pass


class PackageUpdate(ORMBase):
    name: Optional[str] = None
    category: Optional[str] = None
    destination: Optional[str] = None
    description: Optional[str] = None
    source_url: Optional[str] = None
    status: Optional[str] = None


class PackageResponse(PackageBase):
    id: str
    created_at: datetime
    updated_at: datetime
    last_synced_at: Optional[datetime] = None


class PackageDetailResponse(PackageResponse):
    prices: List["PackagePriceResponse"] = []
    itinerary_days: List["ItineraryResponse"] = []
    accommodations: List["AccommodationResponse"] = []
    transport_details: List["TransportDetailResponse"] = []
    meals: List["MealResponse"] = []
    inclusions: List["InclusionResponse"] = []
    exclusions: List["ExclusionResponse"] = []
    departure_dates: List["DepartureDateResponse"] = []
    cancellation_policies: List["CancellationPolicyResponse"] = []
    faqs: List["PackageFaqResponse"] = []


# ─────────────────────────────────────────────────────────────────────────────
# PackageDocument
# ─────────────────────────────────────────────────────────────────────────────
class PackageDocumentBase(ORMBase):
    package_id: str
    filename: str
    original_url: Optional[str] = None
    file_path: Optional[str] = None
    sha256_hash: Optional[str] = None
    file_size: Optional[int] = None
    version_number: int = 1
    is_current: bool = True
    extraction_status: str = "pending"
    validation_status: Optional[str] = None


class PackageDocumentCreate(PackageDocumentBase):
    pass


class PackageDocumentResponse(PackageDocumentBase):
    id: str
    download_date: Optional[datetime] = None
    created_at: datetime


class PackageDocumentDetailResponse(PackageDocumentResponse):
    extraction_records: List["ExtractionRecordResponse"] = []


# ─────────────────────────────────────────────────────────────────────────────
# PackagePrice
# ─────────────────────────────────────────────────────────────────────────────
class PackagePriceBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    price_type: str
    amount: Decimal
    currency: str = "INR"
    occupancy_type: Optional[str] = None
    age_range: Optional[str] = None
    notes: Optional[str] = None
    source_page: Optional[int] = None
    source_table: Optional[int] = None
    row_number: Optional[int] = None
    validation_status: Optional[str] = None


class PackagePriceCreate(PackagePriceBase):
    pass


class PackagePriceResponse(PackagePriceBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# Itinerary
# ─────────────────────────────────────────────────────────────────────────────
class ItineraryBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    day_number: int
    destination: Optional[str] = None
    activities: Optional[List[Any]] = None
    meals_included: Optional[Dict[str, Any]] = None
    hotel_name: Optional[str] = None
    notes: Optional[str] = None
    source_page: Optional[int] = None
    source_table: Optional[int] = None
    row_number: Optional[int] = None
    validation_status: Optional[str] = None


class ItineraryCreate(ItineraryBase):
    pass


class ItineraryResponse(ItineraryBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# Accommodation
# ─────────────────────────────────────────────────────────────────────────────
class AccommodationBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    city: Optional[str] = None
    hotel_name: Optional[str] = None
    hotel_category: Optional[str] = None
    room_type: Optional[str] = None
    num_nights: Optional[int] = None
    check_in_day: Optional[int] = None
    check_out_day: Optional[int] = None
    notes: Optional[str] = None
    validation_status: Optional[str] = None
    source_page: Optional[int] = None


class AccommodationCreate(AccommodationBase):
    pass


class AccommodationResponse(AccommodationBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# TransportDetail
# ─────────────────────────────────────────────────────────────────────────────
class TransportDetailBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    transport_type: str
    train_number: Optional[str] = None
    train_name: Optional[str] = None
    boarding_station: Optional[str] = None
    deboarding_station: Optional[str] = None
    departure_time: Optional[str] = None
    arrival_time: Optional[str] = None
    class_type: Optional[str] = None
    notes: Optional[str] = None
    source_page: Optional[int] = None
    validation_status: Optional[str] = None


class TransportDetailCreate(TransportDetailBase):
    pass


class TransportDetailResponse(TransportDetailBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# Meal
# ─────────────────────────────────────────────────────────────────────────────
class MealBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    meal_type: str
    day_number: Optional[int] = None
    location: Optional[str] = None
    description: Optional[str] = None
    is_included: bool = True
    notes: Optional[str] = None
    source_page: Optional[int] = None


class MealCreate(MealBase):
    pass


class MealResponse(MealBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# Inclusion / Exclusion
# ─────────────────────────────────────────────────────────────────────────────
class InclusionBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    item_description: str
    category: Optional[str] = None
    source_page: Optional[int] = None
    row_number: Optional[int] = None


class InclusionCreate(InclusionBase):
    pass


class InclusionResponse(InclusionBase):
    id: str
    created_at: datetime


class ExclusionBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    item_description: str
    category: Optional[str] = None
    source_page: Optional[int] = None
    row_number: Optional[int] = None


class ExclusionCreate(ExclusionBase):
    pass


class ExclusionResponse(ExclusionBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# DepartureDate
# ─────────────────────────────────────────────────────────────────────────────
class DepartureDateBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    departure_date: date
    boarding_station: Optional[str] = None
    available_seats: Optional[int] = None
    booking_deadline: Optional[date] = None
    notes: Optional[str] = None
    validation_status: Optional[str] = None
    source_page: Optional[int] = None


class DepartureDateCreate(DepartureDateBase):
    pass


class DepartureDateResponse(DepartureDateBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# CancellationPolicy
# ─────────────────────────────────────────────────────────────────────────────
class CancellationPolicyBase(ORMBase):
    package_id: str
    document_id: Optional[str] = None
    days_before_departure_min: int
    days_before_departure_max: Optional[int] = None
    charge_percentage: Decimal
    charge_amount: Optional[Decimal] = None
    description: Optional[str] = None
    source_page: Optional[int] = None
    row_number: Optional[int] = None


class CancellationPolicyCreate(CancellationPolicyBase):
    pass


class CancellationPolicyResponse(CancellationPolicyBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# PackageFaq
# ─────────────────────────────────────────────────────────────────────────────
class PackageFaqBase(ORMBase):
    package_id: str
    question: str
    answer: Optional[str] = None
    category: Optional[str] = None
    source_page: Optional[int] = None


class PackageFaqCreate(PackageFaqBase):
    pass


class PackageFaqResponse(PackageFaqBase):
    id: str
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# SourceRecord
# ─────────────────────────────────────────────────────────────────────────────
class SourceRecordResponse(ORMBase):
    id: str
    package_id: str
    document_id: Optional[str] = None
    page_number: Optional[int] = None
    table_number: Optional[int] = None
    row_number: Optional[int] = None
    col_number: Optional[int] = None
    field_name: str
    raw_value: Optional[str] = None
    normalized_value: Optional[str] = None
    bounding_box: Optional[Dict[str, Any]] = None
    extraction_method: Optional[str] = None
    confidence_score: Optional[float] = None
    validation_status: Optional[str] = None
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# ExtractionRecord
# ─────────────────────────────────────────────────────────────────────────────
class ExtractionRecordResponse(ORMBase):
    id: str
    document_id: str
    page_number: Optional[int] = None
    extraction_method: str
    table_count: Optional[int] = None
    text_length: Optional[int] = None
    has_tables: bool = False
    has_images: bool = False
    is_scanned: bool = False
    ocr_confidence: Optional[float] = None
    status: str
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# SourceChunk
# ─────────────────────────────────────────────────────────────────────────────
class SourceChunkResponse(ORMBase):
    id: str
    package_id: str
    document_id: Optional[str] = None
    chunk_text: str
    chunk_type: Optional[str] = None
    page_number: Optional[int] = None
    section_name: Optional[str] = None
    token_count: Optional[int] = None
    metadata_: Optional[Dict[str, Any]] = Field(None, alias="metadata")
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# WhatsAppUser
# ─────────────────────────────────────────────────────────────────────────────
class WhatsAppUserBase(ORMBase):
    phone_number: str
    display_name: Optional[str] = None
    wa_id: str
    is_blocked: bool = False


class WhatsAppUserCreate(WhatsAppUserBase):
    pass


class WhatsAppUserResponse(WhatsAppUserBase):
    id: str
    first_seen_at: datetime
    last_active_at: datetime
    total_conversations: int


# ─────────────────────────────────────────────────────────────────────────────
# Conversation
# ─────────────────────────────────────────────────────────────────────────────
class ConversationBase(ORMBase):
    user_id: str
    selected_package_id: Optional[str] = None
    status: str = "active"


class ConversationCreate(ConversationBase):
    pass


class ConversationResponse(ConversationBase):
    id: str
    session_start: datetime
    session_end: Optional[datetime] = None
    message_count: int
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# ChatMessage
# ─────────────────────────────────────────────────────────────────────────────
class ChatMessageBase(ORMBase):
    conversation_id: str
    direction: str
    content: str
    intent_category: Optional[str] = None
    intent_confidence: Optional[float] = None
    wa_message_id: Optional[str] = None
    is_duplicate: bool = False


class ChatMessageCreate(ChatMessageBase):
    pass


class ChatMessageResponse(ChatMessageBase):
    id: str
    delivered_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# SynchronizationLog
# ─────────────────────────────────────────────────────────────────────────────
class SynchronizationLogResponse(ORMBase):
    id: str
    sync_type: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: str
    packages_discovered: int
    packages_updated: int
    documents_downloaded: int
    extraction_failures: int
    validation_failures: int
    error_summary: Optional[str] = None
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# AuditLog
# ─────────────────────────────────────────────────────────────────────────────
class AuditLogResponse(ORMBase):
    id: str
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    old_values: Optional[Dict[str, Any]] = None
    new_values: Optional[Dict[str, Any]] = None
    performed_by: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime


# ─────────────────────────────────────────────────────────────────────────────
# Pagination
# ─────────────────────────────────────────────────────────────────────────────
class PaginatedResponse(ORMBase):
    total: int
    page: int
    page_size: int
    items: List[Any]


# Resolve forward references
PackageDetailResponse.model_rebuild()
