from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_default_lang, get_service_name, get_tesseract_cmd
from app.observability.setup import ObservabilityManager
from app.ocr.service import OcrService


@asynccontextmanager
async def lifespan(app: FastAPI):
    obs = ObservabilityManager(get_service_name())
    obs.start()
    app.state.ocr_service = OcrService(get_default_lang(), get_tesseract_cmd())
    try:
        yield
    finally:
        obs.stop()
