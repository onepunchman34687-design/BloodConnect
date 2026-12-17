"""Private file storage for hospital documents.

Rules:
* The original file name is never used on disk.
* The extension, declared MIME type and file bytes must agree.
* Supported formats get a small structural integrity check.
* Files live outside any static or public folder.
* Every download is authorised by the route that serves it.
"""

import os
import re
import secrets

from flask import current_app

from .errors import ApiError

# First bytes of the allowed formats.
_MAGIC = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
}

_MIME_BY_EXT = {
    "pdf": {"application/pdf"},
    "png": {"image/png"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
}

_KIND_RE = re.compile(r"^[a-z][a-z0-9_-]{0,30}$")


def _extension(filename: str) -> str:
    return os.path.splitext(filename or "")[1].lstrip(".").lower()


def _checked_kind(kind: str) -> str:
    if not isinstance(kind, str) or not _KIND_RE.fullmatch(kind):
        raise ApiError("Invalid storage area.", 400, "invalid_input")
    return kind


def sanitize_original_name(filename: str | None) -> str:
    """Keep a display name only: no path, control characters or extra length."""
    name = os.path.basename((filename or "").replace("\\", "/"))
    name = "".join(
        ch for ch in name if ch.isprintable() and ch not in "\r\n\t"
    ).strip()
    if not name or name in {".", ".."}:
        return "document"
    return name[:200]


def _storage_dir(kind: str) -> str:
    kind = _checked_kind(kind)
    directory = os.path.join(current_app.config["UPLOAD_DIR"], kind)
    os.makedirs(directory, exist_ok=True)
    return directory


def _has_valid_format(extension: str, data: bytes) -> bool:
    """Small structural checks, without adding a heavyweight parser."""
    if extension == "pdf":
        return (
            len(data) >= 16
            and data.startswith(b"%PDF-")
            and b"startxref" in data
            and b"%%EOF" in data[-1024:]
        )
    if extension == "png":
        return (
            len(data) >= 33
            and data.startswith(_MAGIC["png"][0])
            and data[12:16] == b"IHDR"
            and b"IEND" in data[-16:]
        )
    if extension in {"jpg", "jpeg"}:
        return len(data) >= 4 and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    return False


def _check_declared_mime(file_storage, extension: str) -> None:
    client_mime = (getattr(file_storage, "mimetype", "") or "").split(";")[0].strip().lower()
    if not client_mime or client_mime == "application/octet-stream":
        return
    if client_mime not in _MIME_BY_EXT[extension]:
        raise ApiError(
            "The file content type does not match its extension.",
            400,
            "file_content_mismatch",
        )


def save_document(file_storage, kind: str) -> tuple[str, int, str]:
    """Validate and store an uploaded file. Returns (stored name, size, type)."""
    _checked_kind(kind)
    if file_storage is None or not file_storage.filename:
        raise ApiError("Choose a file to upload.", 400, "file_required")

    original = sanitize_original_name(file_storage.filename)
    extension = _extension(original)
    allowed = current_app.config["ALLOWED_DOCUMENT_TYPES"]
    if extension not in allowed or extension not in _MAGIC:
        raise ApiError(
            "Upload a PDF, PNG or JPG file.", 400, "invalid_file_type"
        )

    _check_declared_mime(file_storage, extension)

    limit = int(current_app.config["MAX_CONTENT_LENGTH"])
    # Read one byte past the limit so a large upload is never fully buffered.
    data = file_storage.read(limit + 1)
    size = len(data)
    if size == 0:
        raise ApiError("The file is empty.", 400, "empty_file")
    if size > limit:
        raise ApiError(
            f"The file is larger than {limit // (1024 * 1024)} MB.",
            400,
            "file_too_large",
        )

    # The content must look like the extension claims.
    signatures = _MAGIC.get(extension, ())
    if not any(data.startswith(sig) for sig in signatures):
        raise ApiError(
            "The file content does not match its type.", 400, "file_content_mismatch"
        )
    if not _has_valid_format(extension, data):
        raise ApiError(
            "The file is damaged or not a valid file for its type.",
            400,
            "file_corrupt",
        )

    stored_name = f"{kind}-{secrets.token_hex(16)}.{extension}"
    path = os.path.join(_storage_dir(kind), stored_name)
    try:
        with open(path, "wb") as handle:
            handle.write(data)
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass
        raise ApiError(
            "The file could not be stored. Please try again.",
            500,
            "file_store_failed",
        ) from None

    return stored_name, size, extension


def document_path(kind: str, stored_name: str) -> str:
    """Resolve a stored name to a path, refusing anything outside the folder."""
    directory = os.path.realpath(_storage_dir(kind))
    candidate = os.path.realpath(os.path.join(directory, stored_name or ""))
    if os.path.dirname(candidate) != directory:
        raise ApiError("File not found.", 404, "not_found")
    if not os.path.isfile(candidate):
        raise ApiError("File not found.", 404, "not_found")
    return candidate


def delete_document(kind: str, stored_name: str) -> None:
    try:
        os.remove(document_path(kind, stored_name))
    except (OSError, ApiError):
        # A missing file is not an error for the caller.
        pass
