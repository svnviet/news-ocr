from fastapi import APIRouter, Depends, FastAPI, File, Form, UploadFile

from app.auth.api_key import require_api_key
from app.core.config import get_service_name
from app.lifecycle.lifespan import lifespan
from app.observability.setup import ObservabilityManager
from app.ocr.deps import get_ocr_service
from app.ocr.service import OcrService
from app.schemas.ocr import OcrResult

app = FastAPI(title="news-ocr", lifespan=lifespan)
ObservabilityManager(get_service_name()).add_middleware(app)

router = APIRouter(dependencies=[Depends(require_api_key)])


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.post("/ocr", response_model=OcrResult)
async def run_ocr(
    file: UploadFile = File(...),
    lang: str | None = Form(None),
    svc: OcrService = Depends(get_ocr_service),
):
    return svc.extract(await file.read(), file.filename, lang)


app.include_router(router)
