import subprocess
from io import BytesIO
from PIL import Image
from app.schemas.chunk import Block
from app.core.config import settings
from app.observability.tracing import span

def ocr(image: Image.Image) -> str:
    with span("ocr",metadata={"width":image.width,"height":image.height}):
        return _ocr(image)

def _ocr(image: Image.Image) -> str:
    if image.width * image.height > 40_000_000:
        raise ValueError("Image exceeds OCR pixel limit")
    buf = BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", settings().ocr_language],
                          input=buf.getvalue(), capture_output=True, timeout=90, check=True)
    return proc.stdout.decode("utf-8").strip()

def parse(path):
    with Image.open(path) as image:
        return [Block(content=ocr(image), extraction_method="ocr")]
