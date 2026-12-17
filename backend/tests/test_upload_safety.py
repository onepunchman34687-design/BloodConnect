"""Upload safety: types, signatures, integrity, filenames, privacy, cleanup."""

from io import BytesIO

import pytest
import sqlalchemy as sa
from werkzeug.datastructures import FileStorage

from app.common.errors import ApiError
from app.common.storage import save_document
from app.extensions import db
from app.hospital import service as hospital_service
from app.models import Hospital, HospitalDocument, Role, User, UserStatus
from tests.conftest import SAMPLE_PDF, STRONG_PASSWORD

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 40
MALFORMED_PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
MALFORMED_JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20


@pytest.fixture
def upload_dir(app, tmp_path, monkeypatch):
    path = tmp_path / "uploads"
    monkeypatch.setitem(app.config, "UPLOAD_DIR", str(path))
    return path


def _upload(call, content, filename="licence.pdf", content_type="application/pdf"):
    return call(
        "post",
        "/api/hospital/documents",
        data={
            "doc_type": "LICENCE",
            "file": (BytesIO(content), filename, content_type),
        },
        content_type="multipart/form-data",
    )


def _files(path):
    if not path.exists():
        return []
    return [row for row in path.rglob("*") if row.is_file()]


def test_upload_rejects_bad_extension_mime_signature_and_structure(
    login_client, upload_dir
):
    call = login_client("uploader@example.com", Role.HOSPITAL)
    cases = [
        (SAMPLE_PDF, "malware.exe", "application/pdf", "invalid_file_type"),
        (PNG_BYTES, "licence.pdf", "application/pdf", "file_content_mismatch"),
        (SAMPLE_PDF, "licence.pdf", "text/plain", "file_content_mismatch"),
        (
            b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n",
            "licence.pdf",
            "application/pdf",
            "file_corrupt",
        ),
        (MALFORMED_PNG, "licence.png", "image/png", "file_corrupt"),
        (MALFORMED_JPEG, "licence.jpg", "image/jpeg", "file_corrupt"),
        (b"", "licence.pdf", "application/pdf", "empty_file"),
    ]
    for content, filename, mime, code in cases:
        response = _upload(call, content, filename=filename, content_type=mime)
        assert response.status_code == 400, (filename, mime, response.get_data(as_text=True))
        assert response.get_json()["code"] == code
    assert _files(upload_dir) == []


def test_upload_size_limit_is_enforced(app, upload_dir, monkeypatch):
    monkeypatch.setitem(app.config, "MAX_CONTENT_LENGTH", 20)
    with app.app_context():
        file_storage = FileStorage(
            stream=BytesIO(SAMPLE_PDF),
            filename="licence.pdf",
            content_type="application/pdf",
        )
        with pytest.raises(ApiError) as error:
            save_document(file_storage, "licence")
    assert error.value.code == "file_too_large"
    assert _files(upload_dir) == []


def test_upload_sanitises_names_keeps_files_private_and_checks_owner(
    login_client, upload_dir
):
    call = login_client("safe@example.com", Role.HOSPITAL)
    response = _upload(call, SAMPLE_PDF, filename="../../outside.pdf")
    assert response.status_code == 201, response.get_data(as_text=True)
    document = response.get_json()["document"]
    assert document["original_name"] == "outside.pdf"

    files = _files(upload_dir)
    assert len(files) == 1
    assert files[0].parent.name == "licence"
    assert files[0].name.startswith("licence-")
    assert "outside" not in files[0].name
    assert not (upload_dir.parent / "outside.pdf").exists()

    allowed = call("get", f"/api/hospital/documents/{document['id']}")
    assert allowed.status_code == 200

    other = login_client("other-uploader@example.com", Role.HOSPITAL)
    denied = other("get", f"/api/hospital/documents/{document['id']}")
    assert denied.status_code == 404


def test_failed_document_insert_removes_the_orphan_file(app, upload_dir, monkeypatch):
    with app.app_context():
        user = User(email="orphan@example.com", role=Role.HOSPITAL, status=UserStatus.ACTIVE)
        user.set_password(STRONG_PASSWORD)
        db.session.add(user)
        db.session.flush()
        hospital = Hospital(user_id=user.id, contact_email="orphan@example.com")
        db.session.add(hospital)
        db.session.commit()

        file_storage = FileStorage(
            stream=BytesIO(SAMPLE_PDF),
            filename="licence.pdf",
            content_type="application/pdf",
        )
        original_commit = db.session.commit

        def fail_commit():
            raise RuntimeError("database write failed")

        monkeypatch.setattr(db.session, "commit", fail_commit)
        with pytest.raises(RuntimeError):
            hospital_service.add_document(hospital, file_storage, "LICENCE")
        monkeypatch.setattr(db.session, "commit", original_commit)

        assert _files(upload_dir) == []
        assert db.session.scalar(
            sa.select(sa.func.count()).select_from(HospitalDocument)
        ) == 0
