"""Trigger a full package synchronization cycle."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.synchronization.sync_service import SyncService


async def main() -> None:
    service = SyncService()
    result = await service.full_sync()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
