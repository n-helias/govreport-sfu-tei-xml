"""Оформление References по правилам «Журнала СФУ. Гуманитарные науки» (задача 4.2).

    .venv/bin/python -m src.biblio.format_references --input literature/references.csv --output manuscript/references.md

Правила (docs/journal/sfu-author-guidelines-2024.txt, разделы 5–6):
  - только латиница; русскоязычные позиции — транслитерация по таблице журнала (вариант LC) + перевод в [ ];
  - структура статьи: Авторы. Заглавие [Перевод]. In: *Журнал* [Перевод журнала], год, том (номер), страницы. DOI: ...;
  - книга: Авторы. *Заглавие [Перевод]*. Город, Издательство, год. N p.;
  - алфавитный порядок, без нумерации.
Скрипт не дополняет данные: пустые поля пропускаются, а записи с пробелами перечисляются в отдельном
разделе отчёта (--gaps), вместе с полями verified_by и note из CSV.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from src.common.runio import add_output_args, check_input, check_output, write_run_log

# Таблица транслитерации из правил журнала (раздел 6.1); Ъ → ", Ь → '.
LC = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "i",
      "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
      "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": '"', "ы": "y", "ь": "'", "э": "e", "ю": "iu", "я": "ia"}

# Города — в принятой английской форме (как «Moscow» в образце правил), а не транслитерацией.
CITIES = {"Красноярск": "Krasnoyarsk", "Санкт-Петербург": "Saint Petersburg", "Москва": "Moscow"}


def translit(s: str) -> str:
    out = []
    for ch in s:
        low = ch.lower()
        if low in LC:
            t = LC[low]
            out.append(t.capitalize() if ch.isupper() and t not in ('"', "'") else t)
        else:
            out.append(ch)
    return "".join(out).replace("—", "-").replace("–", "-")


def lat(s: str, lang: str) -> str:
    return translit(s) if lang == "ru" else s


def vol_issue(r: dict) -> str:
    v, i = r["volume"], r["issue"]
    return f"{v} ({i})" if v and i else (v or i)


def fmt(r: dict) -> str:
    ru = r["lang"] == "ru"
    authors = lat(r["authors"], r["lang"])
    title = lat(r["title"], r["lang"])
    if ru and r["title_en"]:
        title = f"{title} [{r['title_en']}]"
    head = f"{authors} " if authors else ""
    tail = []
    if r["doi"]:
        tail.append(f"DOI: {r['doi']}")
    if r["edn"]:
        tail.append(f"EDN: {r['edn']}")
    end = (" " + ". ".join(tail) + ".") if tail else ""

    if r["kind"] == "book":
        city = CITIES.get(r["city"], lat(r["city"], r["lang"]))
        pub = lat(r["publisher"], r["lang"])
        place = ", ".join(x for x in (city, pub, r["year"]) if x)
        pages = f" {r['total_pages']} p." if r["total_pages"] else ""
        return f"{head}*{title}*. {place}.{pages}{end}".replace("..", ".")
    if r["kind"] == "web":
        ver = f" {r['year']}." if r["year"] else ""
        return f"{head.rstrip()}. {title}.{ver} Available at: {r['url']}".replace("..", ".")

    if r["container_latin"]:
        cont = f"*{r['container_latin']}*"
    else:
        cont = f"*{lat(r['container'], r['lang'])}*"
        if ru and r["container_en"]:
            cont += f" [{r['container_en']}]"
    if r["kind"] == "conference":
        bits = [x for x in (r["city"], r["year"], vol_issue(r), r["pages"]) if x]
        return f"{head}{title}. In: {cont}. {', '.join(bits)}.{end}"
    bits = [x for x in (r["year"], vol_issue(r), r["pages"]) if x]
    return f"{head}{title}. In: {cont}, {', '.join(bits)}.{end}"


def gaps(r: dict) -> list[str]:
    need = {"article": ["authors", "title", "year", "pages"], "conference": ["authors", "title", "year"],
            "book": ["title", "city", "publisher", "year", "total_pages"], "web": ["authors", "title", "url"]}[r["kind"]]
    g = [f for f in need if not r[f]]
    if r["kind"] == "article" and not (r["container"] or r["container_latin"]):
        g.append("container")
    if r["lang"] == "ru" and not r["title_en"]:
        g.append("title_en")
    if r["lang"] == "ru" and r["kind"] == "article" and not r["container_latin"] and not r["container_en"]:
        g.append("container_en")
    if r["kind"] in ("article", "conference") and not (r["doi"] or r["edn"]):
        g.append("doi/edn")
    return g


def main() -> int:
    parser = argparse.ArgumentParser(description="Оформить References по правилам журнала.")
    parser.add_argument("--input", default="literature/references.csv")
    parser.add_argument("--output", default="manuscript/references.md")
    add_output_args(parser)
    args = parser.parse_args()
    inp = check_input(args.input)
    out = check_output(Path(args.output), args)

    with open(inp, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    entries = sorted(((fmt(r), r) for r in rows), key=lambda x: x[0].lstrip("*").casefold())
    lines = ["# References", "",
             "Сформировано `src/biblio/format_references.py` из `literature/references.csv`; не редактировать вручную.", ""]
    lines += [e for e, _ in entries]
    lines += ["", "## Пробелы и статус проверки (в статью не входит)", "",
              "Английские заглавия с пометкой `author` переведены автором черновика, а не взяты из официального источника.", "",
              "| key | Не хватает | EN-заглавие | Проверено по | Примечание |", "|---|---|---|---|---|"]
    for _, r in sorted(entries, key=lambda x: x[1]["key"]):
        lines.append(f"| {r['key']} | {', '.join(gaps(r)) or '—'} | {r['title_en_src'] or '—'} | {r['verified_by']} | {r['note'] or ''} |")
    body = lines[4:4 + len(entries)]
    out.write_text("\n".join(lines[:4]) + "\n" + "\n\n".join(body) + "\n" + "\n".join(lines[4 + len(entries):]) + "\n", encoding="utf-8")
    write_run_log([out], [inp], {"entries": len(entries)})
    print(f"[ok] {len(entries)} записей")
    return 0


if __name__ == "__main__":
    sys.exit(main())
