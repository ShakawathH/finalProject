"""
Playwright E2E tests for the Calculations BREAD front-end.

Place this file at: tests/e2e/test_calculations_ui.py
Run with:           pytest tests/e2e/test_calculations_ui.py -v
"""
from uuid import uuid4

import pytest
import requests
from playwright.sync_api import Page, expect


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@pytest.fixture
def base_url(fastapi_server: str) -> str:
    return fastapi_server.rstrip("/")


def _make_user() -> dict:
    suffix = uuid4().hex[:10]
    return {
        "first_name": "Ui",
        "last_name": "Tester",
        "email": f"ui_{suffix}@example.com",
        "username": f"ui_{suffix}",
        "password": "SecurePass123!",
        "confirm_password": "SecurePass123!",
    }


def _register_and_login_api(base_url: str) -> dict:
    user = _make_user()
    r = requests.post(f"{base_url}/auth/register", json=user)
    assert r.status_code == 201, r.text
    r = requests.post(
        f"{base_url}/auth/login",
        json={"username": user["username"], "password": user["password"]},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    data["password"] = user["password"]
    return data


def _login_in_browser(page: Page, base_url: str, auth: dict) -> None:
    """Seed localStorage the same way login.html does, then open the dashboard."""
    page.goto(f"{base_url}/login")
    page.evaluate(
        """(a) => {
            localStorage.setItem('access_token', a.access_token);
            localStorage.setItem('refresh_token', a.refresh_token);
            localStorage.setItem('username', a.username);
            localStorage.setItem('user_id', a.user_id);
        }""",
        auth,
    )
    page.goto(f"{base_url}/dashboard")


def _add_calculation(page: Page, calc_type: str, inputs: str) -> None:
    page.select_option("#calcType", calc_type)
    page.fill("#calcInputs", inputs)
    page.click("#calculationForm button[type='submit']")


@pytest.fixture
def auth(base_url: str) -> dict:
    return _register_and_login_api(base_url)


@pytest.fixture
def logged_in_page(page: Page, base_url: str, auth: dict) -> Page:
    _login_in_browser(page, base_url, auth)
    return page


# ---------------------------------------------------------------------------
# Positive scenarios
# ---------------------------------------------------------------------------
@pytest.mark.e2e
def test_login_through_ui_reaches_dashboard(page: Page, base_url: str, auth: dict):
    page.goto(f"{base_url}/login")
    page.fill("#username", auth["username"])
    page.fill("#password", auth["password"])
    page.click("#loginForm button[type='submit']")
    page.wait_for_url("**/dashboard")
    expect(page.locator("#layoutUserWelcome")).to_contain_text(auth["username"])


@pytest.mark.e2e
def test_add_calculation_shows_in_browse_table(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "addition", "5, 10, 15")
    expect(page.locator("#successMessage")).to_contain_text("30")
    row = page.locator("#calculationsTable tr", has_text="5, 10, 15")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("30")


@pytest.mark.e2e
@pytest.mark.parametrize(
    "calc_type,inputs,expected",
    [
        ("addition", "1, 2", "3"),
        ("subtraction", "10, 3, 2", "5"),
        ("multiplication", "2, 3, 4", "24"),
        ("division", "100, 4, 5", "5"),
    ],
)
def test_add_each_operation_type(logged_in_page: Page, calc_type, inputs, expected):
    page = logged_in_page
    _add_calculation(page, calc_type, inputs)
    expect(page.locator("#successMessage")).to_contain_text(expected)


@pytest.mark.e2e
def test_read_calculation_details_page(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "multiplication", "6, 7")
    row = page.locator("#calculationsTable tr", has_text="6, 7")
    expect(row).to_have_count(1)
    row.get_by_role("link", name="View").click()
    page.wait_for_url("**/dashboard/view/*")
    details = page.locator("#calcDetails")
    expect(details).to_contain_text("42")
    expect(details).to_contain_text("multiplication")
    expect(details).to_contain_text("6, 7")


@pytest.mark.e2e
def test_edit_calculation_updates_result_and_persists(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "addition", "1, 2")
    row = page.locator("#calculationsTable tr", has_text="1, 2")
    row.get_by_role("link", name="Edit").click()
    page.wait_for_url("**/dashboard/edit/*")
    expect(page.locator("#editCard")).to_be_visible()
    page.fill("#calcInputs", "20, 22")
    page.click("#editCalculationForm button[type='submit']")
    # edit page redirects to the view page after saving
    page.wait_for_url("**/dashboard/view/*")
    expect(page.locator("#calcDetails")).to_contain_text("42")
    page.reload()  # proves the change is in the database, not just the DOM
    expect(page.locator("#calcDetails")).to_contain_text("20, 22")


@pytest.mark.e2e
def test_delete_calculation_from_dashboard(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "addition", "111, 222")
    row = page.locator("#calculationsTable tr", has_text="111, 222")
    expect(row).to_have_count(1)
    page.once("dialog", lambda d: d.accept())
    row.locator(".delete-calc").click()
    expect(page.locator("#calculationsTable tr", has_text="111, 222")).to_have_count(0)


@pytest.mark.e2e
def test_delete_calculation_from_view_page(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "subtraction", "9, 4")
    page.locator("#calculationsTable tr", has_text="9, 4").get_by_role("link", name="View").click()
    page.wait_for_url("**/dashboard/view/*")
    page.once("dialog", lambda d: d.accept())
    page.click("#deleteBtn")
    page.wait_for_url("**/dashboard")
    expect(page.locator("#calculationsTable tr", has_text="9, 4")).to_have_count(0)


@pytest.mark.e2e
def test_browse_only_shows_current_users_calculations(page: Page, base_url: str):
    a, b = _register_and_login_api(base_url), _register_and_login_api(base_url)
    requests.post(
        f"{base_url}/calculations",
        json={"type": "addition", "inputs": [777, 1]},
        headers={"Authorization": f"Bearer {a['access_token']}"},
    )
    _login_in_browser(page, base_url, b)
    expect(page.locator("#calculationsTable")).not_to_contain_text("777")


# ---------------------------------------------------------------------------
# Negative scenarios
# ---------------------------------------------------------------------------
@pytest.mark.e2e
def test_dashboard_without_token_redirects_to_login(page: Page, base_url: str):
    page.goto(f"{base_url}/login")
    page.evaluate("localStorage.clear()")
    page.goto(f"{base_url}/dashboard")
    page.wait_for_url("**/login")


@pytest.mark.e2e
def test_login_with_wrong_password_shows_error(page: Page, base_url: str, auth: dict):
    page.goto(f"{base_url}/login")
    page.fill("#username", auth["username"])
    page.fill("#password", "WrongPassword999!")
    page.click("#loginForm button[type='submit']")
    expect(page.locator("#errorAlert")).to_be_visible()
    assert "/login" in page.url


@pytest.mark.e2e
@pytest.mark.parametrize("bad_inputs", ["5", "abc, def", "5, abc", "", "5,, 3"])
def test_add_rejects_invalid_numbers_client_side(logged_in_page: Page, bad_inputs):
    page = logged_in_page
    requests_made = []
    page.on(
        "request",
        lambda r: requests_made.append(r) if r.method == "POST" and r.url.endswith("/calculations") else None,
    )
    _add_calculation(page, "addition", bad_inputs)
    expect(page.locator("#errorAlert")).to_be_visible()
    assert requests_made == [], "Invalid input must be blocked before any API call"


@pytest.mark.e2e
def test_add_rejects_division_by_zero_client_side(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "division", "10, 0")
    expect(page.locator("#errorMessage")).to_contain_text("zero")


@pytest.mark.e2e
def test_edit_rejects_division_by_zero(logged_in_page: Page):
    page = logged_in_page
    _add_calculation(page, "division", "10, 2")
    page.locator("#calculationsTable tr", has_text="10, 2").get_by_role("link", name="Edit").click()
    page.wait_for_url("**/dashboard/edit/*")
    expect(page.locator("#editCard")).to_be_visible()
    page.fill("#calcInputs", "10, 0")
    page.click("#editCalculationForm button[type='submit']")
    expect(page.locator("#errorMessage")).to_contain_text("zero")


@pytest.mark.e2e
def test_view_nonexistent_calculation_shows_not_found(logged_in_page: Page, base_url: str):
    page = logged_in_page
    page.goto(f"{base_url}/dashboard/view/{uuid4()}")
    expect(page.locator("#errorState")).to_be_visible()


@pytest.mark.e2e
def test_cannot_view_another_users_calculation(page: Page, base_url: str):
    owner, intruder = _register_and_login_api(base_url), _register_and_login_api(base_url)
    created = requests.post(
        f"{base_url}/calculations",
        json={"type": "addition", "inputs": [1, 2]},
        headers={"Authorization": f"Bearer {owner['access_token']}"},
    ).json()
    _login_in_browser(page, base_url, intruder)
    page.goto(f"{base_url}/dashboard/view/{created['id']}")
    expect(page.locator("#errorState")).to_be_visible()


# ---------------------------------------------------------------------------
# API-level negative checks (unauthorized access / error responses)
# ---------------------------------------------------------------------------
@pytest.mark.e2e
@pytest.mark.parametrize(
    "method,path",
    [("get", "/calculations"), ("post", "/calculations"),
     ("get", f"/calculations/{uuid4()}"), ("put", f"/calculations/{uuid4()}"),
     ("delete", f"/calculations/{uuid4()}")],
)
def test_calculation_endpoints_require_auth(base_url: str, method: str, path: str):
    kwargs = {"json": {"type": "addition", "inputs": [1, 2]}} if method in ("post", "put") else {}
    r = getattr(requests, method)(f"{base_url}{path}", **kwargs)
    assert r.status_code == 401


@pytest.mark.e2e
def test_api_error_codes(base_url: str, auth: dict):
    h = {"Authorization": f"Bearer {auth['access_token']}"}
    # invalid type -> 422
    assert requests.post(f"{base_url}/calculations", headers=h,
                         json={"type": "power", "inputs": [1, 2]}).status_code == 422
    # too few inputs -> 422
    assert requests.post(f"{base_url}/calculations", headers=h,
                         json={"type": "addition", "inputs": [1]}).status_code == 422
    # malformed id -> 400, unknown id -> 404
    assert requests.get(f"{base_url}/calculations/not-a-uuid", headers=h).status_code == 400
    assert requests.get(f"{base_url}/calculations/{uuid4()}", headers=h).status_code == 404
    # division by zero on update must be a 4xx, never a 500
    c = requests.post(f"{base_url}/calculations", headers=h,
                      json={"type": "division", "inputs": [10, 2]}).json()
    r = requests.put(f"{base_url}/calculations/{c['id']}", headers=h, json={"inputs": [10, 0]})
    assert r.status_code in (400, 422), r.text