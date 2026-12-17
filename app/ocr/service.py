import io

import pytesseract
from PIL import Image

from app.ocr.postprocess import VietnameseTextCleaner
from app.ocr.preprocess import ImagePreprocessor
from app.schemas.ocr import OcrResult


class OcrService:
    def __init__(
        self,
        default_lang: str,
        tesseract_cmd: str = "",
        preprocessor: ImagePreprocessor | None = None,
        cleaner: VietnameseTextCleaner | None = None,
    ) -> None:
        self._default_lang = default_lang
        self._preprocessor = preprocessor or ImagePreprocessor()
        self._cleaner = cleaner or VietnameseTextCleaner()
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    def extract(self, data: bytes, filename: str | None, lang: str | None) -> OcrResult:
        used_lang = lang or self._default_lang
        with Image.open(io.BytesIO(data)) as img:
            prepared = self._preprocessor.apply(img)
        text = pytesseract.image_to_string(prepared, lang=used_lang, config="--psm 6")
        if "vie" in used_lang:
            text = self._cleaner.clean(text)
        return OcrResult(filename=filename, lang=used_lang, text=text)
