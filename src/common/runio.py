"""Общие функции запуска: защита каталогов и журнал прогона (*.run.json).

Скрипты запускаются из корня репозитория: python -m src.<пакет>.<скрипт> ...
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import subprocess
import sys
from importlib import metadata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Каталоги, запись в которые требует явного флага --allow-protected.
PROTECTED_DIRS = [
    REPO_ROOT / "data" / "raw",
    REPO_ROOT / "data" / "processed" / "tei" / "automatic",
    REPO_ROOT / "data" / "processed" / "tei" / "reports",
]

PACKAGES = ["natasha", "lxml"]


def add_output_args(parser) -> None:
    parser.add_argument("--overwrite", action="store_true", help="Разрешить перезапись существующих выходных файлов.")
    parser.add_argument(
        "--allow-protected",
        action="store_true",
        help="Разрешить запись в data/raw/, tei/automatic/ и tei/reports/.",
    )


def check_output(path: Path, args) -> Path:
    """Проверяет, что выходной путь допустим; создаёт родительский каталог."""
    path = Path(path).resolve()
    for protected in PROTECTED_DIRS:
        if path.is_relative_to(protected) and not args.allow_protected:
            sys.exit(f"[error] Запись в защищённый каталог запрещена без --allow-protected: {path}")
    if path.exists() and not args.overwrite:
        sys.exit(f"[error] Файл уже существует, нужен --overwrite: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def check_input(path: Path) -> Path:
    path = Path(path)
    if not path.exists():
        sys.exit(f"[error] Входной файл не найден: {path}")
    return path


def _rel(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _sha256(path: Path) -> str | None:
    path = Path(path)
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(*cmd: str) -> str | None:
    try:
        return subprocess.check_output(["git", *cmd], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


def write_run_log(outputs: list[Path], inputs: list[Path], params: dict | None = None) -> Path:
    """Пишет <первый выход>.run.json: команда, дата, входы с sha256, выходы, коммит, версии пакетов."""
    versions = {}
    for name in PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    log = {
        "command": " ".join([Path(sys.executable).name, *sys.argv]),
        "argv": sys.argv,
        "timestamp": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "python": sys.version.split()[0],
        "packages": versions,
        "params": params or {},
        "inputs": [{"path": _rel(p), "sha256": _sha256(p)} for p in inputs],
        "outputs": [{"path": _rel(p), "sha256": _sha256(p)} for p in outputs],
    }
    log_path = Path(str(outputs[0]) + ".run.json")
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[run] {_rel(log_path)}")
    return log_path
