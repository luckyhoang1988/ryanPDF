"""Test files router end-to-end: upload / list / get / download / save-permanent / delete.

Trọng tâm nghiệm thu (plan mục 13):
- **IDOR**: user A không thể truy cập / tải / lưu / xóa file của user B.
- **Quota**: save-permanent bị từ chối khi vượt `storage_quota_bytes`.
- **Validation**: chặn file quá lớn, magic bytes không phải PDF.
- **Error contract**: mọi lỗi trả đúng `{code, message, detail}` + HTTP status.
"""

import io
import uuid

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.user import User

AUTH = "/api/v1/auth"
FILES = "/api/v1/files"

# PDF nhỏ hợp lệ (header + bộ xương tối thiểu) — dùng cho mọi test upload.
MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
    b"xref\n0 4\n"
    b"0000000000 65535 f \n"
    b"0000000009 00000 n \n"
    b"0000000058 00000 n \n"
    b"0000000115 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
)


# ---------------------------------------------------------------------------
# Helpers — đăng ký + đăng nhập, trả về header Authorization.
# ---------------------------------------------------------------------------
async def _register_and_login(
    client: AsyncClient, email: str, password: str = "s3cret-password"
) -> dict[str, str]:
    """Đăng ký, đăng nhập, trả về headers `{"Authorization": "Bearer <token>"}`."""
    await client.post(
        f"{AUTH}/register",
        json={"email": email, "password": password, "full_name": "Test User"},
    )
    login = await client.post(
        f"{AUTH}/login", data={"username": email, "password": password}
    )
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _upload_pdf(
    client: AsyncClient, headers: dict[str, str], content: bytes = MINIMAL_PDF,
    filename: str = "test.pdf",
) -> dict:
    """Upload một file PDF, trả về response JSON."""
    resp = await client.post(
        FILES,
        headers=headers,
        files={"upload_file": (filename, io.BytesIO(content), "application/pdf")},
    )
    return resp.json() if resp.status_code == 201 else resp.json()


async def _set_quota(
    db_sessionmaker: async_sessionmaker[AsyncSession],
    email: str,
    quota_bytes: int,
) -> None:
    """Cập nhật `storage_quota_bytes` trực tiếp qua DB (dùng cho test quota)."""
    async with db_sessionmaker() as session:
        await session.execute(
            update(User).where(User.email == email).values(
                storage_quota_bytes=quota_bytes
            )
        )
        await session.commit()


# ============================= UPLOAD =====================================


async def test_upload_pdf_success(client: AsyncClient) -> None:
    """Upload PDF hợp lệ → 201 + response chứa UUID id, filename, metadata."""
    headers = await _register_and_login(client, "upload@example.com")
    resp = await client.post(
        FILES,
        headers=headers,
        files={"upload_file": ("report.pdf", io.BytesIO(MINIMAL_PDF), "application/pdf")},
    )
    assert resp.status_code == 201

    data = resp.json()
    # UUID hợp lệ.
    uuid.UUID(data["id"])
    assert data["original_filename"] == "report.pdf"
    assert data["mime_type"] == "application/pdf"
    assert data["size_bytes"] == len(MINIMAL_PDF)
    assert data["is_permanent"] is False
    assert data["source"] == "upload"
    # Không lộ đường dẫn đĩa.
    assert "storage_path" not in data
    assert "thumbnail_path" not in data


async def test_upload_requires_auth(client: AsyncClient) -> None:
    """Upload không kèm token → 401."""
    resp = await client.post(
        FILES,
        files={"upload_file": ("test.pdf", io.BytesIO(MINIMAL_PDF), "application/pdf")},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_upload_rejects_non_pdf(client: AsyncClient) -> None:
    """Upload file không phải PDF (magic bytes sai) → 415 UNSUPPORTED_MEDIA."""
    headers = await _register_and_login(client, "mime@example.com")
    non_pdf = b"This is a plain text file, not a PDF."
    resp = await client.post(
        FILES,
        headers=headers,
        files={"upload_file": ("fake.pdf", io.BytesIO(non_pdf), "application/pdf")},
    )
    assert resp.status_code == 415
    body = resp.json()
    assert body["code"] == "UNSUPPORTED_MEDIA"


async def test_upload_rejects_oversized_file(client: AsyncClient) -> None:
    """Upload file > 50 MB → 413 FILE_TOO_LARGE."""
    headers = await _register_and_login(client, "big@example.com")
    # Tạo nội dung bắt đầu bằng %PDF- nhưng vượt 50 MB.
    oversized = b"%PDF-" + b"\x00" * (50 * 1024 * 1024 + 1)
    resp = await client.post(
        FILES,
        headers=headers,
        files={"upload_file": ("huge.pdf", io.BytesIO(oversized), "application/pdf")},
    )
    assert resp.status_code == 413
    assert resp.json()["code"] == "FILE_TOO_LARGE"


# ============================ LIST / GET ==================================


async def test_list_files_returns_own_files_only(client: AsyncClient) -> None:
    """Mỗi user chỉ thấy file của chính mình."""
    alice = await _register_and_login(client, "alice_list@example.com")
    bob = await _register_and_login(client, "bob_list@example.com")

    # Alice upload 2 file, Bob upload 1.
    await _upload_pdf(client, alice, filename="alice1.pdf")
    await _upload_pdf(client, alice, filename="alice2.pdf")
    await _upload_pdf(client, bob, filename="bob1.pdf")

    # Alice liệt kê: chỉ thấy 2 file.
    resp = await client.get(FILES, headers=alice)
    assert resp.status_code == 200
    alice_files = resp.json()
    assert len(alice_files) == 2
    names = {f["original_filename"] for f in alice_files}
    assert names == {"alice1.pdf", "alice2.pdf"}

    # Bob liệt kê: chỉ thấy 1 file.
    resp = await client.get(FILES, headers=bob)
    bob_files = resp.json()
    assert len(bob_files) == 1
    assert bob_files[0]["original_filename"] == "bob1.pdf"


async def test_get_file_detail(client: AsyncClient) -> None:
    """GET /files/{id} trả chi tiết đầy đủ."""
    headers = await _register_and_login(client, "detail@example.com")
    uploaded = await _upload_pdf(client, headers, filename="detail.pdf")
    file_id = uploaded["id"]

    resp = await client.get(f"{FILES}/{file_id}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == file_id
    assert data["original_filename"] == "detail.pdf"


# ============================ DOWNLOAD ====================================


async def test_download_file_content(client: AsyncClient) -> None:
    """Download trả về đúng nội dung file gốc đã upload."""
    headers = await _register_and_login(client, "dl@example.com")
    uploaded = await _upload_pdf(client, headers)
    file_id = uploaded["id"]

    resp = await client.get(f"{FILES}/{file_id}/download", headers=headers)
    assert resp.status_code == 200
    assert resp.content == MINIMAL_PDF
    assert resp.headers["content-type"] == "application/pdf"
    # Content-Disposition attachment.
    assert "attachment" in resp.headers.get("content-disposition", "")


# ======================== IDOR (chống truy cập chéo) =======================


async def test_idor_get_file_returns_404(client: AsyncClient) -> None:
    """User B truy cập GET /files/{id} của user A → 404 (không phải 403).

    Trả 404 thay vì 403 để không lộ file_id có tồn tại hay không (chống
    enumeration — plan mục 7).
    """
    alice = await _register_and_login(client, "alice_idor@example.com")
    bob = await _register_and_login(client, "bob_idor@example.com")

    uploaded = await _upload_pdf(client, alice, filename="alice_secret.pdf")
    file_id = uploaded["id"]

    resp = await client.get(f"{FILES}/{file_id}", headers=bob)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


async def test_idor_download_returns_404(client: AsyncClient) -> None:
    """User B không tải được file của user A → 404."""
    alice = await _register_and_login(client, "alice_idor_dl@example.com")
    bob = await _register_and_login(client, "bob_idor_dl@example.com")

    uploaded = await _upload_pdf(client, alice)
    file_id = uploaded["id"]

    resp = await client.get(f"{FILES}/{file_id}/download", headers=bob)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


async def test_idor_save_permanent_returns_404(client: AsyncClient) -> None:
    """User B không thể save-permanent file của user A → 404."""
    alice = await _register_and_login(client, "alice_idor_perm@example.com")
    bob = await _register_and_login(client, "bob_idor_perm@example.com")

    uploaded = await _upload_pdf(client, alice)
    file_id = uploaded["id"]

    resp = await client.post(f"{FILES}/{file_id}/save-permanent", headers=bob)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


async def test_idor_delete_returns_404(client: AsyncClient) -> None:
    """User B không thể xóa file của user A → 404."""
    alice = await _register_and_login(client, "alice_idor_del@example.com")
    bob = await _register_and_login(client, "bob_idor_del@example.com")

    uploaded = await _upload_pdf(client, alice)
    file_id = uploaded["id"]

    resp = await client.delete(f"{FILES}/{file_id}", headers=bob)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"

    # File của Alice vẫn còn nguyên.
    resp = await client.get(f"{FILES}/{uploaded['id']}", headers=alice)
    assert resp.status_code == 200


async def test_nonexistent_file_returns_404(client: AsyncClient) -> None:
    """Truy cập file_id không tồn tại → 404 (giống hệt IDOR → chống enumeration)."""
    headers = await _register_and_login(client, "ghost@example.com")
    fake_id = str(uuid.uuid4())

    resp = await client.get(f"{FILES}/{fake_id}", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"


# ====================== SAVE PERMANENT + QUOTA ============================


async def test_save_permanent_success(client: AsyncClient) -> None:
    """save-permanent → is_permanent chuyển thành True."""
    headers = await _register_and_login(client, "perm@example.com")
    uploaded = await _upload_pdf(client, headers)
    file_id = uploaded["id"]
    assert uploaded["is_permanent"] is False

    resp = await client.post(f"{FILES}/{file_id}/save-permanent", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["is_permanent"] is True


async def test_save_permanent_idempotent(client: AsyncClient) -> None:
    """Gọi save-permanent lần 2 trên file đã permanent → vẫn 200, không lỗi."""
    headers = await _register_and_login(client, "idem@example.com")
    uploaded = await _upload_pdf(client, headers)
    file_id = uploaded["id"]

    await client.post(f"{FILES}/{file_id}/save-permanent", headers=headers)
    resp = await client.post(f"{FILES}/{file_id}/save-permanent", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["is_permanent"] is True


async def test_quota_exceeded_blocks_save_permanent(
    client: AsyncClient, db_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Khi dung lượng permanent vượt quota → 409 QUOTA_EXCEEDED.

    Chiến thuật: đăng ký user, hạ quota xuống rất nhỏ (nhỏ hơn kích thước file),
    rồi gọi save-permanent — phải bị từ chối.
    """
    headers = await _register_and_login(client, "quota@example.com")
    uploaded = await _upload_pdf(client, headers)
    file_id = uploaded["id"]
    file_size = uploaded["size_bytes"]

    # Hạ quota xuống nhỏ hơn kích thước file.
    await _set_quota(db_sessionmaker, "quota@example.com", file_size - 1)

    resp = await client.post(f"{FILES}/{file_id}/save-permanent", headers=headers)
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == "QUOTA_EXCEEDED"
    assert "quota_bytes" in body["detail"]
    assert "used_bytes" in body["detail"]
    assert "file_bytes" in body["detail"]


async def test_quota_allows_when_under_limit(client: AsyncClient) -> None:
    """Khi quota đủ chỗ → save-permanent thành công."""
    headers = await _register_and_login(client, "enough_quota@example.com")
    uploaded = await _upload_pdf(client, headers)
    file_id = uploaded["id"]

    # Quota mặc định 1 GiB >> file nhỏ → phải thành công.
    resp = await client.post(f"{FILES}/{file_id}/save-permanent", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["is_permanent"] is True


async def test_quota_cumulative_check(
    client: AsyncClient, db_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Quota tính tổng dung lượng permanent — upload nhiều file, save lần lượt,
    file cuối vượt quota → bị chặn."""
    headers = await _register_and_login(client, "cumul@example.com")

    # Upload 3 file.
    f1 = await _upload_pdf(client, headers, filename="a.pdf")
    f2 = await _upload_pdf(client, headers, filename="b.pdf")
    f3 = await _upload_pdf(client, headers, filename="c.pdf")

    file_size = f1["size_bytes"]

    # Hạ quota = 2 * file_size (cho phép lưu 2 file, file thứ 3 sẽ vượt).
    await _set_quota(db_sessionmaker, "cumul@example.com", file_size * 2)

    # Save file 1 → OK.
    resp = await client.post(f"{FILES}/{f1['id']}/save-permanent", headers=headers)
    assert resp.status_code == 200

    # Save file 2 → OK (tổng = 2 * file_size = quota → vừa đủ).
    resp = await client.post(f"{FILES}/{f2['id']}/save-permanent", headers=headers)
    assert resp.status_code == 200

    # Save file 3 → QUOTA_EXCEEDED (tổng sẽ = 3 * file_size > quota).
    resp = await client.post(f"{FILES}/{f3['id']}/save-permanent", headers=headers)
    assert resp.status_code == 409
    assert resp.json()["code"] == "QUOTA_EXCEEDED"


# =========================== SOFT DELETE ==================================


async def test_soft_delete_success(client: AsyncClient) -> None:
    """DELETE /files/{id} → 204, file biến mất khỏi danh sách."""
    headers = await _register_and_login(client, "del@example.com")
    uploaded = await _upload_pdf(client, headers, filename="to_delete.pdf")
    file_id = uploaded["id"]

    resp = await client.delete(f"{FILES}/{file_id}", headers=headers)
    assert resp.status_code == 204

    # File không còn trong danh sách.
    listing = await client.get(FILES, headers=headers)
    ids = [f["id"] for f in listing.json()]
    assert file_id not in ids

    # GET chi tiết cũng trả 404.
    resp = await client.get(f"{FILES}/{file_id}", headers=headers)
    assert resp.status_code == 404


async def test_deleted_file_not_downloadable(client: AsyncClient) -> None:
    """File đã xóa mềm không tải được nữa."""
    headers = await _register_and_login(client, "del_dl@example.com")
    uploaded = await _upload_pdf(client, headers)
    file_id = uploaded["id"]

    await client.delete(f"{FILES}/{file_id}", headers=headers)

    resp = await client.get(f"{FILES}/{file_id}/download", headers=headers)
    assert resp.status_code == 404


async def test_deleted_file_excluded_from_quota(
    client: AsyncClient, db_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """File đã xóa mềm không tính vào quota khi save-permanent file khác.

    Kịch bản: hạ quota → save-permanent file A → xóa A → save-permanent file B
    phải thành công vì A đã bị xóa (không tính quota)."""
    headers = await _register_and_login(client, "del_quota@example.com")
    fa = await _upload_pdf(client, headers, filename="a.pdf")
    fb = await _upload_pdf(client, headers, filename="b.pdf")
    file_size = fa["size_bytes"]

    # Hạ quota = 1 file.
    await _set_quota(db_sessionmaker, "del_quota@example.com", file_size)

    # Save file A permanent.
    resp = await client.post(f"{FILES}/{fa['id']}/save-permanent", headers=headers)
    assert resp.status_code == 200

    # Save file B → QUOTA_EXCEEDED.
    resp = await client.post(f"{FILES}/{fb['id']}/save-permanent", headers=headers)
    assert resp.status_code == 409

    # Xóa mềm file A → giải phóng quota.
    await client.delete(f"{FILES}/{fa['id']}", headers=headers)

    # Giờ save file B → OK.
    resp = await client.post(f"{FILES}/{fb['id']}/save-permanent", headers=headers)
    assert resp.status_code == 200
