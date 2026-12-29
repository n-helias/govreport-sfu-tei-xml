"""Валидация XML по схеме TEI P5 (RELAX NG), задача 2.1. Только чтение.

Схема: tei_all.rng из официального релиза TEI P5 (github.com/TEIC/TEI, релиз P5_Release_4.12.0,
архив tei-4.12.0.zip, путь xml/tei/custom/schema/relaxng/tei_all.rng). Схема не хранится в Git;
её sha256 пишется в журнал прогона. Получение:

    gh release download P5_Release_4.12.0 -R TEIC/TEI -p tei-4.12.0.zip -D data/interim/schemas
    unzip -oj data/interim/schemas/tei-4.12.0.zip xml/tei/custom/schema/relaxng/tei_all.rng -d data/interim/schemas

Запуск:
    .venv/bin/python -m src.checks.validate_tei --schema data/interim/schemas/tei_all.rng --output-dir data/interim/tei_validation

Ограничения: проверяется только грамматика RELAX NG средствами libxml2 (lxml), с --jing — дополнительно Jing; правила Schematron
из ODD TEI не проверяются. Нечитаемые XML отмечаются как not_wellformed и не валидируются.
Выход: validation.csv (файл, статус, число ошибок, первая ошибка), errors.csv (все ошибки), summary.md.
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from collections import Counter
from pathlib import Path

import lxml.etree as ET

from src.common.runio import REPO_ROOT, add_output_args, check_input, check_output, write_run_log


def rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def layer_of(p: Path) -> str:
    base = REPO_ROOT / "data" / "processed" / "tei"
    return p.resolve().relative_to(base).parts[0] if p.resolve().is_relative_to(base) else ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Валидация XML по TEI P5 (RELAX NG).")
    parser.add_argument("--schema", required=True)
    parser.add_argument("--xml-root", nargs="+", default=["data/processed/tei/automatic", "data/processed/tei/reports"])
    parser.add_argument("--output-dir", default="data/interim/tei_validation")
    parser.add_argument("--jing", help="Путь к jing.jar для перекрёстной проверки (Maven: org.relaxng:jing:20241231).")
    add_output_args(parser)
    args = parser.parse_args()

    schema_path = check_input(args.schema)
    out_dir = Path(args.output_dir)
    out_v = check_output(out_dir / "validation.csv", args)
    out_e = check_output(out_dir / "errors.csv", args)
    out_s = check_output(out_dir / "summary.md", args)

    rng = ET.RelaxNG(ET.parse(str(schema_path)))
    files = sorted(p for root in args.xml_root for p in check_input(Path(root)).rglob("*.xml"))
    results, errors = [], []
    for p in files:
        try:
            doc = ET.parse(str(p), ET.XMLParser(huge_tree=True))
        except ET.XMLSyntaxError as e:
            results.append({"file": rel(p), "layer": layer_of(p), "status": "not_wellformed", "errors": 0, "first_error": str(e)})
            continue
        ok = rng.validate(doc)
        log = list(rng.error_log)
        for e in log:
            errors.append({"file": rel(p), "line": e.line, "message": e.message})
        results.append({"file": rel(p), "layer": layer_of(p),
                        "status": "valid" if ok else "invalid", "errors": len(log), "first_error": log[0].message if log else ""})

    fields = ["file", "layer", "status", "errors", "first_error"]
    if args.jing:
        jing = check_input(args.jing)
        checked = [r for r in results if r["status"] != "not_wellformed"]
        proc = subprocess.run(["java", "-jar", str(jing), str(schema_path), *[str(REPO_ROOT / r["file"]) for r in checked]], capture_output=True, text=True)
        bad = {rel(Path(line.split(":")[0])) for line in proc.stdout.splitlines() if ":" in line}
        for r in checked:
            r["jing_status"] = "invalid" if r["file"] in bad else "valid"
        fields.append("jing_status")
        disagree = sum(r["status"] != r["jing_status"] for r in checked)
        print(f"[info] jing: расхождений с lxml {disagree} из {len(checked)}")
    with open(out_v, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(results)
    with open(out_e, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["file", "line", "message"])
        w.writeheader()
        w.writerows(errors)

    by = Counter((r["layer"], r["status"]) for r in results)
    msgs = Counter(e["message"] for e in errors)
    lines = ["# Валидация по TEI P5 (tei_all.rng)", "",
             "Сформировано `src/checks/validate_tei.py`; схема, команда и sha256 — `validation.csv.run.json`. Проверена только грамматика RELAX NG (libxml2), без Schematron.", "",
             "| Слой | Статус | Файлов |", "|---|---|---|"]
    lines += [f"| {layer} | {status} | {n} |" for (layer, status), n in sorted(by.items())]
    lines += ["", "## Частые сообщения об ошибках", "", "| Сообщение | Раз |", "|---|---|"]
    lines += [f"| {m.replace('|', '/')[:160]} | {n} |" for m, n in msgs.most_common(15)]
    out_s.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_run_log([out_v, out_e, out_s], [schema_path, *files, *([Path(args.jing)] if args.jing else [])], {"jing": bool(args.jing), "schema": "TEI P5 4.12.0 tei_all.rng", "validator": f"lxml {ET.__version__} / libxml2 {ET.LIBXML_VERSION}"})
    print(f"[ok] {dict(by)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
