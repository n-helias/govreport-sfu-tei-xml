"""Счётчик объёма рукописи по правилам журнала (задача 4.1). Только чтение.

    .venv/bin/python -m src.manuscript.count_volume manuscript/article_ru.md [manuscript/references.md ...] \\
        --output results/volume/volume.md

Правила (docs/journal/sfu-author-guidelines-2024.txt): статья — 20 000–35 000 знаков с пробелами,
«включая все элементы»; аннотация — 900–1000 знаков с пробелами (русская и английская отдельно).

Как считается (аналог «знаков с пробелами» в Word):
  - Markdown переводится в видимый текст: убираются маркеры заголовков, списков, цитат, выделения,
    `код`, ссылки [текст](url) → текст, изображения ![подпись](путь) → подпись, HTML-комментарии <!-- -->;
  - считаются все символы видимого текста, включая пробелы; переводы строк не считаются;
  - строки таблиц Markdown считаются по тексту ячеек (разделители | и строка --- не считаются).
Разделы — заголовки Markdown. Аннотации — разделы, чей заголовок совпадает с --abstract-heading
(по умолчанию «Аннотация» и «Abstract»). Разделы, совпадающие с --exclude-heading, не считаются
(по умолчанию — служебная таблица пробелов в references.md).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from src.common.runio import add_output_args, check_input, check_output, write_run_log

ARTICLE_MIN, ARTICLE_MAX = 20_000, 35_000
ABSTRACT_MIN, ABSTRACT_MAX = 900, 1_000


def visible(line: str) -> str:
    s = line.rstrip("\n")
    if re.fullmatch(r"\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*", s) or re.fullmatch(r"\s*(-{3,}|\*{3,}|_{3,})\s*", s):
        return ""
    s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s)
    s = re.sub(r"^\s*>\s?", "", s)
    s = re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", s)
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", s)
    if s.strip().startswith("|"):
        cells = [c.strip() for c in s.strip().strip("|").split("|")]
        s = " ".join(c for c in cells if c)
    return s.strip()


def sections(text: str) -> list[tuple[str, int]]:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    out, title, count = [], "(до первого заголовка)", 0
    for line in text.splitlines():
        m = re.match(r"^\s{0,3}#{1,6}\s+(.*)", line)
        if m:
            out.append((title, count))
            title, count = m.group(1).strip(), 0
        count += len(visible(line))
    out.append((title, count))
    return [(t, c) for t, c in out if c or t != "(до первого заголовка)"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Объём рукописи в знаках с пробелами.")
    parser.add_argument("files", nargs="+", help="Markdown-файлы, входящие в статью (текст, References и т. п.).")
    parser.add_argument("--abstract-heading", default=r"^(Аннотация|Abstract)\b", help="Регулярное выражение заголовка аннотации.")
    parser.add_argument("--exclude-heading", default=r"^Пробелы и статус проверки", help="Регулярное выражение заголовков, которые не считаются.")
    parser.add_argument("--output", default="results/volume/volume.md")
    add_output_args(parser)
    args = parser.parse_args()

    files = [check_input(f) for f in args.files]
    out = check_output(Path(args.output), args)
    abs_re, exc_re = re.compile(args.abstract_heading, re.I), re.compile(args.exclude_heading, re.I)

    rows, total, abstracts = [], 0, []
    for f in files:
        for title, n in sections(f.read_text(encoding="utf-8")):
            excluded = bool(exc_re.search(title))
            rows.append((f.as_posix(), title, n, excluded))
            if not excluded:
                total += n
                if abs_re.search(title):
                    abstracts.append((title, n))

    ok = lambda n, lo, hi: "в норме" if lo <= n <= hi else ("меньше нормы" if n < lo else "больше нормы")  # noqa: E731
    lines = ["# Объём рукописи", "", "Сформировано `src/manuscript/count_volume.py`; команда и sha256 — `volume.md.run.json`.", "",
             f"Всего (знаков с пробелами): **{total}** — {ok(total, ARTICLE_MIN, ARTICLE_MAX)} ({ARTICLE_MIN}–{ARTICLE_MAX}).", ""]
    if abstracts:
        lines += [f"- {t}: {n} — {ok(n, ABSTRACT_MIN, ABSTRACT_MAX)} ({ABSTRACT_MIN}–{ABSTRACT_MAX})" for t, n in abstracts] + [""]
    else:
        lines += ["Разделы аннотаций не найдены.", ""]
    lines += ["| Файл | Раздел | Знаков | Учтён |", "|---|---|---|---|"]
    lines += [f"| `{f}` | {t.replace('|', '/')} | {n} | {'нет' if e else 'да'} |" for f, t, n, e in rows]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_run_log([out], files, {"abstract_heading": args.abstract_heading, "exclude_heading": args.exclude_heading})
    summary_end = lines.index("| Файл | Раздел | Знаков | Учтён |")
    print("\n".join(x for x in lines[4:summary_end] if x))
    return 0


if __name__ == "__main__":
    sys.exit(main())
