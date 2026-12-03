# --- HTTP: Sign-in, permissions, and account and session management ---------

from typing import Any

import httpx
import pytest
from tests.backend import ORIGIN, PASSWORD, body, create_channel, create_post, login, seed_account

from kop.domain.enums.user_role import UserRole
from kop.main.config import Config
from kop.presentation.api.security.csrf import CSRF_HEADER_NAME
from kop.presentation.api.security.session_cookie import SESSION_COOKIE_NAME


# HTTP-01
async def test_login_cookie_profile_and_logout(api: httpx.AsyncClient, database: Config) -> None:
    name: str = await seed_account(database)

    wrong: httpx.Response = await api.post(
        "/auth/login", json={"username": name, "password": "Wrong password"}
    )
    unknown: httpx.Response = await api.post(
        "/auth/login", json={"username": "unknown", "password": PASSWORD}
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()

    auth: httpx.Response = await login(api, name)
    assert auth.json()["user"]["role"] == "admin"
    assert SESSION_COOKIE_NAME in api.cookies
    assert "HttpOnly" in auth.headers["set-cookie"]
    assert (await api.get("/auth/me")).raise_for_status().json()["user"]["username"] == name

    assert (await api.post("/auth/logout")).status_code == 204
    assert SESSION_COOKIE_NAME not in api.cookies
    assert (await api.get("/auth/me")).status_code == 401


# HTTP-12
async def test_username_change_normalizes_name_and_keeps_current_session(
    api: httpx.AsyncClient, database: Config
) -> None:
    name: str = await seed_account(database)
    other_user: str = await seed_account(database)
    auth: httpx.Response = await login(api, name)

    rename: dict[str, str] = {"username": "  Updated_Account-2026  "}
    collision: httpx.Response = await api.patch("/auth/me", json={"username": other_user})
    assert collision.status_code == 409
    assert (
        await api.patch("/auth/me", json=rename, headers={CSRF_HEADER_NAME: "wrong"})
    ).status_code == 403
    assert (await api.get("/auth/me")).raise_for_status().json()["user"] == auth.json()["user"]

    renamed: dict[str, Any] = (
        (await api.patch("/auth/me", json=rename)).raise_for_status().json()["user"]
    )
    assert renamed["username"] == "updated_account-2026"
    assert renamed["id"] == auth.json()["user"]["id"]
    assert (await api.get("/auth/me")).raise_for_status().json()["user"] == renamed
    unchanged: httpx.Response = await api.patch("/auth/me", json=rename)
    assert unchanged.raise_for_status().json()["user"] == renamed

    async with httpx.AsyncClient(base_url=api.base_url) as second_browser:
        old_login: httpx.Response = await second_browser.post(
            "/auth/login", json={"username": name, "password": PASSWORD}
        )
        assert old_login.status_code == 401
        assert (await login(second_browser, renamed["username"])).json()["user"] == renamed


# HTTP-02
async def test_writes_require_session_csrf_trusted_origin_and_permission(
    api: httpx.AsyncClient, database: Config, telegram: list[str]
) -> None:
    rejected_write: httpx.Response = await api.post(
        "/admin/posts", json={"title": "Anonymous", "content": body("Denied")}
    )
    assert rejected_write.status_code == 401

    anonymous: httpx.Response = await api.get("/admin/events")
    assert anonymous.status_code == 401
    assert anonymous.headers["www-authenticate"] == (
        f'Cookie realm="kop", cookie-name="{SESSION_COOKIE_NAME}"'
    )

    moderator: str = await seed_account(database, UserRole.MODERATOR.value)
    credentials: dict[str, str] = {"username": moderator, "password": PASSWORD}
    foreign: dict[str, str] = {"Origin": "https://foreign.example"}

    assert (await api.post("/auth/login", json=credentials, headers=foreign)).status_code == 403
    auth: httpx.Response = await api.post(
        "/auth/login", json=credentials, headers={"Origin": ORIGIN}
    )
    assert auth.raise_for_status().json()["user"]["role"] == "moderator"

    assert (await api.post("/auth/logout")).status_code == 403
    assert (await api.post("/auth/logout", headers={CSRF_HEADER_NAME: "wrong"})).status_code == 403

    api.headers[CSRF_HEADER_NAME] = auth.json()["csrf_token"]
    assert (await api.post("/auth/logout", headers=foreign)).status_code == 403

    post_id: str = (await create_post(api))["post_id"]
    assert (await api.post(f"/admin/posts/{post_id}/publish")).status_code == 200

    user: dict[str, str] = {"username": "new-editor", "password": PASSWORD}
    channel: dict[str, str | dict[str, str]] = {
        "type": "telegram",
        "destination": "@test-blog",
        "credentials": {"bot_token": "fixture"},
    }
    assert (await api.post("/admin/users", json=user)).status_code == 403
    assert (await api.post("/admin/channels", json=channel)).status_code == 403
    assert (await api.delete(f"/admin/posts/{post_id}")).status_code == 403

    await login(api, await seed_account(database))
    assert (await api.post("/admin/users", json=user)).status_code == 201
    channel_id: str = await create_channel(api)
    assert (await api.delete(f"/admin/posts/{post_id}")).status_code == 200

    await login(api, moderator)
    assert (await api.delete(f"/admin/channels/{channel_id}")).status_code == 403


# HTTP-03
async def test_admin_finds_edits_blocks_recovers_and_deletes_staff(
    admin: httpx.AsyncClient,
) -> None:
    username: str = "editor"
    account: dict[str, Any] = (
        (await admin.post("/admin/users", json={"username": username, "password": PASSWORD}))
        .raise_for_status()
        .json()["user"]
    )
    assert account["role"] == "moderator"

    path: str = f"/admin/users/{account['id']}"
    search: dict[str, dict[str, list[dict[str, str]]]] = {
        "filter": {
            "params": [
                {"field": "role", "operator": "eq", "value": "moderator"},
                {"field": "username", "operator": "eq", "value": username},
            ]
        }
    }

    page: dict[str, Any] = (
        (await admin.post("/admin/users/search", json=search)).raise_for_status().json()["page"]
    )
    assert [user["id"] for user in page["data"]] == [account["id"]]

    result: httpx.Response = await admin.patch(path, json={"role": "admin"})
    assert result.raise_for_status().json()["user"]["role"] == "admin"

    async with httpx.AsyncClient(base_url=admin.base_url) as staff:
        await login(staff, username)
        blocked: httpx.Response = await admin.patch(path, json={"status": "blocked"})
        assert blocked.raise_for_status().json()["user"]["status"] == "blocked"
        assert (await staff.get("/auth/me")).status_code == 401

        result = await staff.post("/auth/login", json={"username": username, "password": PASSWORD})
        assert result.status_code == 401
        assert result.json()["code"] == "account_disabled_error"

        (await admin.patch(path, json={"status": "active"})).raise_for_status()
        password: str = "Recovered-Test-Password-2026"
        assert (
            await admin.put(f"{path}/password", json={"new_password": password})
        ).status_code == 204

        result = await login(staff, username, password)
        assert result.json()["user"]["role"] == "admin"

        assert (await admin.delete(path)).status_code == 204
        assert (await staff.get("/auth/me")).status_code == 401

    assert (await admin.get(path)).status_code == 404


# HTTP-04
async def test_session_revocation_password_change_and_logout_everywhere(
    api: httpx.AsyncClient,
    database: Config,
) -> None:
    username: str = await seed_account(database)
    async with httpx.AsyncClient(base_url=api.base_url) as other:
        await login(api, username)
        await login(other, username)

        sessions: list[dict[str, Any]] = (
            (await api.get("/auth/sessions")).raise_for_status().json()["sessions"]
        )
        assert len(sessions) == 2
        current: dict[str, Any] = next(session for session in sessions if session["is_current"])
        different: dict[str, Any] = next(
            session for session in sessions if not session["is_current"]
        )

        assert (await api.delete(f"/auth/sessions/{different['id']}")).status_code == 204
        assert (await other.get("/auth/me")).status_code == 401

        await login(other, username)

        password: str = "Changed-Test-Password-2026"
        assert (
            await api.put(
                "/auth/password", json={"current_password": PASSWORD, "new_password": password}
            )
        ).status_code == 204

        sessions = (await api.get("/auth/sessions")).raise_for_status().json()["sessions"]
        assert [(session["id"], session["is_current"]) for session in sessions] == [
            (current["id"], True)
        ]
        assert (await other.get("/auth/me")).status_code == 401

        await login(other, username, password)
        assert (await api.post("/auth/logout-everywhere")).status_code == 204
        assert (await api.get("/auth/me")).status_code == 401
        assert (await other.get("/auth/me")).status_code == 401


# HTTP-04
@pytest.mark.parametrize(
    "linked_post",
    [pytest.param(False, id="unreferenced-account"), pytest.param(True, id="referenced-account")],
)
async def test_self_deletion_keeps_session_only_when_referenced(
    api: httpx.AsyncClient,
    database: Config,
    linked_post: bool,
) -> None:
    username: str = await seed_account(database)
    await login(api, username)
    if linked_post:
        await create_post(api, content=body("References its author"))

    response: httpx.Response = await api.delete("/auth/me")
    current: httpx.Response = await api.get("/auth/me")
    if linked_post:
        assert response.status_code == 409
        payload: dict[str, Any] = response.json()
        assert payload["code"] == "conflict_error"
        assert payload["detail"] == {
            "entity": "User",
            "reason": "is still referenced by other records",
        }
        assert current.raise_for_status().json()["user"]["username"] == username
    else:
        assert response.status_code == 204
        assert current.status_code == 401

        denied: httpx.Response = await api.post(
            "/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert denied.status_code == 401
