import os


def get_api_key() -> str:
    key = os.environ.get("API_KEY", "")
    if not key:
        raise RuntimeError("API_KEY is not set")
    return key


def get_service_name() -> str:
    return os.environ.get("SERVICE_NAME", "news-ocr")


def get_default_lang() -> str:
    return os.environ.get("OCR_DEFAULT_LANG", "eng")


def get_tesseract_cmd() -> str:
    return os.environ.get("TESSERACT_CMD", "")
