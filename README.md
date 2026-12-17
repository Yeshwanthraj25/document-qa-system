# Document Question Answering API

A FastAPI service for asking questions about uploaded PDF, TXT, and Markdown (`.md`) documents. It extracts text, splits it into passages, stores passage embeddings in PostgreSQL with pgvector, retrieves relevant passages, and generates answers with citations. Chat messages and citation metadata are stored for later retrieval. The system is generic document QA; resumes and job descriptions are practical examples of documents it can handle.

## Features

- PDF, UTF-8 TXT, and UTF-8 Markdown upload, parsing, chunking, and embedding.
- Similarity search over one document or across the document collection.
- Retrieval augmented question answering with passage citations and a relevance threshold.
- Document listing, details, and deletion.
- Paginated chat history across all questions or filtered by document.
- Structured API errors and request IDs.
- Fresher job scraping, rule-based matching, LLM extraction, and Telegram alerts.

## Requirements

- Python 3.12
- PostgreSQL with the `vector` extension enabled
- A Cloudflare account with Workers AI access
- [uv](https://docs.astral.sh/uv/)

## Setup

From this directory, install the project and development dependencies:

```bash
uv sync --group dev
```

Copy `.env.example` to `.env` and set `DB_URL`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN`. Keep `.env` private; it is ignored by Git.

Apply the database migrations:

```bash
uv run --directory document-qa-system alembic upgrade head
```

Start the API from the project directory:

```bash
uv run uvicorn main:app --app-dir document-qa-system --reload
```

Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

## API overview

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/documents/upload` | Upload a PDF, TXT, or Markdown file for indexing |
| `GET` | `/api/v1/documents/list` | List documents with pagination |
| `GET` | `/api/v1/documents/{document_id}` | Get document metadata |
| `DELETE` | `/api/v1/documents/{document_id}` | Delete a document and its indexed content |
| `POST` | `/api/v1/chat/query` | Ask a question; optionally pass `document_id` and `top_k` |
| `GET` | `/api/v1/chat/history` | Read paginated history; optionally filter by `document_id` |
| `GET` | `/api/v1/chat/history/{document_id}` | Read history for one document |

The chat history endpoint accepts `skip` and `limit` query parameters. Query responses include the passages cited by the generated answer. History stores citation metadata without passage text.

## Job alerts

Create a Telegram bot by messaging [@BotFather](https://t.me/BotFather) and running `/newbot`. Copy the bot token into `TELEGRAM_BOT_TOKEN` in `.env`. Start a chat with your new bot by opening its link and pressing **Start**, then get the chat ID from `https://api.telegram.org/bot<TOKEN>/getUpdates` and set `TELEGRAM_CHAT_ID` in `.env`. Keep the token private.

The job endpoints are:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/jobs/scrape` | Fetch job posts, extract details, and save jobs matching configured rules |
| `POST` | `/api/v1/jobs/notify` | Send saved, matched jobs that have not been notified to your Telegram chat |
| `GET` | `/api/v1/jobs` | List saved jobs with optional status, limit, and offset |
| `GET` | `/api/v1/jobs/{source_id}` | Get one saved job |

Call `/scrape` and then `/notify` to try the flow manually in Swagger or Postman. The Telegram Bot API is free to use.

### Schedule alerts daily on Windows

The runner scrapes new posts, retries unfinished posts, sends pending matched jobs to Telegram, and writes rotating logs under `document-qa-system/logs/`. Test it manually from PowerShell:

```powershell
& "Y:\Project\document qa\document-qa-system\run_daily_jobs.ps1"
```

To run it every day at 8:00 AM IST, open **Task Scheduler** → **Create Basic Task**. Choose a daily trigger at 8:00 AM. For the action, select **Start a program**:

- Program: `powershell.exe`
- Arguments: `-NoProfile -ExecutionPolicy Bypass -File "Y:\Project\document qa\document-qa-system\run_daily_jobs.ps1"`
- Start in: `Y:\Project\document qa\document-qa-system`

In the task properties, enable **Run task as soon as possible after a scheduled start is missed**. The PC must be on (or able to wake) at the scheduled time; this local Windows task cannot run while the PC is shut down.

## Tests

Run the test suite from this directory:

```bash
uv run pytest
```

The unit tests mock external AI and database operations, so they do not require a live Cloudflare or PostgreSQL connection.

## Project layout

- `document-qa-system/src/routes`: FastAPI endpoints.
- `document-qa-system/src/services`: document and chat workflows.
- `document-qa-system/src/repository`: SQLAlchemy data access and schema.
- `document-qa-system/src/client`: embedding and language model clients.
- `document-qa-system/migrations`: Alembic database migrations.
- `document-qa-system/tests`: unit tests.
- `document-qa-system/api`: API specification and ER diagram.
