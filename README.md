# news-ocr

FastAPI service that extracts text from news images with Tesseract OCR. Built from the
[skeleton-fast-api-co-work-claude](https://github.com/svnviet/skeleton-fast-api-co-work-claude)
conventions (see `CLAUDE.md`).

## Setup
1. Install Python 3.11+ and the [Tesseract binary](https://github.com/UB-Mannheim/tesseract/wiki).
2. `pip install -r requirements.txt`
3. `cp .env.example .env` and set at least `API_KEY` (and `TESSERACT_CMD` on Windows if needed).

## Run
```
uvicorn app.main:app --reload
```
Docs: http://127.0.0.1:8000/docs

- `GET /health` (open)
- `POST /ocr` (header `X-API-Key`; multipart `file`, optional `lang`)

## Test / lint
```
pytest
ruff check . && ruff format --check .
```

## Observability
Reports to the OBS platform via `svn-obskit` (fail-open). Set the `OBSKIT_*` variables from `.env.example`.
