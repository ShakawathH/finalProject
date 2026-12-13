# 🧮 Final Project – Calculations App with User Profile & Password Change (FastAPI)

A FastAPI application where logged-in users can **B**rowse, **R**ead, **E**dit, **A**dd, and **D**elete their own calculations (addition, subtraction, multiplication, division). Users can also **update their profile** (username, email, name) and **change their password** from a profile page. It includes a browser front-end, a PostgreSQL database, Playwright end-to-end tests, and a GitHub Actions CI/CD pipeline that publishes the Docker image to Docker Hub.

- **GitHub Repository:** `https://github.com/ShakawathH/finalProject`
- **Docker Hub Repository:** https://hub.docker.com/repository/docker/shakawathh/finalproject/general

---

# ✨ 1. Features

- **User accounts:** register and log in with JWT authentication.
- **User profile & password change (new):**
  - A **Profile** page (`/profile`, linked in the header when logged in) to update username, email, first name and last name.
  - A **Change Password** form that requires the current password; the new password is hashed with bcrypt before it is stored.
  - Username and email must stay unique. After a password change the user is signed out and must log in again with the new password.
  - Client-side validation (username length, email format, password strength, matching confirmation) plus the same rules enforced on the server with Pydantic.
- **BREAD endpoints** for calculations, scoped to the logged-in user:
  - **Browse** – list all of my calculations
  - **Read** – view one calculation by ID
  - **Edit** – update the inputs (the result is recalculated)
  - **Add** – create a calculation from an operation type and numbers
  - **Delete** – remove a calculation
- **Front-end pages** for every BREAD operation, with client-side validation (numeric checks, minimum two numbers, valid operation type, no division by zero).
- **Server-side validation** with Pydantic, returning clear error codes (400 / 401 / 404 / 422).
- **Tests:** unit, integration, API end-to-end, and Playwright UI end-to-end.
- **CI/CD:** GitHub Actions runs tests, scans the image with Trivy, and pushes to Docker Hub.

> The operation **type** cannot be changed after a calculation is created. To use a different operation, delete it and add a new one.

---

# 🧩 2. Clone the Repository

```bash
git clone <your-github-repo-url>
cd finalProject
```

---

# 🛠️ 3. Install Python and Dependencies

Use **Python 3.12** (3.10+ also works).

```bash
python3 --version
```

## Create and Activate a Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate   # Mac/Linux
venv\Scripts\activate.bat  # Windows
```

## Install Required Packages

```bash
pip install -r requirements.txt
playwright install chromium
```

> `playwright install chromium` downloads the browser used by the UI tests. On a fresh Linux machine use `playwright install --with-deps chromium`.

---

# 🗄️ 4. Database Setup

The app uses **PostgreSQL**. The easiest way to get one is with Docker Compose:

```bash
docker compose up -d db
```


# 🚀 5. Running the Application

## Without Docker (local Python)

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

## With Docker Compose (app + Postgres + pgAdmin)

```bash
docker compose up --build
```

| Service | URL |
| --- | --- |
| Application | http://localhost:8000 |
| Swagger / OpenAPI docs | http://localhost:8000/docs |
| pgAdmin | http://localhost:5050 (`admin@example.com` / `admin`) |

## Pull and Run the Published Image from Docker Hub

The image needs a reachable PostgreSQL database:

```bash
docker pull shakawathh/finalproject:latest

docker run -p 8000:8000 \
  -e DATABASE_URL=postgresql://postgres:postgres@host.docker.internal:5432/fastapi_db \
  shakawathh/finalproject:latest
```

> If the app crashes on registration or login with a 500 error, check the server logs (`docker compose logs web` or the `uvicorn` terminal). The most common causes are the database not running or tables dropped by a test run while the server was up. Restart the server to recreate them.

---

# 🖥️ 5. Using the Front-End

1. Go to `/register` and create an account.
2. Log in at `/login`. You are redirected to the **dashboard**.
3. On the dashboard:
   - **Add** – choose an operation, enter numbers separated by commas (for example `5, 10, 15`), and click **Calculate**.
   - **Browse** – your calculation history is listed in the table.
   - **Read** – click **View** on a row for the full details.
   - **Edit** – click **Edit**, change the numbers, and **Save Changes**. The result is recalculated and saved.
   - **Delete** – click **Delete** on a row (or on the detail page) and confirm.

**Profile and password (new):**

1. Log in, then click **Profile** in the header.
2. Edit your username, email or name and click **Save Profile**.
3. To change your password, enter your current password, then the new password twice, and click **Change Password**. You are sent back to the login page; log in with the new password.

The new password must have at least 8 characters, an uppercase letter, a lowercase letter, a number and a special character.

**Client-side validation** blocks the request and shows an error when:

- fewer than two numbers are entered
- any value is not a valid number (for example `5, abc`)
- the operation is division and any divisor is `0`

---

# 🔌 6. API Reference (BREAD)

All calculation endpoints require the header `Authorization: Bearer <access_token>`. Get a token from `POST /auth/login`.

| Operation | Method and path | Success | Errors |
| --- | --- | --- | --- |
| **Browse** | `GET /calculations` | `200` list | `401` |
| **Read** | `GET /calculations/{id}` | `200` | `400` bad id, `401`, `404` |
| **Edit** | `PUT` or `PATCH /calculations/{id}` | `200` | `400` (e.g. divide by zero), `401`, `404`, `422` |
| **Add** | `POST /calculations` | `201` | `401`, `422` |
| **Delete** | `DELETE /calculations/{id}` | `204` | `400`, `401`, `404` |

Users can only see and change their own calculations. Another user's calculation returns `404`.

**Example – add a calculation**

```bash
curl -X POST http://localhost:8000/calculations \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"type": "addition", "inputs": [10.5, 3, 2]}'
```

**Valid types:** `addition`, `subtraction`, `multiplication`, `division`. At least two numbers are required. Subtraction and division are applied left to right (`100, 4, 5` → `100 / 4 / 5 = 5`).

## User Profile and Password Endpoints (new)

These endpoints also require `Authorization: Bearer <access_token>`.

| Operation | Method and path | Success | Errors |
| --- | --- | --- | --- |
| **Get my profile** | `GET /users/me` | `200` user | `401` |
| **Update my profile** | `PUT` or `PATCH /users/me` | `200` user | `400` (username/email taken, nothing to update), `401`, `422` |
| **Change my password** | `PUT /users/me/password` | `200` `{"message": ...}` | `400` (wrong current password), `401`, `422` (mismatch, weak, same as current) |

```bash
curl -X PUT http://localhost:8000/users/me/password \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"current_password": "OldPass123!", "new_password": "NewPass456@", "confirm_new_password": "NewPass456@"}'
```

Interactive documentation is available at `/docs` while the app is running.

---

# 🧪 7. Running the Tests

Create a separate test database once (if it does not exist):

```bash
docker compose exec db psql -U postgres -c "CREATE DATABASE fastapi_test_db;"
```

Point the tests at it and run:

```bash
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/fastapi_test_db   # Windows: set DATABASE_URL=...
pytest
```

Useful variations:

```bash
pytest tests/unit -v                              # unit tests
pytest tests/integration -v                       # integration tests
pytest tests/e2e -v                               # API + Playwright UI tests
pytest tests/e2e/test_calculations_ui.py -v       # Playwright BREAD UI tests only
pytest tests/e2e/test_profile_ui.py -v            # Playwright profile / password-change tests only
pytest tests/unit/test_profile_logic.py -v        # profile / password unit tests only
pytest tests/integration/test_profile.py -v       # profile / password integration tests only
pytest --preserve-db                              # keep tables after the run
```

A coverage report is printed in the terminal and written to `htmlcov/index.html`.

**What the profile / password tests cover:**

| Level | File | Scenarios |
| --- | --- | --- |
| Unit | `tests/unit/test_profile_logic.py` | password hashing and change logic (wrong current password, same password, too short); profile update rules (uniqueness, allow-list, empty update); `PasswordUpdate` / `UserUpdate` schema validation |
| Integration | `tests/integration/test_profile.py` | routes against the real database: profile read/update persisted, partial update, duplicate username/email, password hash changed in the DB, old password rejected and new accepted at login, `401` without a token, `422` validation errors |
| E2E (Playwright) | `tests/e2e/test_profile_ui.py` | **login → profile → change password → re-login**; profile edits persist after reload; login with the new username; client-side validation (username, email, name, weak/mismatched/same password); duplicate username/email; wrong current password; profile page without a token redirects to login |

**What the Playwright tests cover** (`tests/e2e/test_calculations_ui.py`):

| Type | Scenarios |
| --- | --- |
| Positive | UI login; add (all four operations); read details; edit and confirm the change persists after reload; delete from the dashboard and from the detail page; users only see their own calculations |
| Negative | invalid numbers blocked client-side; division by zero on add and edit; wrong password; dashboard without a token redirects to login; nonexistent calculation; another user's calculation; all endpoints return `401` without a token; `400`/`404`/`422` error responses |

---

# 🐳 8. Docker and Docker Hub

## Build the Image Locally

```bash
docker build -t shakawathh/finalproject .
```

## Push to Docker Hub Manually (optional)

```bash
docker login
docker push shakawathh/finalproject:latest
```

The CI/CD pipeline does this automatically on every push to `main`. The image is published as:

- `shakawathh/finalproject:latest`
- `shakawathh/finalproject:<commit-sha>`

Docker Hub: https://hub.docker.com/repository/docker/shakawathh/finalproject/general

---

# 🔄 9. CI/CD Pipeline

The workflow in `.github/workflows/test.yml` runs on every push and pull request to `main`:

1. **test** – starts a PostgreSQL service, installs dependencies and Playwright, then runs unit, integration, and e2e tests.
2. **security** – builds the Docker image and scans it with Trivy (reports fixable CRITICAL/HIGH issues).
3. **deploy** – on `main` only, builds and pushes the image to Docker Hub.

**Required GitHub repository secrets** (Settings → Secrets and variables → Actions):

- `DOCKERHUB_USERNAME` –  Docker Hub username
- `DOCKERHUB_TOKEN` – Docker Hub access token

The unit, integration and e2e test files for the profile feature live in the existing `tests/` folders, so the pipeline runs them automatically. The `deploy` job only runs after `test` and `security` succeed.

---

# 🗃️ Database Migrations (Alembic)

The profile and password features use columns that already exist on the `users` table (`username`, `email`, `password`, `updated_at`), so **no schema change and no Alembic migration is needed**. Tables are created automatically at startup (`Base.metadata.create_all`).

---

# 📝 10. Submission Instructions

```bash
git add .
git commit -m "Final project - user profile and password change"
git push origin main
```

# 🔥 Useful Commands Cheat Sheet

| Action | Command |
| ------ | ------- |
| Create virtual environment | `python3 -m venv venv` |
| Activate virtual environment | `source venv/bin/activate` / `venv\Scripts\activate.bat` |
| Install Python packages | `pip install -r requirements.txt` |
| Install Playwright browser | `playwright install chromium` |
| Start Postgres only | `docker compose up -d db` |
| Run the app locally | `uvicorn app.main:app --reload` |
| Run app + DB + pgAdmin | `docker compose up --build` |
| View container logs | `docker compose logs web` |
| Run all tests | `pytest` |
| Run Playwright UI tests | `pytest tests/e2e/test_calculations_ui.py tests/e2e/test_profile_ui.py -v` |
| Build Docker image | `docker build -t shakawathh/finalproject .` |
| Pull image from Docker Hub | `docker pull shakawathh/finalproject:latest` |
| Push code to GitHub | `git add . && git commit -m "message" && git push` |

