"""
Playwright E2E tests for the User Profile & Password Change feature.

Run with:  pytest tests/e2e/test_profile_ui.py -v
"""
from uuid import uuid4

import pytest
import requests
from playwright.sync_api import Page, expect

PASSWORD = "SecurePass123!"
NEW_PASSWORD = "BrandNew456@"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@pytest.fixture
def base_url(fastapi_server: str) -> str:
    return fastapi_server.rstrip("/")


def _register(base_url: str) -> dict:
    suffix = uuid4().hex[:10]
    user = {
        "first_name": "Prof",
        "last_name": "Tester",
        "email": f"prof_{suffix}@example.com",
        "username": f"prof_{suffix}",
        "password": PASSWORD,
        "confirm_password": PASSWORD,
    }
    r = requests.post(f"{base_url}/auth/register", json=user)
    assert r.status_code == 201, r.text
    return user


def _login_via_ui(page: Page, base_url: str, username: str, password: str) -> None:
    page.goto(f"{base_url}/login")
    page.fill("#username", username)
    page.fill("#password", password)
    page.click("#loginForm button[type='submit']")


def _open_profile_from_dashboard(page: Page) -> None:
    page.click("#layoutProfileLink")
    page.wait_for_url("**/profile")
    # profile data is loaded asynchronously from the API
    expect(page.locator("#profileForm #username")).not_to_have_value("")


@pytest.fixture
def user(base_url: str) -> dict:
    return _register(base_url)


@pytest.fixture
def profile_page(page: Page, base_url: str, user: dict) -> Page:
    """Log in through the UI and navigate to the profile page via the nav link."""
    _login_via_ui(page, base_url, user["username"], user["password"])
    page.wait_for_url("**/dashboard")
    _open_profile_from_dashboard(page)
    return page


def _change_password(page: Page, current: str, new: str, confirm: str) -> None:
    page.fill("#current_password", current)
    page.fill("#new_password", new)
    page.fill("#confirm_new_password", confirm)
    page.click("#passwordForm button[type='submit']")


# ---------------------------------------------------------------------------
# Positive scenarios
# ---------------------------------------------------------------------------
@pytest.mark.e2e
def test_profile_page_shows_current_user_details(profile_page: Page, user: dict):
    expect(profile_page.locator("#profileForm #username")).to_have_value(user["username"])
    expect(profile_page.locator("#profileForm #email")).to_have_value(user["email"])
    expect(profile_page.locator("#profileForm #first_name")).to_have_value("Prof")


@pytest.mark.e2e
def test_update_username_and_email_persists_after_reload(profile_page: Page):
    page = profile_page
    new_username = f"renamed_{uuid4().hex[:8]}"
    new_email = f"{new_username}@example.com"

    page.fill("#profileForm #username", new_username)
    page.fill("#profileForm #email", new_email)
    page.click("#profileForm button[type='submit']")

    expect(page.locator("#profileSuccessMessage")).to_contain_text("Profile updated")
    expect(page.locator("#layoutUserWelcome")).to_contain_text(new_username)

    page.reload()  # proves the change is in the database, not just the DOM
    expect(page.locator("#profileForm #username")).to_have_value(new_username)
    expect(page.locator("#profileForm #email")).to_have_value(new_email)


@pytest.mark.e2e
def test_full_flow_login_profile_password_change_relogin(page: Page, base_url: str, user: dict):
    """login -> profile -> change password -> redirected to login -> re-login."""
    _login_via_ui(page, base_url, user["username"], user["password"])
    page.wait_for_url("**/dashboard")
    _open_profile_from_dashboard(page)

    _change_password(page, PASSWORD, NEW_PASSWORD, NEW_PASSWORD)
    expect(page.locator("#passwordSuccessMessage")).to_contain_text("Password changed")

    # the user is signed out and sent to the login page
    page.wait_for_url("**/login")
    assert page.evaluate("localStorage.getItem('access_token')") is None

    # the OLD password no longer works
    _login_via_ui(page, base_url, user["username"], PASSWORD)
    expect(page.locator("#errorAlert")).to_be_visible()
    assert "/login" in page.url

    # the NEW password works
    page.fill("#password", NEW_PASSWORD)
    page.click("#loginForm button[type='submit']")
    page.wait_for_url("**/dashboard")
    expect(page.locator("#layoutUserWelcome")).to_contain_text(user["username"])


@pytest.mark.e2e
def test_login_with_new_username_after_profile_change(page: Page, base_url: str, profile_page: Page, user: dict):
    new_username = f"newlogin_{uuid4().hex[:8]}"
    profile_page.fill("#profileForm #username", new_username)
    profile_page.click("#profileForm button[type='submit']")
    expect(profile_page.locator("#profileSuccessMessage")).to_be_visible()

    profile_page.evaluate("localStorage.clear()")
    _login_via_ui(profile_page, base_url, new_username, PASSWORD)
    profile_page.wait_for_url("**/dashboard")


# ---------------------------------------------------------------------------
# Negative scenarios - profile
# ---------------------------------------------------------------------------
@pytest.mark.e2e
def test_profile_without_token_redirects_to_login(page: Page, base_url: str):
    page.goto(f"{base_url}/login")
    page.evaluate("localStorage.clear()")
    page.goto(f"{base_url}/profile")
    page.wait_for_url("**/login")


@pytest.mark.e2e
@pytest.mark.parametrize(
    "field,value,message",
    [
        ("#profileForm #username", "ab", "at least 3"),
        ("#profileForm #email", "not-an-email", "valid email"),
        ("#profileForm #first_name", "", "required"),
    ],
)
def test_profile_invalid_input_blocked_client_side(profile_page: Page, field, value, message):
    page = profile_page
    api_calls = []
    page.on("request", lambda r: api_calls.append(r) if r.method == "PUT" and r.url.endswith("/users/me") else None)

    page.fill(field, value)
    page.click("#profileForm button[type='submit']")

    expect(page.locator("#profileErrorMessage")).to_contain_text(message)
    assert api_calls == [], "invalid input must be blocked before any API call"


@pytest.mark.e2e
def test_profile_duplicate_username_shows_server_error(profile_page: Page, base_url: str):
    other = _register(base_url)
    profile_page.fill("#profileForm #username", other["username"])
    profile_page.click("#profileForm button[type='submit']")
    expect(profile_page.locator("#profileErrorMessage")).to_contain_text("already taken")


@pytest.mark.e2e
def test_profile_duplicate_email_shows_server_error(profile_page: Page, base_url: str):
    other = _register(base_url)
    profile_page.fill("#profileForm #email", other["email"])
    profile_page.click("#profileForm button[type='submit']")
    expect(profile_page.locator("#profileErrorMessage")).to_contain_text("already in use")


# ---------------------------------------------------------------------------
# Negative scenarios - password change
# ---------------------------------------------------------------------------
@pytest.mark.e2e
def test_password_wrong_current_password_shows_error_and_stays(profile_page: Page, base_url: str, user: dict):
    page = profile_page
    _change_password(page, "WrongPass999!", NEW_PASSWORD, NEW_PASSWORD)
    expect(page.locator("#passwordErrorMessage")).to_contain_text("Current password is incorrect")
    assert "/profile" in page.url
    assert page.evaluate("localStorage.getItem('access_token')") is not None

    # the real password is unchanged
    r = requests.post(
        f"{base_url}/auth/login", json={"username": user["username"], "password": PASSWORD}
    )
    assert r.status_code == 200


@pytest.mark.e2e
@pytest.mark.parametrize(
    "new,confirm,message",
    [
        (NEW_PASSWORD, "Different789#", "do not match"),
        ("weakpass", "weakpass", "uppercase"),
        ("NoSpecial1234", "NoSpecial1234", "special"),
        (PASSWORD, PASSWORD, "different from current"),
    ],
    ids=["mismatch", "weak", "no_special_char", "same_as_current"],
)
def test_password_invalid_input_blocked_client_side(profile_page: Page, new, confirm, message):
    page = profile_page
    api_calls = []
    page.on("request", lambda r: api_calls.append(r) if r.url.endswith("/users/me/password") else None)

    _change_password(page, PASSWORD, new, confirm)

    expect(page.locator("#passwordErrorMessage")).to_contain_text(message)
    assert api_calls == [], "invalid input must be blocked before any API call"
    assert "/profile" in page.url


@pytest.mark.e2e
def test_password_empty_current_password_blocked(profile_page: Page):
    _change_password(profile_page, "", NEW_PASSWORD, NEW_PASSWORD)
    expect(profile_page.locator("#passwordErrorMessage")).to_contain_text("current password")


# ---------------------------------------------------------------------------
# API-level negative checks
# ---------------------------------------------------------------------------
@pytest.mark.e2e
@pytest.mark.parametrize(
    "method,path",
    [("get", "/users/me"), ("put", "/users/me"), ("put", "/users/me/password")],
)
def test_profile_endpoints_require_auth(base_url: str, method: str, path: str):
    kwargs = {"json": {}} if method == "put" else {}
    assert getattr(requests, method)(f"{base_url}{path}", **kwargs).status_code == 401
