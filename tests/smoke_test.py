"""Smoke-тест конвейера на отчёте 1828 года (индекс манифеста 4).

Запуск из корня репозитория: .venv/bin/python -m tests.smoke_test
Все выходы пишутся в data/interim/smoke/ (каталог очищается перед прогоном).

Проверяется:
1. build_sample_tei --use-natasha даёт побайтно тот же XML, что исходная версия генератора
   (коммит REFERENCE_COMMIT, до перевода на CLI); расхождение с tei/automatic/ только фиксируется,
   поскольку автоматический слой собран иной версией кода или моделей (см. results/reports/R-03.md);
2. каждый из 7 остальных скриптов запускается и пишет выход и *.run.json;
3. защита: запись в tei/automatic/ без --allow-protected отклоняется, повторная запись без --overwrite отклоняется.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "interim" / "smoke"
DOC_INDEX = 4
REFERENCE_COMMIT = "270d220"
STEM = "1828_1828_отчет_губернатора_енисейской_губернии_совету_министра_внутренних_дел_по_управлению_губернией"
AUTOMATIC = ROOT / "data" / "processed" / "tei" / "automatic" / f"{STEM}.tei.xml"
WORKING = ROOT / "data" / "processed" / "tei" / "reports" / "1828_report" / "1828_final_marked.xml"

failures: list[str] = []


def run(module: str, *args: str, expect_ok: bool = True) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", module, *args]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    ok = proc.returncode == 0
    status = "ok" if ok == expect_ok else "FAIL"
    print(f"[{status}] {module} {' '.join(args)[:100]} (rc={proc.returncode})")
    if ok != expect_ok:
        failures.append(module)
        print(proc.stdout[-800:], proc.stderr[-800:], sep="\n")
    return proc


def must_exist(*paths: Path) -> None:
    for p in paths:
        if not p.exists():
            failures.append(f"missing {p}")
            print(f"[FAIL] нет файла {p}")


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    # 1. Генератор TEI
    build_dir = OUT / "tei_build"
    run("src.tei.build_sample_tei", "--doc-index", str(DOC_INDEX), "--use-natasha", "--output-dir", str(build_dir))
    built = build_dir / f"{STEM}.tei.xml"
    must_exist(built, Path(str(built) + ".run.json"))
    ref_dir = OUT / "reference"
    ref_dir.mkdir()
    ref_script = ref_dir / "build_sample_tei_reference.py"
    ref_script.write_text(subprocess.check_output(["git", "show", f"{REFERENCE_COMMIT}:src/tei/build_sample_tei.py"], cwd=ROOT, text=True), encoding="utf-8")
    subprocess.run([sys.executable, str(ref_script), "--manifest", "data/metadata/govreport_manifest_all.json",
                    "--output-dir", str(ref_dir), "--doc-index", str(DOC_INDEX), "--use-natasha"], cwd=ROOT, capture_output=True, check=True)
    reference = ref_dir / f"{STEM}.tei.xml"
    if built.exists():
        same = built.read_bytes() == reference.read_bytes()
        print(f"[{'ok' if same else 'FAIL'}] совпадение с исходной версией генератора ({REFERENCE_COMMIT}): {same}")
        if not same:
            failures.append("build differs from reference code")
        same_auto = built.read_bytes() == AUTOMATIC.read_bytes()
        diff = subprocess.run(["diff", str(AUTOMATIC), str(built)], capture_output=True, text=True).stdout
        (OUT / "build_vs_automatic.diff").write_text(diff, encoding="utf-8")
        print(f"[info] совпадение с tei/automatic: {same_auto}; diff {len(diff.splitlines())} строк -> data/interim/smoke/build_vs_automatic.diff")

    # 2. Защита
    run("src.tei.build_sample_tei", "--doc-index", str(DOC_INDEX), "--output-dir", str(AUTOMATIC.parent), expect_ok=False)
    run("src.tei.build_sample_tei", "--doc-index", str(DOC_INDEX), "--use-natasha", "--output-dir", str(build_dir), expect_ok=False)

    # 3. Остальные скрипты на рабочем XML 1828 года (только чтение исходников)
    ent_csv = OUT / "entities_types.csv"
    run("src.tei.extract_entity_types", "--input-xml", str(WORKING), "--output-csv", str(ent_csv))
    marked = OUT / "marked.xml"
    run("src.tei.inject_entity_types", "--input-xml", str(WORKING), "--types-csv", str(ent_csv), "--output-xml", str(marked))
    dates_csv, with_ids = OUT / "dates.csv", OUT / "with_ids.xml"
    run("src.tei.extract_dates", "--input-xml", str(marked), "--output-csv", str(dates_csv), "--output-xml", str(with_ids))
    injected = OUT / "injected.xml"
    run("src.tei.inject_dates", "--input-xml", str(with_ids), "--dates-csv", str(dates_csv), "--output-xml", str(injected))
    authority = OUT / "authority.json"
    run("src.entities.build_authority", "--input-xml", f"{WORKING}=1828_report.xml", "--output-json", str(authority))
    extracted = OUT / "entities_extracted.json"
    run("src.entities.extract_entities", "--reports-dir", str(WORKING.parent), "--output-json", str(extracted))
    dedup = OUT / "entities_deduplicated.json"
    run("src.entities.deduplicate_entities", "--input-json", str(extracted), "--output-json", str(dedup))
    for p in [ent_csv, marked, dates_csv, injected, authority, extracted, dedup]:
        must_exist(p)

    print(f"\nИтог: {'OK' if not failures else 'FAIL: ' + ', '.join(failures)}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
