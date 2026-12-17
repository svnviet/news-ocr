import re


class VietnameseTextCleaner:
    # Tesseract drops the bar of đ on scans; these stems are not words without it.
    _WORD_FIXES = (
        (re.compile(r"\bdến\b"), "đến"),
        (re.compile(r"\bdồng\b"), "đồng"),
        (re.compile(r"\bDến\b"), "Đến"),
    )
    # Cubic-metre sign read as °, `, Š, Ê, Ỳ ... before "/ngày" or "/giờ".
    _CUBIC = re.compile(r"\bm\s?[°`´ŠÊỲÈÉ²³'ºo”“ˆ®^*]{0,3}(?=\s?/(?:ngày|giờ|h|s)\b)")

    def clean(self, text: str) -> str:
        for pattern, repl in self._WORD_FIXES:
            text = pattern.sub(repl, text)
        return self._CUBIC.sub("m³", text)
