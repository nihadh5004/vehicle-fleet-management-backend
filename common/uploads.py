from pathlib import Path
from uuid import uuid4
from django.core.exceptions import ValidationError

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_BYTES = 10 * 1024 * 1024

def document_path(instance, filename):
    return f"documents/{instance.__class__.__name__.lower()}/{uuid4().hex}{Path(filename).suffix.lower()}"

def validate_document(file):
    if file.size > MAX_BYTES:
        raise ValidationError("Document must be 10 MB or smaller.")
    suffix = Path(file.name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValidationError("Allowed files: PDF, JPEG, PNG.")
    position = file.tell()
    header = file.read(8)
    file.seek(position)
    if suffix == ".pdf" and not header.startswith(b"%PDF-"):
        raise ValidationError("Invalid PDF file.")
    if suffix in {".jpg", ".jpeg"} and not header.startswith(b"\xff\xd8\xff"):
        raise ValidationError("Invalid JPEG file.")
    if suffix == ".png" and not header.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError("Invalid PNG file.")
