from pydantic import BaseModel


class OcrResult(BaseModel):
    filename: str | None
    lang: str
    text: str
