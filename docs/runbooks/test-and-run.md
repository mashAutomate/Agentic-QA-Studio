# Runbook: set up, test and run (Windows, PowerShell)

Run every command from the **repo root** (the folder that contains `runner`, `api`, `contracts`, `tools`).
Check your prompt first: it should end in `...\Agentic-QA-Studio>` with nothing after it.
The commands call `.\.venv\Scripts\python.exe` / `..\.venv\Scripts\python.exe` directly, so you do not have to activate the venv.

## 1. First-time setup (new machine)

Needs Python 3.12 or newer (use `py`, not `python`: `python` may be the Microsoft Store stub).

```powershell
py tools\aqs_doctor.py --install --area runner --area api --area dev
```

This creates `.venv` at the repo root and installs the pinned packages. It never installs Python, browsers or other system software.
Needs access to PyPI. Edge or Chrome must already be installed for the runner.

## 2. Check readiness

```powershell
.\.venv\Scripts\python.exe tools\aqs_doctor.py
```

Expect `0 failed`. Warnings for unset names such as `AQS_ENVIRONMENT` or `AQS_KEYVAULT_URI` are normal until those are configured. Names marked optional show `OK`.

Check one area only: add `--area runner`, `--area api` or `--area dev`.

## 3. Lint (reads the code, does not run it)

```powershell
foreach ($d in "runner","api","contracts","tools") { Push-Location $d; ..\.venv\Scripts\python.exe -m ruff check .; Pop-Location }
```

Expect `All checks passed!` four times.

## 4. Tests

Fast suites (about 5 seconds):

```powershell
foreach ($d in "contracts","tools","api") { Push-Location $d; ..\.venv\Scripts\python.exe -m pytest -q; Pop-Location }
```

| Area | Expected |
|---|---|
| contracts | 47 passed |
| tools | 8 passed |
| api | 61 passed (plus one harmless Starlette `httpx` deprecation warning) |

Runner suite (about 2.5 minutes). It starts real browsers **headless** (no window appears) and a real API process:

```powershell
Push-Location runner; ..\.venv\Scripts\python.exe -m pytest -q; Pop-Location
```

Expect `175 passed`. Edge or Chrome must be installed. Do not interrupt it.

## 5. Visible end-to-end tour (optional, about 1 minute)

Open three terminals, each at the repo root.

**Terminal 1: the API** (generates a key and prints it; copy it):

```powershell
$k = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"; $env:AQS_API_KEYS = "runner:$k"; $env:AQS_CATALOG_FILE = "runner\demo\catalog.demo.json"; Write-Host "KEY: $k"; .\.venv\Scripts\python.exe -m uvicorn aqs_api.main:app --app-dir api/src --port 8000
```

**Terminal 2: the demo site:**

```powershell
cd runner; $env:PYTHONPATH = "src"; ..\.venv\Scripts\python.exe -m aqs_runner demo-site
```

**Terminal 3: the tour** (replace `<KEY>` with the key from terminal 1):

```powershell
$env:AQS_SECRET_TRAINING_PASSWORD = "demo-pass"; $env:AQS_SECRET_CATALOG_API_KEY = "<KEY>"; cd runner; $env:PYTHONPATH = "src"; ..\.venv\Scripts\python.exe -m aqs_runner run demo\verified\manifests\kt-manifest.demoapp.json --catalog-url http://127.0.0.1:8000 --browser edge
```

Expect a visible, maximized Edge window, 6 of 6 steps done (step 3 completes through its fallback selector) and exit code 0.
Use `--browser chrome` to try Chrome. Stop the API and the demo site with Ctrl+C.

**Show the missing-key failure:** in terminal 3 run `Remove-Item Env:AQS_SECRET_CATALOG_API_KEY`, then run the tour command again without that variable. Expect exit code 1 and "needs a valid API key; set AQS_SECRET_CATALOG_API_KEY".

After this section your terminal is inside `runner`. Go back with `cd ..` and clear the variable with `Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue`.

## 6. Other runner commands

Run from `runner` with `$env:PYTHONPATH = "src"` set (or from the repo root with `-m aqs_runner` after setting it):

| Purpose | Command |
|---|---|
| Preflight (Python, packages, browser) | `..\.venv\Scripts\python.exe -m aqs_runner` |
| Validate a manifest | `..\.venv\Scripts\python.exe -m aqs_runner validate <manifest>` |
| Open a page in the browser | `..\.venv\Scripts\python.exe -m aqs_runner open --demo` |
| Run a tour from a catalog file | `... -m aqs_runner run <manifest> --demo --catalog <file>` |

Useful `run` options: `--browser edge|chrome`, `--pace <seconds>`, `--events-file <file>`, `--correlation-id <id>`, `--headless` (for tests only; real tours are visible).

## 7. API keys (reference)

| Name | Used by | Meaning |
|---|---|---|
| `AQS_API_KEYS` | API | `name:key,name:key`; each key 32+ characters. Create one with `py -c "import secrets; print(secrets.token_urlsafe(32))"`. The API refuses to start without keys. |
| `AQS_API_AUTH=disabled` | API | Local development only. Switches authentication off, with a warning. Not allowed together with `AQS_API_KEYS`. |
| `AQS_SECRET_CATALOG_API_KEY` | runner | The key the runner sends as `X-API-Key`. It is refused over plain `http` to any non-local host; use `https`. |

Never put real values in Git. `/health`, `/docs` and `/openapi.json` stay open.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `aqs_doctor.py` is not recognized | It is a Python script. Run `python tools\aqs_doctor.py` (venv active) or use the full `.\.venv\Scripts\python.exe` form. |
| `Push-Location : Cannot find path ...` | You are in the wrong folder. Go to the repo root (`cd ..` as many times as needed) and re-check the prompt. |
| `did not find executable at ...Python313\python.exe` | The command found a different `.venv` in a parent folder. Run it from the repo root. |
| `python` opens the Microsoft Store | Use `py`, or the venv's `python.exe`. |
| Runner tests fail with no browser | Install Edge or Chrome. Check with the doctor. |
| Tour exits 1 with "cannot reach the catalog API" | The API is not running or the port is wrong. |
| Tour exits 1 with "needs a valid API key" | Set `AQS_SECRET_CATALOG_API_KEY` to a key listed in the API's `AQS_API_KEYS`. |
| API fails at start with an auth config message | Set `AQS_API_KEYS`, or for local development only `AQS_API_AUTH=disabled`. |
| No browser window during `pytest` | Expected: the tests run headless. |
