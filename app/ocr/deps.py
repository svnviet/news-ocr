from fastapi import Request

from app.ocr.service import OcrService


def get_ocr_service(request: Request) -> OcrService:
    return request.app.state.ocr_service
