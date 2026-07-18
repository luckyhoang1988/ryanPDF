"""Test luồng xác thực end-to-end (register/login/refresh/me) + các nhánh lỗi.

Dùng DB SQLite in-memory (xem conftest). Kiểm tra cả error contract
`{code, message, detail}`.
"""

from httpx import AsyncClient

AUTH = "/api/v1/auth"
EMAIL = "user@example.com"
PASSWORD = "s3cret-password"


async def _register(client: AsyncClient, email: str = EMAIL, password: str = PASSWORD):
    return await client.post(
        f"{AUTH}/register",
        json={"email": email, "password": password, "full_name": "Nguyễn Văn A"},
    )


async def _login(client: AsyncClient, email: str = EMAIL, password: str = PASSWORD):
    return await client.post(
        f"{AUTH}/login", data={"username": email, "password": password}
    )


async def test_register_returns_profile_without_internal_id(client: AsyncClient) -> None:
    resp = await _register(client)
    assert resp.status_code == 201

    data = resp.json()
    assert data["email"] == EMAIL
    assert data["full_name"] == "Nguyễn Văn A"
    assert data["is_active"] is True
    assert data["storage_quota_bytes"] == 1_073_741_824
    # id nội bộ KHÔNG được lộ ra API.
    assert "id" not in data
    assert "hashed_password" not in data


async def test_register_duplicate_email_conflict(client: AsyncClient) -> None:
    assert (await _register(client)).status_code == 201

    resp = await _register(client)
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == "EMAIL_EXISTS"
    assert body["detail"]["field"] == "email"


async def test_register_email_case_insensitive_duplicate(client: AsyncClient) -> None:
    assert (await _register(client, email="Foo@Example.com")).status_code == 201
    dup = await _register(client, email="foo@example.com")
    assert dup.status_code == 409


async def test_register_invalid_input(client: AsyncClient) -> None:
    # Mật khẩu quá ngắn → 422 INVALID_INPUT.
    resp = await client.post(
        f"{AUTH}/register", json={"email": EMAIL, "password": "short"}
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "INVALID_INPUT"


async def test_login_and_access_me(client: AsyncClient) -> None:
    await _register(client)

    login = await _login(client)
    assert login.status_code == 200
    tokens = login.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]

    me = await client.get(
        f"{AUTH}/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL


async def test_login_wrong_password(client: AsyncClient) -> None:
    await _register(client)
    resp = await _login(client, password="wrong-password")
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_login_unknown_email(client: AsyncClient) -> None:
    resp = await _login(client, email="ghost@example.com")
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_me_requires_token(client: AsyncClient) -> None:
    resp = await client.get(f"{AUTH}/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_refresh_rotates_tokens(client: AsyncClient) -> None:
    await _register(client)
    tokens = (await _login(client)).json()

    resp = await client.post(
        f"{AUTH}/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert resp.status_code == 200
    new_tokens = resp.json()
    assert new_tokens["access_token"] and new_tokens["refresh_token"]

    # Access token mới dùng được.
    me = await client.get(
        f"{AUTH}/me", headers={"Authorization": f"Bearer {new_tokens['access_token']}"}
    )
    assert me.status_code == 200


async def test_refresh_rejects_access_token(client: AsyncClient) -> None:
    await _register(client)
    tokens = (await _login(client)).json()

    # Dùng access token ở chỗ cần refresh token → phải bị từ chối.
    resp = await client.post(
        f"{AUTH}/refresh", json={"refresh_token": tokens["access_token"]}
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_me_rejects_refresh_token(client: AsyncClient) -> None:
    await _register(client)
    tokens = (await _login(client)).json()

    # Dùng refresh token như access token → get_current_user từ chối (type != access).
    resp = await client.get(
        f"{AUTH}/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"}
    )
    assert resp.status_code == 401
