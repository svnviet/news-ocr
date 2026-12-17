from PIL import Image, ImageOps


class ImagePreprocessor:
    def __init__(self, target_width: int = 2400) -> None:
        self._target_width = target_width

    def apply(self, img: Image.Image) -> Image.Image:
        gray = ImageOps.grayscale(img)
        # Low-resolution scans lose diacritics and the bar of đ; upscaling is what recovers them.
        if gray.width < self._target_width:
            factor = self._target_width / gray.width
            gray = gray.resize((self._target_width, round(gray.height * factor)), Image.LANCZOS)
        return ImageOps.autocontrast(gray, cutoff=1)
