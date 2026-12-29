from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
from app.core.config import settings

EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".json", ".png", ".jpg", ".jpeg"}

def validate(name: str, data: bytes) -> tuple[str, str]:
    ext = Path(name).suffix.lower()
    if ext not in EXTENSIONS:
        raise ValueError("Unsupported file type: " + ext)
    if not data or len(data) > settings().max_upload_mb * 1024**2:
        raise ValueError("File is empty or exceeds upload limit")
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF signature")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG signature")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8"):
        raise ValueError("Invalid JPEG signature")
    if ext in {".docx", ".xlsx"}:
        from io import BytesIO
        with ZipFile(BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > 200 * 1024**2:
                raise ValueError("Office archive expands beyond limit")
            required = "word/document.xml" if ext == ".docx" else "xl/workbook.xml"
            if required not in z.namelist():
                raise ValueError("Invalid Office file structure")
    return ext[1:], sha256(data).hexdigest()
