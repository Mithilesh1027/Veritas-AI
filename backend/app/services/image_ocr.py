"""Optional local OCR for uploaded screenshots."""
from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}


class OcrUnavailable(Exception):
    pass


class InvalidImage(Exception):
    pass


def extract_text(payload: bytes, tesseract_cmd: str | None = None) -> str:
    try:
        with Image.open(BytesIO(payload)) as source:
            if source.format not in SUPPORTED_FORMATS:
                raise InvalidImage("Upload a PNG, JPEG, or WebP image.")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise InvalidImage("The image dimensions exceed the 25 megapixel limit.")
            source.load()
            image = ImageOps.exif_transpose(source).convert("RGB")
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidImage("The uploaded file is not a readable image.") from exc

    try:
        import pytesseract
    except ImportError as exc:
        raise OcrUnavailable(
            "Image OCR is unavailable. Install the optional OCR dependencies and the Tesseract engine on the backend host."
        ) from exc

    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    try:
        pytesseract.get_tesseract_version()
        return pytesseract.image_to_string(image, lang="eng", config="--psm 6", timeout=20).strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrUnavailable(
            "Tesseract OCR was not found. Install Tesseract on the backend host and ensure it is on PATH."
        ) from exc
    except RuntimeError as exc:
        if "timeout" in str(exc).lower():
            raise OcrUnavailable("OCR took too long. Try a smaller image.") from exc
        raise OcrUnavailable("The Tesseract OCR engine could not process this image.") from exc
