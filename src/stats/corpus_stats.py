"""Корпусная статистика для раздела Methods (только чтение).

    .venv/bin/python -m src.stats.corpus_stats --output-dir results/stats

Источники чисел:
  манифест — число отчётов, годы (первые 4 цифры title), page_count, text_type, source;
  TXT — число страниц по маркерам [[PAGE_BREAK:n]] (+1), пустые страницы, слова и знаки нормализованного текста
        (src/experiment/textnorm.py; слово — последовательность букв/цифр);
  tei/automatic — число элементов persName/placeName/orgName/date в body и их @subtype (метод разметки);
  рабочие XML (--events-xml) — число tei:event;
  authority JSON (--authority) — число записей persons/places/organizations.
Выход: reports.csv (по отчётам), automatic_entities.csv, summary.md, summary.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import lxml.etree as ET

from src.common.runio import REPO_ROOT, add_output_args, check_input, check_output, write_run_log
from src.experiment.textnorm import PAGE_RE, normalize

TEI = "{http://www.tei-c.org/ns/1.0}"
ENT = {"persName": "PER", "placeName": "LOC", "orgName": "ORG", "date": "DATE"}
WORD_RE = re.compile(r"\w+")


def main() -> int:
    parser = argparse.ArgumentParser(description="Корпусная статистика GovReport.")
    parser.add_argument("--manifest", default="data/metadata/govreport_manifest_all.json")
    parser.add_argument("--automatic-dir", default="data/processed/tei/automatic")
    parser.add_argument("--events-xml", nargs="*", default=["data/processed/tei/reports/1851_report/1851_final_injected.xml"])
    parser.add_argument("--authority", default="data/processed/entities/entities_authority_2026_03_06.json")
    parser.add_argument("--output-dir", default="results/stats")
    add_output_args(parser)
    args = parser.parse_args()

    manifest = check_input(Path(args.manifest))
    auto_dir = check_input(Path(args.automatic_dir))
    events = [check_input(Path(p)) for p in args.events_xml]
    authority = check_input(Path(args.authority)) if args.authority else None
    out = Path(args.output_dir)
    out_r, out_a = check_output(out / "reports.csv", args), check_output(out / "automatic_entities.csv", args)
    out_md, out_js = check_output(out / "summary.md", args), check_output(out / "summary.json", args)

    items = json.loads(manifest.read_text(encoding="utf-8"))
    rows, inputs = [], [manifest]
    ent_rows, ent_total, ent_method = [], Counter(), Counter()
    for idx, it in enumerate(items):
        txt = REPO_ROOT / it["text_path"]
        inputs.append(txt)
        raw = txt.read_text(encoding="utf-8")
        pages = re.split(PAGE_RE.pattern, raw)[::2]  # тексты страниц без номеров
        norm = normalize(raw).text
        year = int(re.match(r"\d{4}", it["title"]).group())
        row = {"doc_index": idx, "report_id": it["report_id"], "year": year, "text_type": it["text_type"], "source": it["source"],
               "page_count_manifest": it["page_count"], "pages_txt": len(PAGE_RE.findall(raw)) + 1,
               "empty_pages_txt": sum(1 for p in pages if not p.strip()), "words": len(WORD_RE.findall(norm)), "chars": len(norm)}
        xml = auto_dir / (Path(it["text_path"]).stem + ".tei.xml")
        if xml.exists():
            inputs.append(xml)
            body = ET.parse(str(xml)).getroot().find(f"{TEI}text/{TEI}body")
            c = Counter()
            for el in body.iter():
                if isinstance(el.tag, str) and ET.QName(el).localname in ENT:
                    t = ENT[ET.QName(el).localname]
                    c[t] += 1
                    ent_method[(t, el.get("subtype", ""))] += 1
            for t in ENT.values():
                row[f"auto_{t}"] = c[t]
                ent_total[t] += c[t]
        rows.append(row)

    with open(out_r, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(out_a, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["type", "subtype", "count"])
        for (t, st), n in sorted(ent_method.items()):
            w.writerow([t, st, n])

    n_events = {}
    for p in events:
        inputs.append(p)
        n_events[str(p.resolve().relative_to(REPO_ROOT))] = len(ET.parse(str(p)).getroot().findall(f".//{TEI}event"))
    auth = {}
    if authority:
        inputs.append(authority)
        a = json.loads(authority.read_text(encoding="utf-8"))
        auth = {k: len(a.get(k, [])) for k in ("persons", "places", "organizations")}

    years = [r["year"] for r in rows]
    s = {
        "reports": len(rows), "year_min": min(years), "year_max": max(years), "distinct_years": len(set(years)),
        "pages_manifest_total": sum(r["page_count_manifest"] for r in rows),
        "pages_txt_total": sum(r["pages_txt"] for r in rows),
        "pages_mismatch_reports": sum(r["page_count_manifest"] != r["pages_txt"] for r in rows),
        "empty_pages_txt_total": sum(r["empty_pages_txt"] for r in rows),
        "words_total": sum(r["words"] for r in rows), "chars_total": sum(r["chars"] for r in rows),
        "text_type": dict(Counter(r["text_type"] for r in rows)), "source": dict(Counter(r["source"] for r in rows)),
        "auto_entities": dict(ent_total), "events": n_events, "authority": auth,
    }
    out_js.write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = ["# Корпусная статистика GovReport", "", "Сформировано `src/stats/corpus_stats.py`; команда и sha256 входов — `reports.csv.run.json`.", "",
          "| Показатель | Значение |", "|---|---|",
          f"| Отчётов в манифесте | {s['reports']} |", f"| Годы | {s['year_min']}–{s['year_max']} ({s['distinct_years']} разных) |",
          f"| Страниц по манифесту (page_count) | {s['pages_manifest_total']} |", f"| Страниц в TXT (маркеры) | {s['pages_txt_total']} |",
          f"| Отчётов с расхождением page_count и TXT | {s['pages_mismatch_reports']} |", f"| Пустых страниц в TXT | {s['empty_pages_txt_total']} |",
          f"| Слов (нормализованный TXT) | {s['words_total']} |", f"| Знаков (нормализованный TXT) | {s['chars_total']} |"]
    md += [f"| Тип текста: {k} | {v} |" for k, v in sorted(s["text_type"].items())]
    md += [f"| Источник: {k} | {v} |" for k, v in sorted(s["source"].items())]
    md += [f"| Автоматический TEI, {t} | {n} |" for t, n in s["auto_entities"].items()]
    md += [f"| Событий (tei:event) в `{k}` | {v} |" for k, v in n_events.items()]
    md += [f"| Authority: {k} | {v} |" for k, v in auth.items()]
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    write_run_log([out_r, out_a, out_md, out_js], inputs)
    print(out_md.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
