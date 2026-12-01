"""
Package Matcher for IRCTC Tourism Chatbot.

Matches user query to packages in the database using exact code, fuzzy name,
semantic, and destination matching strategies.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from typing import List, Optional, Any

try:
    from app.monitoring.logger import get_logger
    logger = get_logger(__name__)
except Exception:
    import logging
    logger = logging.getLogger(__name__)

# Confidence thresholds
HIGH_CONFIDENCE = 0.80
CLARIFICATION_THRESHOLD = 0.65  # below this → needs_clarification=True
SIMILARITY_SPREAD = 0.10  # if top-2 within this range → clarification


@dataclass
class MatchResult:
    matched_packages: List[dict] = field(default_factory=list)
    confidence: float = 0.0
    needs_clarification: bool = False
    match_strategy: str = "none"
    clarification_message: Optional[str] = None

    @property
    def has_match(self) -> bool:
        return len(self.matched_packages) > 0

    @property
    def single_match(self) -> Optional[dict]:
        if len(self.matched_packages) == 1:
            return self.matched_packages[0]
        return None


class PackageMatcher:
    """
    Matches user query text / entities to packages.

    Strategies (in order of precedence):
      1. exact_code_match  – exact package_code lookup
      2. fuzzy_name_match  – difflib on package names
      3. destination_match – match by destination keyword
      4. semantic_match    – placeholder (requires embeddings in production)
    """

    def __init__(self, db_session=None, mock_mode: bool = True):
        self.db = db_session
        self.mock_mode = mock_mode
        self._mock_packages: List[dict] = self._build_mock_packages()

    # ------------------------------------------------------------------
    # Mock data
    # ------------------------------------------------------------------

    @staticmethod
    def _build_mock_packages() -> List[dict]:
        return [
            {
                "id": 1,
                "package_code": "GOA-001",
                "name": "Goa Beach Paradise",
                "destination": "goa",
                "duration_days": 5,
                "base_price": 15000,
            },
            {
                "id": 2,
                "package_code": "KER-002",
                "name": "Kerala Backwaters Delight",
                "destination": "kerala",
                "duration_days": 7,
                "base_price": 22000,
            },
            {
                "id": 3,
                "package_code": "RAJ-003",
                "name": "Rajasthan Royal Heritage Tour",
                "destination": "rajasthan",
                "duration_days": 8,
                "base_price": 28000,
            },
            {
                "id": 4,
                "package_code": "KSM-004",
                "name": "Kashmir Valley Snow Retreat",
                "destination": "kashmir",
                "duration_days": 6,
                "base_price": 35000,
            },
            {
                "id": 5,
                "package_code": "HIM-005",
                "name": "Himachal Pradesh Adventure",
                "destination": "himachal",
                "duration_days": 7,
                "base_price": 20000,
            },
        ]

        # Append real extracted IRCTC packages (e.g. Mumbai origin)
        from app.chatbot.extracted_catalog import get_extracted_packages

        packages = list(packages) if False else None  # replaced below
        packages = [
            {"id": 1, "package_code": "GOA-001", "name": "Goa Beach Paradise", "destination": "goa", "duration_days": 5, "base_price": 15000},
            {"id": 2, "package_code": "KER-002", "name": "Kerala Backwaters Delight", "destination": "kerala", "duration_days": 7, "base_price": 22000},
            {"id": 3, "package_code": "RAJ-003", "name": "Rajasthan Royal Heritage Tour", "destination": "rajasthan", "duration_days": 8, "base_price": 28000},
            {"id": 4, "package_code": "KSM-004", "name": "Kashmir Valley Snow Retreat", "destination": "kashmir", "duration_days": 6, "base_price": 35000},
            {"id": 5, "package_code": "HIM-005", "name": "Himachal Pradesh Adventure", "destination": "himachal", "duration_days": 7, "base_price": 20000},
        ]
        for ep in get_extracted_packages():
            packages.append(
                {
                    "id": ep["id"],
                    "package_code": ep["code"],
                    "code": ep["code"],
                    "name": ep["name"],
                    "destination": (ep.get("destination") or "").lower(),
                    "origin": (ep.get("origin") or "Mumbai").lower(),
                    "duration": ep.get("duration", ""),
                    "category": ep.get("category", "domestic"),
                    "base_price": ep.get("starting_price_inr") or 0,
                    "source_url": ep.get("source_url", ""),
                }
            )
        return packages

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def match(
        self,
        query: str,
        entities: Optional[dict] = None,
        session_package_id: Optional[int] = None,
    ) -> MatchResult:
        """
        Main entry point.  Returns best MatchResult.
        """
        entities = entities or {}

        # 1. If session already has a package, use it (unless query changes it)
        if session_package_id and not entities.get("package_code") and not entities.get("destination"):
            pkg = self._get_package_by_id(session_package_id)
            if pkg:
                return MatchResult(
                    matched_packages=[pkg],
                    confidence=1.0,
                    match_strategy="session",
                )

        # 2. Exact code match (via entities or raw query)
        code_candidate = entities.get("package_code") or query.strip()
        if code_candidate:
            result = self.exact_code_match(code_candidate)
            if result.has_match:
                return result

        # 3. Destination match
        if entities.get("destination"):
            result = self.destination_match(entities["destination"])
            if result.has_match:
                return result

        # 4. Fuzzy name match against query
        result = self.fuzzy_name_match(query)
        if result.has_match and result.confidence >= CLARIFICATION_THRESHOLD:
            return result

        # 5. Return empty with clarification
        return MatchResult(
            matched_packages=[],
            confidence=0.0,
            needs_clarification=True,
            match_strategy="none",
            clarification_message=(
                "I couldn't identify which package you're asking about. "
                "Could you please provide the package code or destination name?"
            ),
        )

    def exact_code_match(self, code: str) -> MatchResult:
        """Match by exact package_code (case-insensitive)."""
        packages = self._get_all_packages()
        code_upper = code.upper().strip()
        matches = [p for p in packages if p["package_code"].upper() == code_upper]
        if matches:
            return MatchResult(
                matched_packages=matches[:1],
                confidence=1.0,
                match_strategy="exact_code",
            )
        return MatchResult(confidence=0.0, match_strategy="exact_code")

    def fuzzy_name_match(self, query: str) -> MatchResult:
        """Fuzzy match query against package names using difflib."""
        packages = self._get_all_packages()
        query_lower = query.lower().strip()
        if not query_lower:
            return MatchResult(confidence=0.0, match_strategy="fuzzy_name")

        stop_words = {
            "give", "me", "details", "detail", "about", "tell", "show", "info",
            "information", "package", "packages", "pacakage", "tour", "tours",
            "of", "for", "the", "a", "an", "in", "on", "is", "are", "please",
            "what", "which", "all", "list", "from", "ex", "with", "and",
        }
        import re as _re
        raw_tokens = [t for t in _re.findall(r"[a-z0-9]+", query_lower) if len(t) >= 2]
        clean_tokens = [t for t in raw_tokens if t not in stop_words] or raw_tokens
        clean_query = " ".join(clean_tokens)

        scored: List[tuple[float, dict]] = []
        for pkg in packages:
            name_lower = pkg["name"].lower()
            dest_lower = pkg.get("destination", "").lower()
            name_tokens = [t for t in _re.findall(r"[a-z0-9]+", name_lower + " " + dest_lower) if len(t) >= 2 and t not in stop_words]

            # SequenceMatcher ratio on cleaned query vs name
            ratio = difflib.SequenceMatcher(None, clean_query, name_lower).ratio()
            # Word-level fuzzy similarity (handles typos like vanadarshan -> vandarshan)
            best_word_sim = 0.0
            if clean_tokens and name_tokens:
                word_sims = [
                    max(difflib.SequenceMatcher(None, qt, nt).ratio() for nt in name_tokens)
                    for qt in clean_tokens
                ]
                best_word_sim = sum(word_sims) / len(word_sims)

            # Word overlap boost
            query_words = set(clean_tokens)
            name_words = set(name_tokens)
            overlap = len(query_words & name_words) / max(len(query_words), 1)

            combined = max(ratio * 0.6 + overlap * 0.4, best_word_sim * 0.88 + overlap * 0.12)
            if len(clean_query) >= 3 and (clean_query in name_lower or (dest_lower and clean_query in dest_lower)):
                combined = max(combined, 0.82)
            scored.append((combined, pkg))

        scored.sort(key=lambda x: x[0], reverse=True)
        if not scored:
            return MatchResult(confidence=0.0, match_strategy="fuzzy_name")

        top_score, top_pkg = scored[0]
        if top_score < CLARIFICATION_THRESHOLD:
            return MatchResult(confidence=top_score, match_strategy="fuzzy_name")

        # Check if top-2 are ambiguous
        if len(scored) > 1:
            second_score = scored[1][0]
            if top_score - second_score < SIMILARITY_SPREAD and second_score > CLARIFICATION_THRESHOLD:
                # Multiple good matches → need clarification
                top_packages = [pkg for score, pkg in scored[:3] if score >= CLARIFICATION_THRESHOLD]
                names = ", ".join(p["name"] for p in top_packages)
                return MatchResult(
                    matched_packages=top_packages,
                    confidence=top_score,
                    needs_clarification=True,
                    match_strategy="fuzzy_name",
                    clarification_message=(
                        f"I found multiple matching packages: {names}. "
                        "Which one are you interested in? Please share the package code."
                    ),
                )

        return MatchResult(
            matched_packages=[top_pkg],
            confidence=top_score,
            match_strategy="fuzzy_name",
        )

    def destination_match(self, destination: str) -> MatchResult:
        """Match packages by destination keyword."""
        packages = self._get_all_packages()
        dest_lower = destination.lower()
        matches = [p for p in packages if dest_lower in p.get("destination", "").lower()
                   or dest_lower in p["name"].lower()]

        if not matches:
            return MatchResult(confidence=0.0, match_strategy="destination")

        if len(matches) == 1:
            return MatchResult(
                matched_packages=matches,
                confidence=0.85,
                match_strategy="destination",
            )

        # Multiple packages for destination → clarify
        names = "\n".join(
            f"• {p['package_code']}: {p['name']} ({p['duration_days']} days)"
            for p in matches
        )
        return MatchResult(
            matched_packages=matches,
            confidence=0.70,
            needs_clarification=True,
            match_strategy="destination",
            clarification_message=(
                f"I found {len(matches)} packages for {destination.title()}:\n"
                f"{names}\n\nWhich package would you like to know more about?"
            ),
        )

    def semantic_match(self, query: str, query_embedding: Optional[list] = None) -> MatchResult:
        """
        Semantic match using embeddings.
        In mock mode: delegates to fuzzy_name_match.
        In production: would use cosine similarity against package embeddings.
        """
        if self.mock_mode or query_embedding is None:
            return self.fuzzy_name_match(query)

        # Production: vector search against package_embeddings table
        # (would be implemented with pgvector queries)
        return self.fuzzy_name_match(query)

    # ------------------------------------------------------------------
    # DB / Mock helpers
    # ------------------------------------------------------------------

    def _get_all_packages(self) -> List[dict]:
        if self.mock_mode or self.db is None:
            return self._mock_packages
        try:
            from app.database.models import Package
            rows = self.db.query(Package).filter(Package.status == "active").all()
            return [
                {
                    "id": r.id,
                    "package_code": r.package_code,
                    "name": r.name,
                    "destination": r.destination or "",
                    "duration_days": getattr(r, "duration_days", None),
                    "base_price": float(r.base_price) if getattr(r, "base_price", None) else 0,
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("db_package_fetch_failed", error=str(exc))
            return self._mock_packages

    def _get_package_by_id(self, package_id: int) -> Optional[dict]:
        packages = self._get_all_packages()
        for p in packages:
            if p["id"] == package_id:
                return p
        return None
