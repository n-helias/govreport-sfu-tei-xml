"""Минимальные повторяемые проверки корпуса GovReport (задача 0.4).

Запуск из корня репозитория:
    .venv/bin/python -m src.checks.check_corpus --output-dir data/interim/checks

Проверки (только чтение, данные не изменяются):
  M1  манифест: обязательные поля по data/metadata/SCHEMA.md, уникальность report_id;
  M2  манифест: файл text_path существует;
  X1  каждый XML в --xml-root читается как well-formed (это НЕ валидация TEI P5);
  X2  уникальность xml:id внутри документа;
  X3  ref/corresp вида "#id" разрешаются в xml:id того же документа;
  X4  локальные @target (не http, не #) разрешаются в существующий файл относительно XML;
  C1  каждый CSV, на который ссылается XML, читается в UTF-8 и не пуст.

Выход: checks.json (все находки), summary.md (сводка по проверкам и файлам), checks.json.run.json.
По умолчанию код возврата 0; с --strict — 1 при любых ошибках.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import lxml.etree as ET

from src.common.runio import REPO_ROOT, add_output_args, check_input, check_output, write_run_log

XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
REQUIRED = ["report_id", "title", "page_count", "text_type", "source", "imprint", "report_url", "pdf_url", "text_path"]
REF_ATTRS = ["ref", "corresp"]


def rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def check_manifest(path: Path, findings: list) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = Counter(item.get("report_id") for item in data)
    for i, item in enumerate(data):
        for field in REQUIRED:
            if item.get(field) in (None, ""):
                findings.append({"check": "M1", "file": rel(path), "item": i, "detail": f"пустое поле {field}"})
        if ids[item.get("report_id")] > 1:
            findings.append({"check": "M1", "file": rel(path), "item": i, "detail": f"повтор report_id {item.get('report_id')}"})
        tp = item.get("text_path")
        if tp and not (REPO_ROOT / tp).is_file():
            findings.append({"check": "M2", "file": rel(path), "item": i, "detail": f"нет файла {tp}"})
    return len(data)


def check_csv(path: Path, findings: list, xml_file: str, seen: set) -> None:
    if path in seen:
        return
    seen.add(path)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            rows = list(csv.reader(f, delimiter=";" if ";" in sample else ","))
        if not rows:
            findings.append({"check": "C1", "file": rel(path), "detail": f"пустой CSV (ссылка из {xml_file})"})
    except UnicodeDecodeError as e:
        findings.append({"check": "C1", "file": rel(path), "detail": f"не UTF-8: {e.reason}"})
    except csv.Error as e:
        findings.append({"check": "C1", "file": rel(path), "detail": f"ошибка CSV: {e}"})


def check_xml(path: Path, findings: list, stats: Counter, csv_seen: set) -> None:
    f = rel(path)
    try:
        root = ET.parse(str(path), ET.XMLParser(huge_tree=True)).getroot()
    except ET.XMLSyntaxError as e:
        findings.append({"check": "X1", "file": f, "detail": str(e)})
        return
    stats["xml_ok"] += 1
    ids = Counter(el.get(XML_ID) for el in root.iter() if isinstance(el.tag, str) and el.get(XML_ID))
    for value, n in ids.items():
        if n > 1:
            findings.append({"check": "X2", "file": f, "detail": f"xml:id «{value}» встречается {n} раз"})
    unresolved = Counter()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for attr in REF_ATTRS:
            for token in (el.get(attr) or "").split():
                if token.startswith("#"):
                    stats["local_refs"] += 1
                    if token[1:] not in ids:
                        unresolved[(attr, token)] += 1
                elif token:
                    stats["nonlocal_refs"] += 1
        target = el.get("target")
        if target and not target.startswith(("http://", "https://", "#")):
            stats["local_targets"] += 1
            tpath = (path.parent / target).resolve()
            if not tpath.is_file():
                findings.append({"check": "X4", "file": f, "detail": f"@target не найден: {target}"})
            elif tpath.suffix.lower() == ".csv":
                check_csv(tpath, findings, f, csv_seen)
    for (attr, token), n in unresolved.items():
        findings.append({"check": "X3", "file": f, "detail": f"@{attr}={token} не разрешается ({n} раз)"})


def main() -> int:
    parser = argparse.ArgumentParser(description="Минимальные проверки манифеста, XML, xml:id, ссылок и CSV.")
    parser.add_argument("--manifest", default="data/metadata/govreport_manifest_all.json")
    parser.add_argument("--xml-root", nargs="+", default=["data/processed/tei/automatic", "data/processed/tei/reports"])
    parser.add_argument("--output-dir", default="data/interim/checks")
    parser.add_argument("--strict", action="store_true", help="Код возврата 1 при любых находках.")
    add_output_args(parser)
    args = parser.parse_args()

    manifest = check_input(Path(args.manifest))
    out_dir = Path(args.output_dir)
    out_json = check_output(out_dir / "checks.json", args)
    out_md = check_output(out_dir / "summary.md", args)

    findings: list = []
    stats: Counter = Counter()
    stats["manifest_records"] = check_manifest(manifest, findings)
    xml_files = sorted(p for root in args.xml_root for p in check_input(Path(root)).rglob("*.xml"))
    stats["xml_files"] = len(xml_files)
    csv_seen: set = set()
    for p in xml_files:
        check_xml(p, findings, stats, csv_seen)
    stats["csv_checked"] = len(csv_seen)

    by_check = Counter(x["check"] for x in findings)
    by_file = defaultdict(Counter)
    for x in findings:
        by_file[x["file"]][x["check"]] += 1

    out_json.write_text(json.dumps({"stats": stats, "by_check": by_check, "findings": findings}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    codes = ["M1", "M2", "X1", "X2", "X3", "X4", "C1"]
    lines = ["# Минимальные проверки корпуса", "", "Сформировано `src/checks/check_corpus.py`; команда и версии — `checks.json.run.json`. Well-formedness не является валидацией TEI P5.", "",
             "| Показатель | Значение |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in stats.items()]
    lines += ["", "| Проверка | Находок |", "|---|---|"] + [f"| {c} | {by_check.get(c, 0)} |" for c in codes]
    lines += ["", "| Файл | " + " | ".join(codes) + " |", "|---|" + "---|" * len(codes)]
    lines += [f"| `{f}` | " + " | ".join(str(c.get(k, 0)) for k in codes) + " |" for f, c in sorted(by_file.items())]
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_run_log([out_json, out_md], [manifest, *xml_files], {"xml_root": args.xml_root})
    print(f"[ok] находок: {len(findings)} {dict(by_check)}")
    return 1 if args.strict and findings else 0


if __name__ == "__main__":
    sys.exit(main())
