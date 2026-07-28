"""Upload hardening: file-signature verification and archive-bomb guards.

The stored file is validated *by content*, never by filename alone:
- ``.xlsx`` must actually be an Office Open XML package (ZIP magic +
  ``[Content_Types].xml`` member). Legacy OLE2 ``.xls`` payloads renamed to
  ``.xlsx`` are rejected with conversion guidance.
- ``.csv`` must be text, not a disguised ZIP/OLE2 binary.
- ZIP archives are checked for decompression bombs before openpyxl ever
  opens them (total uncompressed size + per-entry compression ratio).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from app.core.config import settings
from app.core.exceptions import ValidationAppError

_ZIP_MAGIC = b"PK\x03\x04"
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # legacy .xls / OLE compound

_XLS_REJECT = ValidationAppError(
    "صيغة .xls القديمة غير مدعومة. يرجى فتح الملف في Excel وحفظه بصيغة .xlsx ثم إعادة الرفع.",
    "Legacy .xls format is not supported. Open the file in Excel, save it as .xlsx, and upload again.",
    code="IMPORT_LEGACY_XLS",
)


def _bomb_error() -> ValidationAppError:
    return ValidationAppError(
        "الملف مضغوط بشكل غير طبيعي ولا يمكن معالجته بأمان.",
        "The file decompresses to an unsafe size and cannot be processed.",
        code="IMPORT_ARCHIVE_BOMB",
    )


def verify_upload(path: Path, ext: str) -> None:
    """Validate the stored upload's real content for the claimed extension.

    Raises ``ValidationAppError`` (bilingual) on any mismatch; the caller is
    responsible for deleting the stored file.
    """
    with open(path, "rb") as fh:
        head = fh.read(8)

    if ext == "xlsx":
        if head.startswith(_OLE2_MAGIC):
            raise _XLS_REJECT
        if not head.startswith(_ZIP_MAGIC):
            raise ValidationAppError(
                "محتوى الملف لا يطابق صيغة xlsx. تأكد من أن الملف سليم وبالامتداد الصحيح.",
                "File content does not match the .xlsx format.",
                code="IMPORT_BAD_SIGNATURE",
            )
        _check_zip(path)
        return

    if ext == "csv":
        if head.startswith(_ZIP_MAGIC) or head.startswith(_OLE2_MAGIC):
            raise ValidationAppError(
                "الملف ليس ملف CSV نصيًا. يرجى تصدير البيانات بصيغة CSV أو xlsx.",
                "The file is not a plain-text CSV.",
                code="IMPORT_BAD_SIGNATURE",
            )
        return

    # save_upload already rejects other extensions; keep a defensive error.
    raise ValidationAppError(
        "نوع الملف غير مدعوم.", "Unsupported file type.", code="IMPORT_BAD_EXTENSION"
    )


def _check_zip(path: Path) -> None:
    """Reject ZIP archives that would decompress to an unsafe size."""
    max_total = settings.MAX_UNCOMPRESSED_SIZE_MB * 1024 * 1024
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names:
                raise ValidationAppError(
                    "محتوى الملف لا يطابق صيغة xlsx.",
                    "File content does not match the .xlsx format.",
                    code="IMPORT_BAD_SIGNATURE",
                )
            total = 0
            for info in zf.infolist():
                total += info.file_size
                if total > max_total:
                    raise _bomb_error()
                # Per-entry ratio guard: tiny compressed entries expanding
                # enormously are the classic zip-bomb shape.
                if (
                    info.compress_size > 0
                    and info.file_size > 10 * 1024 * 1024
                    and info.file_size / info.compress_size > 200
                ):
                    raise _bomb_error()
    except zipfile.BadZipFile:
        raise ValidationAppError(
            "تعذر قراءة الملف كحزمة xlsx صالحة.",
            "The file could not be read as a valid .xlsx package.",
            code="IMPORT_BAD_SIGNATURE",
        ) from None
