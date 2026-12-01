"""Process all pending documents through the PDF extraction pipeline."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.database.connection import close_db, db_session, init_db
from app.database.models import PackageDocument


async def main() -> None:
    await init_db()
    try:
        from app.extraction.extraction_pipeline import ExtractionPipeline
        pipeline = ExtractionPipeline()
    except ImportError as exc:
        print(f"ExtractionPipeline not yet available: {exc}")
        await close_db()
        return

    async with db_session() as session:
        res = await session.execute(
            select(PackageDocument).where(PackageDocument.extraction_status == "pending")
        )
        pending = res.scalars().all()
        print(f"Found {len(pending)} pending documents.")
        for doc in pending:
            print(f"Processing document {doc.id} ({doc.filename})...")
            await pipeline.process_document(doc.id)

    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
