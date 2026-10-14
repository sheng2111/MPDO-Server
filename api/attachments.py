"""Attachment upload rules: allowed types, content validation, Office→PDF preview.

ATTACHMENT_CONFIG is the single source of truth for what may be uploaded. Its
frontend mirror lives in MPDC/src/lib/attachments.ts — keep both in sync.
"""

from __future__ import annotations

import mimetypes
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

# ── The one config for attachments (mirrored in src/lib/attachments.ts) ──────
ATTACHMENT_CONFIG = {
    "max_bytes": 10 * 1024 * 1024,  # 10 MB per file
    "types": {
        "pdf": {
            "label": "PDF",
            "extensions": [".pdf"],
            "content_types": [
                "application/pdf",
                "application/x-pdf",
            ],
        },
        "image": {
            "label": "Image",
            "extensions": [".jpg", ".jpeg", ".png", ".webp"],
            "content_types": [
                "image/jpeg",
                "image/png",
                "image/webp",
            ],
        },
        "office": {
            "label": "Office",
            "extensions": [".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"],
            "content_types": [
                "application/msword",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "application/vnd.ms-excel",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "application/vnd.ms-powerpoint",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ],
        },
    },
}

MAX_ATTACHMENT_BYTES: int = ATTACHMENT_CONFIG["max_bytes"]

EXTENSION_KIND: dict[str, str] = {
    ext: kind
    for kind, cfg in ATTACHMENT_CONFIG["types"].items()
    for ext in cfg["extensions"]
}
ALLOWED_EXTENSIONS: set[str] = set(EXTENSION_KIND)
ALLOWED_CONTENT_TYPES: set[str] = {
    ct for cfg in ATTACHMENT_CONFIG["types"].values() for ct in cfg["content_types"]
}

# OOXML packages must contain one of these folders to be considered valid
OOXML_MARKERS = {
    ".docx": "word/",
    ".xlsx": "xl/",
    ".pptx": "ppt/",
}

# Legacy OLE2 compound file header used by .doc / .xls / .ppt
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

KIND_CHOICES = [("pdf", "PDF"), ("image", "Image"), ("office", "Office")]

OFFICE_CONVERSION_TIMEOUT = 60  # seconds


def extension_of(name: str) -> str:
    return os.path.splitext(name or "")[1].lower()


def kind_for_name(name: str) -> str | None:
    return EXTENSION_KIND.get(extension_of(name))


def allowed_extensions_label() -> str:
    return ", ".join(sorted(ALLOWED_EXTENSIONS))


def guess_content_type(name: str, fallback: str = "") -> str:
    guessed, _ = mimetypes.guess_type(name or "")
    return guessed or fallback or "application/octet-stream"


def _rewind(uploaded) -> None:
    try:
        uploaded.seek(0)
    except Exception:
        pass


def _head(uploaded, length: int = 32) -> bytes:
    _rewind(uploaded)
    try:
        chunk = uploaded.read(length) or b""
    except Exception:
        chunk = b""
    _rewind(uploaded)
    return chunk


def _validate_pdf(uploaded, name: str) -> str | None:
    if not _head(uploaded, 5).startswith(b"%PDF"):
        return f"'{name}': not a valid PDF file (missing %PDF header)."
    return None


def _validate_image(uploaded, name: str) -> str | None:
    try:
        from PIL import Image
    except ImportError:
        return f"'{name}': image validation is unavailable (Pillow is not installed)."

    _rewind(uploaded)
    try:
        with Image.open(uploaded) as img:
            detected = (img.format or "").upper()
            img.verify()
    except Exception:
        return f"'{name}': not a valid image file (could not be decoded as JPEG, PNG or WEBP)."
    finally:
        _rewind(uploaded)

    if detected not in {"JPEG", "PNG", "WEBP"}:
        return f"'{name}': unsupported image format '{detected or 'unknown'}'. Use .jpg, .png or .webp."
    return None


def _validate_ooxml(uploaded, name: str, ext: str) -> str | None:
    _rewind(uploaded)
    try:
        with zipfile.ZipFile(uploaded) as zf:
            names = zf.namelist()
            bad = zf.testzip()
    except Exception:
        return f"'{name}': not a valid Office document (the file is not a readable .zip package)."
    finally:
        _rewind(uploaded)

    if bad is not None:
        return f"'{name}': the Office document is corrupt (entry '{bad}' failed its checksum)."

    marker = OOXML_MARKERS[ext]
    if not any(n.startswith(marker) for n in names):
        return f"'{name}': not a valid {ext[1:].upper()} file (missing '{marker}' folder inside the package)."
    return None


def _validate_ole(uploaded, name: str) -> str | None:
    if not _head(uploaded, 8).startswith(OLE_MAGIC):
        return f"'{name}': not a valid legacy Office file (missing OLE compound-file header)."
    return None


def validate_attachment(uploaded) -> tuple[str | None, str | None]:
    """Return ``(kind, error)``. Exactly one of the two is ``None``.

    The extension and the real file bytes are both checked — renaming a .txt
    to .pdf (or vice versa) is rejected.
    """
    name = getattr(uploaded, "name", "") or "file"
    ext = extension_of(name)
    kind = EXTENSION_KIND.get(ext)

    if kind is None:
        return None, (
            f"'{name}': invalid file type. Allowed types are: {allowed_extensions_label()}."
        )

    size = getattr(uploaded, "size", 0) or 0
    if size > MAX_ATTACHMENT_BYTES:
        limit_mb = MAX_ATTACHMENT_BYTES / (1024 * 1024)
        return None, (
            f"'{name}': file is too large ({size / (1024 * 1024):.1f} MB). "
            f"Maximum allowed size is {limit_mb:g} MB."
        )

    if size == 0:
        return None, f"'{name}': the file is empty."

    if kind == "pdf":
        error = _validate_pdf(uploaded, name)
    elif kind == "image":
        error = _validate_image(uploaded, name)
    elif ext in OOXML_MARKERS:
        error = _validate_ooxml(uploaded, name, ext)
    else:  # .doc / .xls / .ppt
        error = _validate_ole(uploaded, name)

    _rewind(uploaded)
    if error:
        return None, error
    return kind, None


# ── Office → PDF preview (LibreOffice headless) ─────────────────────────────
SOFFICE_ENV_VAR = "LIBREOFFICE_PATH"
SOFFICE_CANDIDATES = (
    "soffice",
    "libreoffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    r"C:\Program Files\LibreOffice 25\program\soffice.exe",
    "/usr/bin/soffice",
    "/usr/bin/libreoffice",
    "/snap/bin/libreoffice",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
)


def find_soffice() -> str | None:
    """Locate the LibreOffice binary. Honours $LIBREOFFICE_PATH first."""
    override = os.environ.get(SOFFICE_ENV_VAR, "").strip()
    if override:
        if Path(override).exists():
            return override
        found = shutil.which(override)
        if found:
            return found

    for candidate in SOFFICE_CANDIDATES:
        if os.path.sep in candidate or (os.path.altsep and os.path.altsep in candidate):
            if Path(candidate).exists():
                return candidate
            continue
        found = shutil.which(candidate)
        if found:
            return found
    return None


def convert_office_to_pdf(attachment) -> str | None:
    """Convert an uploaded Office file to PDF via LibreOffice (headless).

    On success the generated PDF is stored on ``attachment.preview_pdf`` and
    ``None`` is returned. On any failure the original upload is kept,
    ``preview_pdf`` stays empty and a human-readable warning is returned so the
    upload itself never fails.

    This is a standalone function on purpose: move it to a Celery/RQ task later
    without touching the view.
    """
    from django.core.files import File

    if getattr(attachment, "kind", "") != "office":
        return None
    if attachment.preview_pdf:
        return None

    label = attachment.original_name or "file"

    soffice = find_soffice()
    if not soffice:
        return (
            f"'{label}': a PDF preview could not be generated because LibreOffice "
            f"(soffice) is not installed on the server. The original file was kept."
        )

    try:
        source = Path(attachment.file.path)
    except Exception:
        return (
            f"'{label}': a PDF preview could not be generated because the storage "
            f"backend does not expose a local file path. The original file was kept."
        )
    if not source.exists():
        return f"'{label}': a PDF preview could not be generated because the uploaded file is missing."

    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        creationflags = 0

    try:
        with tempfile.TemporaryDirectory(prefix="mpdc-office-") as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            profile_dir = tmp_path / "lo-profile"

            command = [
                soffice,
                f"-env:UserInstallation={profile_dir.as_uri()}",
                "--headless",
                "--norestore",
                "--nologo",
                "--convert-to",
                "pdf",
                "--outdir",
                str(out_dir),
                str(source),
            ]
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=OFFICE_CONVERSION_TIMEOUT,
                cwd=tmp,
                creationflags=creationflags,
            )

            produced = out_dir / f"{source.stem}.pdf"
            if not produced.exists():
                alternatives = sorted(out_dir.glob("*.pdf"))
                if len(alternatives) == 1:
                    produced = alternatives[0]

            if not produced.exists() or not produced.is_file():
                detail = ""
                for stream in (result.stderr, result.stdout):
                    if stream:
                        text = stream.decode("utf-8", errors="replace").strip()
                        if text:
                            detail = text.splitlines()[-1][:300]
                            break
                reason = detail or f"LibreOffice exited with code {result.returncode}"
                return (
                    f"'{label}': PDF preview conversion failed ({reason}). "
                    f"The original file was kept."
                )

            with produced.open("rb") as handle:
                attachment.preview_pdf.save(f"{source.stem}.pdf", File(handle), save=True)
    except subprocess.TimeoutExpired:
        return (
            f"'{label}': PDF preview conversion timed out after "
            f"{OFFICE_CONVERSION_TIMEOUT} seconds. The original file was kept."
        )
    except Exception as exc:  # never break the upload because of a preview
        return f"'{label}': PDF preview conversion failed ({exc}). The original file was kept."

    return None
