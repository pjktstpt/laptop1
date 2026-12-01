# IRCTC Tourism – AI-Powered WhatsApp Customer Support Chatbot

Production-oriented AI WhatsApp chatbot and Admin Dashboard for answering customer queries about IRCTC Tourism packages using verified package data, hybrid PDF extraction, and Hybrid RAG (SQL + pgvector).

> **Important:** Live crawling (`CRAWLER_ENABLED=false`) and live WhatsApp messaging (`WHATSAPP_ENABLED=false`) are disabled by default. All included fixtures and test PDFs contain clearly labeled **SYNTHETIC TEST DATA** and not real IRCTC information.

---

## Architecture

- **Backend**: Python 3.12+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0 (async), Alembic
- **Database**: PostgreSQL 16 + `pgvector` (20 normalized tables)
- **Crawler & PDF Pipeline**: HTTPX, BeautifulSoup4, PyMuPDF (`pymupdf`), `pdfplumber`, Camelot, PaddleOCR (with graceful fallback)
- **AI / RAG**: Hybrid SQL + `pgvector` semantic retrieval, strict package-ID isolation, pre-send answer validation
- **Workers & Sync**: Celery + Redis + Celery Beat
- **WhatsApp**: Meta WhatsApp Business Cloud API + local mock mode (`POST /api/mock/message`)
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts

---

## Quick Start (Local Development — Mock Mode)

### 1. Environment Configuration
Copy `.env.example` to `.env` (already pre-configured for local development mock mode):
```bash
cp .env.example .env
```

### 2. Backend Setup & Run
```powershell
cd d:\chatbot\irctc-whatsapp-bot\backend
.\venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- API Docs: http://localhost:8000/docs
- Health Check: http://localhost:8000/health
- Mock WhatsApp Chat: `POST http://localhost:8000/api/mock/message` with `{"phone": "+919999999999", "message": "Tell me about Goa package"}`

### 3. Frontend Admin Dashboard
```powershell
cd d:\chatbot\irctc-whatsapp-bot\frontend
npm install
npm run dev
```
- Dashboard URL: http://localhost:5173
- Default dev credentials: `admin` / `dev-admin-password-123` (configured in `.env`)

### 4. Run Automated Tests
```powershell
cd d:\chatbot\irctc-whatsapp-bot\backend
$env:PYTHONPATH = "."
.\venv\Scripts\python -m pytest -v
```

### 5. Docker Compose (Full Stack with PostgreSQL + pgvector + Redis + Celery)
```bash
cd d:\chatbot\irctc-whatsapp-bot
docker-compose up --build
```

---

## Required External Credentials (for Production / Live Mode)

| Variable | Purpose |
|----------|---------|
| `OPENAI_API_KEY` | OpenAI LLM & `text-embedding-3-small` embeddings |
| `WHATSAPP_ACCESS_TOKEN` | Meta WhatsApp Cloud API bearer token |
| `WHATSAPP_PHONE_NUMBER_ID` | Authorized WhatsApp Business phone number ID |
| `WHATSAPP_VERIFY_TOKEN` | Webhook verification challenge token |
| `WHATSAPP_APP_SECRET` | Webhook HMAC-SHA256 signature verification |
| `CRAWLER_ENABLED=true` | Enable only after IRCTC authorization & rate-limit approval |
| `WHATSAPP_ENABLED=true` | Enable only after Meta Business verification |
