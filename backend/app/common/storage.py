"""Private file storage for hospital documents.

Rules:
* The original file name is never used on disk.
* The extension and the first bytes of the file must agree.
* Files live outside any static or public folder.
* Every download is authorised by the route that serves it.
"""

import os
import secrets

from flask import current_app

from .errors import ApiError

# First bytes of the allowed formats.
_MAGIC = {
    "pdf": (b"%PDF",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
}


def _extension(filename: str) -> str:
    return os.path.splitext(filename or "")[1].lstrip(".").lower()


def _storage_dir(kind: str) -> str:
    directory = os.path.join(current_app.config["UPLOAD_DIR"], kind)
    os.makedirs(directory, exist_ok=True)
    return directory


def save_document(file_storage, kind: str) -> tuple[str, int, str]:
    """Validate and store an uploaded file. Returns (stored name, size, type)."""
    if file_storage is None or not file_storage.filename:
        raise ApiError("Choose a file to upload.", 400, "file_required")

    extension = _extension(file_storage.filename)
    allowed = current_app.config["ALLOWED_DOCUMENT_TYPES"]
    if extension not in allowed:
        raise ApiError(
            "Upload a PDF, PNG or JPG file.", 400, "invalid_file_type"
        )

    data = file_storage.read()
    size = len(data)
    limit = current_app.config["MAX_CONTENT_LENGTH"]
    if size == 0:
        raise ApiError("The file is empty.", 400, "empty_file")
    if size > limit:
        raise ApiError(
            f"The file is larger than {limit // (1024 * 1024)} MB.", 400, "file_too_large"
        )

    # The content must look like the extension claims.
    signatures = _MAGIC.get(extension, ())
    if not any(data.startswith(sig) for sig in signatures):
        raise ApiError(
            "The file content does not match its type.", 400, "file_content_mismatch"
        )

    stored_name = f"{kind}-{secrets.token_hex(16)}.{extension}"
    path = os.path.join(_storage_dir(kind), stored_name)
    with open(path, "wb") as handle:
        handle.write(data)

    return stored_name, size, extension


def document_path(kind: str, stored_name: str) -> str:
    """Resolve a stored name to a path, refusing anything outside the folder."""
    directory = os.path.realpath(_storage_dir(kind))
    candidate = os.path.realpath(os.path.join(directory, stored_name))
    if os.path.dirname(candidate) != directory:
        raise ApiError("File not found.", 404, "not_found")
    return candidate


def delete_document(kind: str, stored_name: str) -> None:
    try:
        os.remove(document_path(kind, stored_name))
    except (OSError, ApiError):
        # A missing file is not an error for the caller.
        pass
