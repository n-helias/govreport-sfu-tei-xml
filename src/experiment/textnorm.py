"""Нормализация OCR-текста для эксперимента NER с сохранением карты смещений.

Нормализованный текст N получается из исходного TXT так:
  1. маркер [[PAGE_BREAK:n]] заменяется пробелом (номер страницы запоминается);
  2. перенос «буква [пробелы] - [пробелы] перевод строки [пробелы] буква» склеивается: «Ени -\\nсейского» → «Енисейского»;
  3. любые последовательности пробельных символов сворачиваются в один пробел; края обрезаются.
Каждому символу N соответствует смещение символа исходного TXT (offsets[i]); текст при этом не исправляется.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

PAGE_RE = re.compile(r"\[\[PAGE_BREAK:(\d+)\]\]")
HYPHEN_RE = re.compile(r"(?<=\w)[ \t]*-[ \t]*\n\s*(?=\w)")


@dataclass
class Normalized:
    text: str            # нормализованный текст N
    offsets: list[int]   # offsets[i] — смещение в исходном TXT символа text[i]
    page_starts: list[tuple[int, int]]  # (смещение в TXT, номер страницы), страница 1 с 0

    def raw_span(self, start: int, end: int) -> tuple[int, int]:
        return self.offsets[start], self.offsets[end - 1] + 1

    def page_of_raw(self, raw_offset: int) -> int:
        page = 1
        for off, num in self.page_starts:
            if off <= raw_offset:
                page = num
        return page


def normalize(raw: str) -> Normalized:
    removed = [False] * len(raw)
    as_space = [False] * len(raw)
    pages = [(0, 1)]
    for m in PAGE_RE.finditer(raw):
        pages.append((m.start(), int(m.group(1))))
        for i in range(m.start(), m.end()):
            as_space[i] = True
    for m in HYPHEN_RE.finditer(raw):
        if any(as_space[m.start():m.end()]):
            continue
        for i in range(m.start(), m.end()):
            removed[i] = True
    chars: list[str] = []
    offsets: list[int] = []
    prev_space = True
    for i, ch in enumerate(raw):
        if removed[i]:
            continue
        if as_space[i] or ch.isspace():
            if not prev_space:
                chars.append(" ")
                offsets.append(i)
            prev_space = True
            continue
        chars.append(ch)
        offsets.append(i)
        prev_space = False
    while chars and chars[-1] == " ":
        chars.pop()
        offsets.pop()
    return Normalized("".join(chars), offsets, pages)


def find_word(text: str, surface: str) -> list[int]:
    """Все начала вхождений surface в text как целого слова (без букв/цифр по краям)."""
    pattern = re.compile(r"(?<![\w*])" + re.escape(surface) + r"(?![\w*])")
    return [m.start() for m in pattern.finditer(text)]
