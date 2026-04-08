# LuminaLib

Content-aware library API: **FastAPI**, **PostgreSQL** (+ **pgvector**), **JWT auth**, **pluggable storage** (local / MinIO / S3), **LangChain** chat models (**OpenAI**, **Ollama**, **Gemini**, or **mock**), async **summarization** and **review rollup**, and **recommendations** (embedding similarity in Postgres, with tag fallback).

## One-command start

```bash
cp .env.example .env
docker compose up --build
```

- API: `http://localhost:8000` — interactive docs: `http://localhost:8000/docs`
- Postgres: `localhost:5432` (user/password/db: `lumina` / `lumina` / `luminalib`)
- Ollama: `localhost:11434`
- MinIO console: `http://localhost:9001` (only needed if you set `STORAGE_BACKEND=minio`)

After the stack is up, pull models once (large downloads):

```bash
docker compose exec ollama ollama pull llama3
docker compose exec ollama ollama pull nomic-embed-text
```

Postgres uses the **`pgvector/pgvector`** image. Run **`alembic upgrade head`** (or rely on the API entrypoint) so extension **`vector`** and **`book_embeddings`** exist.

If you have no GPU or want a fast smoke test, set **`LLM_BACKEND=mock`** and **`EMBEDDING_BACKEND=mock`** in `.env` (no Ollama/OpenAI calls).

## Configuration

Environment variables are documented in `.env.example`. Important ones:

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | Async SQLAlchemy URL (`postgresql+asyncpg://...`) |
| `DATABASE_URL_SYNC` | Sync URL for Alembic (`postgresql://...`) |
| `JWT_SECRET` | Signing key for **access** tokens |
| `JWT_REFRESH_SECRET` | Signing key for **refresh** tokens (must differ from access) |
| `STORAGE_BACKEND` | `local`, `minio`, or `s3` (AWS; see `AWS_*` / `S3_ENDPOINT_URL`) |
| `LOCAL_STORAGE_PATH` | Directory for local backend (Docker volume `/data/storage`) |
| `LLM_BACKEND` | `openai`, `ollama`, `gemini`, or `mock` (LangChain) |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI chat when `LLM_BACKEND=openai` |
| `GOOGLE_API_KEY`, `GEMINI_MODEL` | Gemini when `LLM_BACKEND=gemini` |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | Ollama chat when `LLM_BACKEND=ollama` |
| `EMBEDDING_BACKEND` | `openai`, `ollama`, `gemini`, or `mock` — must match DB vector size (`EMBEDDING_VECTOR_DIMENSION`) |
| `EMBEDDING_MODEL_OLLAMA` | e.g. `nomic-embed-text` (pull in Ollama) |

## Local development (without Docker)

Use a **Python virtual environment** and **pip** (not Poetry):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requiremnt.txt
export DATABASE_URL_SYNC=postgresql://lumina:lumina@localhost:5432/luminalib
export DATABASE_URL=postgresql+asyncpg://lumina:lumina@localhost:5432/luminalib
alembic upgrade head
uvicorn main:app --reload
```

`requirements.txt` and `requirements-dev.txt` mirror production and dev dependencies; use them if you prefer not to read deps from `pyproject.toml` directly. You still need `pip install -e .` so the `api`, `models`, `schema`, and `utils` packages resolve.

## API overview

All routes except `/health`, `/docs`, and `/auth/signup` + `/auth/login` require `Authorization: Bearer <token>`.

- `POST /auth/signup`, `POST /auth/login` (returns **access + refresh** tokens), `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/change-password`, `GET/PATCH /auth/me`, `GET/PUT /auth/preferences`
- `POST /books` (multipart: `file` + `meta_json`), `GET /books`, `GET/PUT/DELETE /books/{id}`, borrow/return, reviews, analysis
- `GET /recommendations`

See `ARCHITECTURE.md` for design notes.

## Linting

```bash
ruff check api models schema utils main.py alembic
```
