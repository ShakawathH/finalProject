# tests/integration/test_profile.py
"""
Integration tests for the profile and password-change routes.

Requests go through the real FastAPI app (via TestClient) and the real
PostgreSQL database, so these tests prove the routes read and write the
database correctly.
"""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.user import User

PASSWORD = "SecurePass123!"
NEW_PASSWORD = "BrandNew456@"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _new_user_payload() -> dict:
    suffix = uuid4().hex[:10]
    return {
        "first_name": "Prof",
        "last_name": "Tester",
        "email": f"prof_{suffix}@example.com",
        "username": f"prof_{suffix}",
        "password": PASSWORD,
        "confirm_password": PASSWORD,
    }


@pytest.fixture
def account(client: TestClient) -> dict:
    """Register + log in a fresh user. Returns the payload plus auth headers."""
    payload = _new_user_payload()
    assert client.post("/auth/register", json=payload).status_code == 201
    login = client.post(
        "/auth/login", json={"username": payload["username"], "password": PASSWORD}
    )
    assert login.status_code == 200
    payload["headers"] = {"Authorization": f"Bearer {login.json()['access_token']}"}
    return payload


def _login(client: TestClient, username: str, password: str):
    return client.post("/auth/login", json={"username": username, "password": password})


# ---------------------------------------------------------------------------
# GET /users/me
# ---------------------------------------------------------------------------
def test_get_profile_returns_current_user(client, account):
    r = client.get("/users/me", headers=account["headers"])
    assert r.status_code == 200
    data = r.json()
    assert data["username"] == account["username"]
    assert data["email"] == account["email"]
    assert "password" not in data


def test_profile_endpoints_require_authentication(client):
    assert client.get("/users/me").status_code == 401
    assert client.put("/users/me", json={"first_name": "X"}).status_code == 401
    assert client.put("/users/me/password", json={}).status_code == 401


def test_profile_rejects_invalid_token(client):
    r = client.get("/users/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# PUT /users/me  (profile update)
# ---------------------------------------------------------------------------
def test_update_profile_persists_to_database(client, account, db_session):
    new_username = f"renamed_{uuid4().hex[:8]}"
    new_email = f"{new_username}@example.com"

    r = client.put(
        "/users/me",
        json={"username": new_username, "email": new_email},
        headers=account["headers"],
    )
    assert r.status_code == 200
    assert r.json()["username"] == new_username
    assert r.json()["email"] == new_email

    row = db_session.query(User).filter(User.username == new_username).first()
    assert row is not None, "change must be committed to the database"
    assert row.email == new_email
    assert row.first_name == "Prof", "fields that were not sent must not change"
    assert db_session.query(User).filter(User.username == account["username"]).first() is None


def test_update_profile_partial_update_only_changes_sent_fields(client, account):
    r = client.patch("/users/me", json={"first_name": "Changed"}, headers=account["headers"])
    assert r.status_code == 200
    assert r.json()["first_name"] == "Changed"
    assert r.json()["username"] == account["username"]
    assert r.json()["last_name"] == "Tester"


def test_update_profile_can_log_in_with_new_username(client, account):
    new_username = f"login_{uuid4().hex[:8]}"
    client.put("/users/me", json={"username": new_username}, headers=account["headers"])
    assert _login(client, new_username, PASSWORD).status_code == 200
    assert _login(client, account["username"], PASSWORD).status_code == 401


def test_update_profile_duplicate_username_rejected(client, account):
    other = _new_user_payload()
    client.post("/auth/register", json=other)
    r = client.put("/users/me", json={"username": other["username"]}, headers=account["headers"])
    assert r.status_code == 400
    assert "Username already taken" in r.json()["detail"]
    # unchanged
    assert client.get("/users/me", headers=account["headers"]).json()["username"] == account["username"]


def test_update_profile_duplicate_email_rejected(client, account):
    other = _new_user_payload()
    client.post("/auth/register", json=other)
    r = client.put("/users/me", json={"email": other["email"]}, headers=account["headers"])
    assert r.status_code == 400
    assert "Email already in use" in r.json()["detail"]


def test_update_profile_keeping_own_username_is_allowed(client, account):
    r = client.put(
        "/users/me",
        json={"username": account["username"], "first_name": "Same"},
        headers=account["headers"],
    )
    assert r.status_code == 200
    assert r.json()["first_name"] == "Same"


@pytest.mark.parametrize(
    "payload",
    [{"username": "ab"}, {"email": "not-an-email"}, {"first_name": ""}],
)
def test_update_profile_validation_errors_return_422(client, account, payload):
    r = client.put("/users/me", json=payload, headers=account["headers"])
    assert r.status_code == 422


def test_update_profile_empty_body_returns_400(client, account):
    r = client.put("/users/me", json={}, headers=account["headers"])
    assert r.status_code == 400
    assert "No profile changes" in r.json()["detail"]


# ---------------------------------------------------------------------------
# PUT /users/me/password
# ---------------------------------------------------------------------------
def _password_payload(current=PASSWORD, new=NEW_PASSWORD, confirm=None) -> dict:
    return {
        "current_password": current,
        "new_password": new,
        "confirm_new_password": confirm if confirm is not None else new,
    }


def test_change_password_updates_hash_in_database(client, account, db_session):
    before = db_session.query(User).filter(User.username == account["username"]).first().password

    r = client.put("/users/me/password", json=_password_payload(), headers=account["headers"])
    assert r.status_code == 200
    assert r.json() == {"message": "Password updated successfully"}

    db_session.expire_all()
    row = db_session.query(User).filter(User.username == account["username"]).first()
    assert row.password != before
    assert row.password != NEW_PASSWORD, "new password must be stored hashed"
    assert row.verify_password(NEW_PASSWORD) is True
    assert row.verify_password(PASSWORD) is False


def test_change_password_old_fails_and_new_works_at_login(client, account):
    client.put("/users/me/password", json=_password_payload(), headers=account["headers"])
    assert _login(client, account["username"], PASSWORD).status_code == 401
    assert _login(client, account["username"], NEW_PASSWORD).status_code == 200


def test_change_password_wrong_current_password_returns_400(client, account):
    r = client.put(
        "/users/me/password",
        json=_password_payload(current="WrongPass999!"),
        headers=account["headers"],
    )
    assert r.status_code == 400
    assert "Current password is incorrect" in r.json()["detail"]
    assert _login(client, account["username"], PASSWORD).status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        _password_payload(confirm="Mismatch789#"),            # confirmation differs
        _password_payload(new="weakpass", confirm="weakpass"),  # fails strength rules
        _password_payload(new=PASSWORD, confirm=PASSWORD),     # same as current
        _password_payload(new="Sh0rt!a", confirm="Sh0rt!a"),   # too short
    ],
    ids=["mismatch", "weak", "same_as_current", "too_short"],
)
def test_change_password_invalid_payload_returns_422(client, account, payload):
    r = client.put("/users/me/password", json=payload, headers=account["headers"])
    assert r.status_code == 422
    assert _login(client, account["username"], PASSWORD).status_code == 200


def test_change_password_only_affects_own_account(client, account):
    other = _new_user_payload()
    client.post("/auth/register", json=other)
    client.put("/users/me/password", json=_password_payload(), headers=account["headers"])
    assert _login(client, other["username"], PASSWORD).status_code == 200
