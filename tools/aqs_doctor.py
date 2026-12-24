"""AQS doctor: check that this machine is ready to run the Agentic QA Studio runner.

Default is check-only and changes nothing. Standard library only, so it runs on a bare machine.

Usage:
    python tools/aqs_doctor.py                       check everything (area: all)
    python tools/aqs_doctor.py --area runner         check only what the runner machine needs
    python tools/aqs_doctor.py --area runner --area api   combine areas
    python tools/aqs_doctor.py --install [--area ...]     create .venv (if needed) and install the
                                                          pinned packages for those areas, then re-check

Areas: runner (tour runner + browser), api (FastAPI service), dev (pytest, ruff), all (default).
Typical: the AVD uses `--area runner`; a developer machine uses the default (all).

--install never touches the global Python and never installs Python or a browser.

Exit codes:
    0  every required check passed (warnings allowed)
    1  at least one required check failed
    2  --install was requested and an install step failed
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import venv
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

MIN_PYTHON = (3, 12)  # minimum supported; newer versions (e.g. 3.14) are accepted
REPO_ROOT = Path(__file__).resolve().parents[1]
AREA_FILES: dict[str, list[Path]] = {
    "runner": [REPO_ROOT / "runner" / "requirements.txt"],
    "api": [REPO_ROOT / "api" / "requirements.txt"],
    "dev": [REPO_ROOT / "requirements-dev.txt"],
}
AREA_CHOICES = [*AREA_FILES, "all"]
ENV_EXAMPLE = REPO_ROOT / ".env.example"

OK, FAIL, WARN = "OK", "FAIL", "WARN"


@dataclass
class Result:
    name: str
    status: str
    detail: str
    fix: str = ""


def check_python() -> Result:
    found = sys.version_info[:2]
    label = f"{found[0]}.{found[1]}.{sys.version_info[2]}"
    need = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    if found >= MIN_PYTHON:
        return Result("Python", OK, f"{label} (minimum {need})")
    return Result(
        "Python", FAIL, f"found {label}, need {need} or newer",
        f"Install Python {need} or newer (needs admin/corporate approval), then re-run with it.",
    )


def check_venv() -> Result:
    if sys.prefix != sys.base_prefix:
        return Result("Virtual env", OK, f"active: {sys.prefix}")
    existing = REPO_ROOT / ".venv"
    hint = "Activate it." if existing.exists() else "Create one: python -m venv .venv"
    return Result("Virtual env", FAIL, "not running inside a virtual environment", hint)


def parse_requirements(path: Path) -> list[tuple[str, str]]:
    pins: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        match = re.fullmatch(r"([A-Za-z0-9_.\-]+)==([A-Za-z0-9_.\-+]+)", line)
        if match:
            pins.append((match.group(1), match.group(2)))
    return pins


def expand_areas(areas: list[str] | None) -> list[str]:
    """Turn the --area choices into an ordered list of concrete areas. Default and 'all' mean every area."""
    if not areas or "all" in areas:
        return list(AREA_FILES)
    return [a for a in AREA_FILES if a in areas]


def requirement_files(areas: list[str] | None) -> list[Path]:
    return [f for area in expand_areas(areas) for f in AREA_FILES[area]]


def check_packages(areas: list[str] | None = None) -> list[Result]:
    results: list[Result] = []
    for req_file in requirement_files(areas):
        rel = req_file.relative_to(REPO_ROOT).as_posix()
        if not req_file.exists():
            results.append(Result(f"Requirements file {rel}", FAIL, "file not found"))
            continue
        for name, wanted in parse_requirements(req_file):
            try:
                installed = metadata.version(name)
            except metadata.PackageNotFoundError:
                results.append(Result(
                    f"Package {name}", FAIL, f"not installed (need {wanted})",
                    f"pip install -r {rel}"))
                continue
            if installed == wanted:
                results.append(Result(f"Package {name}", OK, installed))
            else:
                results.append(Result(
                    f"Package {name}", FAIL, f"installed {installed}, need {wanted}",
                    f"pip install -r {rel}"))
    return results


def check_browser() -> Result:
    known = {
        "edge": (r"Microsoft\Edge\Application\msedge.exe", ("msedge",)),
        "chrome": (r"Google\Chrome\Application\chrome.exe", ("chrome", "google-chrome", "chromium")),
    }
    found: dict[str, str] = {}
    for name, (relative_path, executables) in known.items():
        path = next((p for p in (shutil.which(exe) for exe in executables) if p), None)
        if path is None:
            for env_var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                base = os.environ.get(env_var)
                if base and (Path(base) / relative_path).exists():
                    path = str(Path(base) / relative_path)
                    break
        if path:
            found[name] = path
    if found:
        return Result("Browser", OK, "; ".join(f"{name}: {path}" for name, path in found.items()))
    return Result("Browser", FAIL, "no Edge or Chrome found",
                  "Install Microsoft Edge or Google Chrome (system software, not installed by this tool).")


def check_env_names() -> list[Result]:
    """Report which variable NAMES from .env.example are set. Values are never read out."""
    if not ENV_EXAMPLE.exists():
        return [Result("Env names", WARN, ".env.example not found")]
    results = []
    optional_next = False
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            optional_next = stripped.lower().startswith("# optional")
            continue
        match = re.match(r"([A-Z][A-Z0-9_]*)=", stripped)
        if not match:
            continue
        name = match.group(1)
        is_optional, optional_next = optional_next, False
        if os.environ.get(name):
            results.append(Result(f"Env {name}", OK, "set"))
        elif is_optional:
            results.append(Result(f"Env {name}", OK, "not set (optional)"))
        else:
            results.append(Result(f"Env {name}", WARN, "not set",
                                  "Set it in your environment or a local .env (never commit it)."))
    return results


def run_checks(areas: list[str] | None = None) -> list[Result]:
    results = [check_python(), check_venv()]
    results += check_packages(areas)
    if "runner" in expand_areas(areas):
        results.append(check_browser())
    results += check_env_names()
    return results


def venv_python() -> Path:
    scripts = "Scripts" if os.name == "nt" else "bin"
    exe = "python.exe" if os.name == "nt" else "python"
    return REPO_ROOT / ".venv" / scripts / exe


def install(areas: list[str] | None = None) -> int:
    """Create .venv if needed and install pinned packages for the areas into it. Returns 0 or 2."""
    py = check_python()
    if py.status != OK:
        print(f"[FAIL] Cannot install: {py.detail}\n        -> {py.fix}")
        return 2

    in_venv = sys.prefix != sys.base_prefix
    if in_venv:
        target = Path(sys.executable)
        print(f"Using the active virtual environment: {sys.prefix}")
    else:
        target = venv_python()
        if not target.exists():
            if (REPO_ROOT / ".venv").exists():
                print("[FAIL] .venv exists but has no usable Python. Delete or repair it, then re-run.")
                return 2
            print(f"Creating virtual environment: {REPO_ROOT / '.venv'}")
            venv.create(REPO_ROOT / ".venv", with_pip=True)
        else:
            print(f"Using existing virtual environment: {REPO_ROOT / '.venv'}")

    for req_file in requirement_files(areas):
        if not req_file.exists():
            print(f"[FAIL] Requirements file not found: {req_file}")
            return 2
        rel = req_file.relative_to(REPO_ROOT).as_posix()
        print(f"Installing {rel} ...")
        done = subprocess.run([str(target), "-m", "pip", "install", "--disable-pip-version-check",
                               "-r", str(req_file)], check=False)
        if done.returncode != 0:
            print(f"[FAIL] pip install failed for {rel}")
            return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check (and optionally set up) the AQS environment.")
    parser.add_argument("--install", action="store_true",
                        help="create .venv and install pinned packages into it, then re-check")
    parser.add_argument("--area", action="append", choices=AREA_CHOICES, metavar="AREA",
                        help="runner, api, dev or all (default all); may be given more than once")
    args = parser.parse_args(argv)

    if args.install:
        if install(args.area) != 0:
            return 2
        print("\nRe-checking inside the virtual environment ...\n")
        python = Path(sys.executable) if sys.prefix != sys.base_prefix else venv_python()
        recheck_cmd = [str(python), str(Path(__file__).resolve())]
        for area in args.area or []:
            recheck_cmd += ["--area", area]
        return subprocess.run(recheck_cmd, check=False).returncode

    return report(run_checks(args.area))


def report(results: list[Result]) -> int:
    tag = {OK: "[ OK ]", FAIL: "[FAIL]", WARN: "[WARN]"}
    for r in results:
        print(f"{tag[r.status]} {r.name}: {r.detail}")
        if r.fix and r.status != OK:
            print(f"        -> {r.fix}")
    failed = sum(r.status == FAIL for r in results)
    warned = sum(r.status == WARN for r in results)
    print(f"\nSummary: {len(results) - failed - warned} ok, {warned} warning(s), {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
