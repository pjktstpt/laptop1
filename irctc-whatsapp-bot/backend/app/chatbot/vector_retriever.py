"""Vector semantic retriever with mandatory package_id isolation."""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List, Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chatbot.sql_retriever import resolve_mock_slug
from app.config import get_settings
from app.database.models import SourceChunk

logger = structlog.get_logger(__name__)

EMBEDDING_DIM = 1536

_MOCK_CHUNKS: Dict[str, List[Dict[str, Any]]] = {
    "goa": [
        {
            "chunk_id": "goa-c1",
            "section_name": "Package Overview",
            "page_number": 1,
            "chunk_text": "Goa Beach Paradise is a 5-day / 4-night IRCTC domestic rail tour departing from Mumbai CSMT to Madgaon by Jan Shatabdi Express.",
        },
        {
            "chunk_id": "goa-c2",
            "section_name": "Booking & Special Requirements",
            "page_number": 7,
            "chunk_text": "Valid government photo ID (Aadhaar, Passport, Voter ID) is mandatory for all passengers. Senior citizen assistance and wheelchair support at railway stations are available on prior request.",
        },
        {
            "chunk_id": "goa-c3",
            "section_name": "Sightseeing Highlights",
            "page_number": 3,
            "chunk_text": "Covers North Goa beaches (Calangute, Baga, Anjuna), Fort Aguada, Old Goa churches, Mandovi River Cruise, and Dudhsagar Waterfalls.",
        },
    ],
    "kerala": [
        {
            "chunk_id": "kerala-c1",
            "section_name": "Package Overview",
            "page_number": 1,
            "chunk_text": "Kerala Backwaters Delight is a 7-day / 6-night tour covering Cochin, Munnar tea estates, Thekkady wildlife sanctuary, and an Alleppey houseboat cruise.",
        },
        {
            "chunk_id": "kerala-c2",
            "section_name": "Booking & Special Requirements",
            "page_number": 7,
            "chunk_text": "Carry light woolens for Munnar and valid photo ID for houseboat check-in. Vegetarian and Jain meal preferences can be arranged with 48 hours notice.",
        },
    ],
    "rajasthan": [
        {
            "chunk_id": "raj-c1",
            "section_name": "Package Overview",
            "page_number": 1,
            "chunk_text": "Rajasthan Royal Heritage Tour covers Jaipur, Jodhpur, and Udaipur over 8 days with 3AC Rajdhani rail connectivity and heritage hotel stays.",
        },
        {
            "chunk_id": "raj-c2",
            "section_name": "Booking & Policies",
            "page_number": 6,
            "chunk_text": "Cancellation charges are 20% for cancellations 15 or more days before departure. Original photo ID required at hotel check-in.",
        },
    ],
    "kashmir": [
        {
            "chunk_id": "ksm-c1",
            "section_name": "Package Overview",
            "page_number": 1,
            "chunk_text": "Kashmir Valley Snow Retreat is a 6-day air package from New Delhi to Srinagar featuring Dal Lake houseboat stay and Gulmarg Gondola ride.",
        },
    ],
    "himachal": [
        {
            "chunk_id": "him-c1",
            "section_name": "Package Overview",
            "page_number": 1,
            "chunk_text": "Himachal Pradesh Adventure spans 7 days across Shimla and Manali including the Kalka-Shimla Shivalik Deluxe Toy Train experience.",
        },
    ],
    "kashi": [
        {
            "chunk_id": "kashi-c1",
            "section_name": "Package Overview",
            "page_number": 1,
            "chunk_text": "Kashi Yatra Pilgrimage is a 4-day spiritual tour visiting Varanasi, Kashi Vishwanath Temple, Ganga Aarti, Sarnath, and Prayagraj Triveni Sangam.",
        },
        {
            "chunk_id": "kashi-c2",
            "section_name": "Special Requirements",
            "page_number": 5,
            "chunk_text": "Senior citizen escort assistance and pure vegetarian sattvic meals are provided throughout the Kashi Yatra pilgrimage.",
        },
    ],
}


class VectorRetriever:
    """Semantic search over document chunks with mandatory package_id filtering."""

    def __init__(
        self,
        db_session: Optional[AsyncSession] = None,
        mock_mode: Optional[bool] = None,
        openai_client: Any = None,
    ) -> None:
        settings = get_settings()
        self.db = db_session
        self.mock_mode = settings.mock_mode if mock_mode is None else mock_mode
        self.openai_client = openai_client
        self.embedding_model = settings.openai_embedding_model

    async def embed_query(self, text: str) -> List[float]:
        """Generate an embedding vector using OpenAI or a deterministic mock fallback."""
        if not self.mock_mode and self.openai_client is not None:
            try:
                resp = self.openai_client.embeddings.create(
                    model=self.embedding_model,
                    input=text,
                )
                return list(resp.data[0].embedding)
            except Exception as exc:
                logger.warning("OpenAI embedding failed, falling back to deterministic vector", error=str(exc))

        return self._deterministic_embedding(text)

    @staticmethod
    def _deterministic_embedding(text: str) -> List[float]:
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        vals: List[float] = []
        for i in range(EMBEDDING_DIM):
            b = seed[i % len(seed)]
            vals.append(((b + (i % 17)) % 255) / 255.0 - 0.5)
        norm = math.sqrt(sum(v * v for v in vals)) or 1.0
        return [v / norm for v in vals]

    async def semantic_search(
        self,
        query: str,
        package_id: Any,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """Retrieve relevant chunks strictly belonging to package_id."""
        if package_id is None or package_id == "":
            return []

        if self.mock_mode or self.db is None:
            return self._mock_keyword_search(query, package_id, top_k=top_k)

        try:
            query_embedding = await self.embed_query(query)
            stmt = (
                select(SourceChunk)
                .where(
                    SourceChunk.package_id == str(package_id),
                    SourceChunk.embedding.is_not(None),
                )
                .order_by(SourceChunk.embedding.cosine_distance(query_embedding))
                .limit(top_k)
            )
            rows = (await self.db.execute(stmt)).scalars().all()
            if rows:
                return [
                    {
                        "chunk_id": r.id,
                        "package_id": r.package_id,
                        "chunk_text": r.chunk_text,
                        "section_name": r.section_name or "Document",
                        "page_number": r.page_number,
                        "score": 0.85,
                    }
                    for r in rows
                ]
        except Exception as exc:
            logger.warning("pgvector search failed, falling back to DB keyword search", error=str(exc))

        return await self._db_keyword_fallback(query, package_id, top_k=top_k)

    async def _db_keyword_fallback(
        self, query: str, package_id: Any, top_k: int
    ) -> List[Dict[str, Any]]:
        if self.db is None:
            return []
        try:
            stmt = (
                select(SourceChunk)
                .where(SourceChunk.package_id == str(package_id))
                .limit(50)
            )
            rows = (await self.db.execute(stmt)).scalars().all()
            query_terms = {t for t in query.lower().split() if len(t) > 2}
            scored = []
            for r in rows:
                text_lower = r.chunk_text.lower()
                hits = sum(1 for term in query_terms if term in text_lower)
                score = hits / max(len(query_terms), 1)
                scored.append(
                    (
                        score,
                        {
                            "chunk_id": r.id,
                            "package_id": r.package_id,
                            "chunk_text": r.chunk_text,
                            "section_name": r.section_name or "Document",
                            "page_number": r.page_number,
                            "score": round(score, 3),
                        },
                    )
                )
            scored.sort(key=lambda item: item[0], reverse=True)
            return [item[1] for item in scored[:top_k]]
        except Exception as exc:
            logger.warning("DB keyword fallback failed", error=str(exc))
            return []

    @staticmethod
    def _mock_keyword_search(
        query: str, package_id: Any, top_k: int
    ) -> List[Dict[str, Any]]:
        slug = resolve_mock_slug(package_id)
        if slug and slug in _MOCK_CHUNKS:
            chunks = _MOCK_CHUNKS[slug]
        else:
            from app.chatbot.extracted_catalog import (
                build_chunks_for_extracted,
                get_extracted_package,
            )

            extracted = get_extracted_package(package_id)
            if not extracted:
                return []
            chunks = build_chunks_for_extracted(extracted)

        query_terms = {t.strip("?.,!") for t in query.lower().split() if len(t) > 2}
        scored: List[tuple[float, Dict[str, Any]]] = []
        for chunk in chunks:
            haystack = f"{chunk['section_name']} {chunk['chunk_text']}".lower()
            hits = sum(1 for term in query_terms if term in haystack)
            score = (hits / max(len(query_terms), 1)) if query_terms else 0.5
            scored.append(
                (
                    score,
                    {
                        "chunk_id": chunk["chunk_id"],
                        "package_id": package_id,
                        "chunk_text": chunk["chunk_text"],
                        "section_name": chunk["section_name"],
                        "page_number": chunk["page_number"],
                        "score": round(max(score, 0.25), 3),
                    },
                )
            )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:top_k]]
