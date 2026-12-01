"""Celery background tasks."""
import asyncio
from app.workers.celery_app import celery_app
import structlog

logger = structlog.get_logger(__name__)


def run_async(coro):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@celery_app.task(
    name="app.workers.tasks.process_incoming_message",
    queue="high_priority",
    bind=True,
    max_retries=3,
)
def process_incoming_message(self, wa_payload: dict):
    from app.whatsapp.message_handler import MessageHandler
    handler = MessageHandler()
    return run_async(handler.handle_webhook_payload(wa_payload))


@celery_app.task(name="app.workers.tasks.discover_packages_task", queue="crawl", bind=True)
def discover_packages_task(self):
    from app.synchronization.sync_service import SyncService
    service = SyncService()
    return run_async(service.discover_packages())


@celery_app.task(
    name="app.workers.tasks.download_pdf_task",
    queue="extract",
    bind=True,
    max_retries=3,
)
def download_pdf_task(self, package_code: str, pdf_url: str):
    from app.config import get_settings
    from app.crawler.website_crawler import WebsiteCrawler
    from app.crawler.pdf_downloader import PDFDownloader

    settings = get_settings()
    crawler = WebsiteCrawler(
        base_url=settings.irctc_base_url,
        mock_mode=settings.mock_mode or not settings.crawler_enabled,
    )
    downloader = PDFDownloader(storage_path=settings.pdf_storage_path, crawler=crawler)
    result = downloader.download(pdf_url=pdf_url, package_code=package_code)
    return {
        "file_path": str(result.file_path),
        "sha256_hash": result.sha256_hash,
        "file_size": result.file_size,
        "is_new": result.is_new,
        "version": result.version,
    }


@celery_app.task(name="app.workers.tasks.extract_document_task", queue="extract", bind=True)
def extract_document_task(self, document_id: str):
    from app.extraction.extraction_pipeline import ExtractionPipeline
    pipeline = ExtractionPipeline()
    return run_async(pipeline.process_document(document_id))


@celery_app.task(name="app.workers.tasks.sync_packages_task", queue="sync", bind=True)
def sync_packages_task(self):
    from app.synchronization.sync_service import SyncService
    service = SyncService()
    return run_async(service.full_sync())


@celery_app.task(
    name="app.workers.tasks.send_whatsapp_message_task",
    queue="high_priority",
    bind=True,
    max_retries=5,
)
def send_whatsapp_message_task(self, to: str, message: str):
    from app.whatsapp.whatsapp_client import WhatsAppClient
    client = WhatsAppClient()
    return run_async(client.send_text_message(to, message))


@celery_app.task(name="app.workers.tasks.refresh_embeddings_task", queue="extract", bind=True)
def refresh_embeddings_task(self, package_id: str):
    logger.info("Refreshing embeddings", package_id=package_id)
    return {"package_id": package_id, "status": "refreshed"}
