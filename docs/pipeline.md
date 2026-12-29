# Запуск конвейера GovReport

Отдельная инструкция по запуску конвейера OCR → TEI → сущности → даты и события → authority. С задачи 0.3 (`results/reports/R-03.md`) все 8 скриптов принимают пути аргументами командной строки и запускаются как модули из корня репозитория: `python -m src.<пакет>.<скрипт>`.

## 1. Подготовить среду

### Вариант A — локальный Python

Требуется Python 3.11: Natasha 1.6.0 зависит от pymorphy2 0.9.1, которому нужен `pkg_resources` (`setuptools<81`); на Python 3.15 и без `setuptools` словари не загружаются. Версии закреплены в `requirements.txt`.

```bash
uv venv -p 3.11 .venv            # или python3.11 -m venv .venv
uv pip install -p .venv/bin/python -r requirements.txt
.venv/bin/python -m tests.smoke_test
```

Smoke-тест пишет только в `data/interim/smoke/` и проверяет, что генератор даёт тот же XML, что исходная версия кода, а остальные скрипты запускаются и создают журналы прогона.

### Вариант B — Google Colab

Если нужная версия опубликована в форке, в новом ноутбуке [Google Colab](https://colab.research.google.com/) выполните:

```python
!git clone https://github.com/n-helias/govreport-sfu-tei-xml.git
%cd govreport-sfu-tei-xml
!python -m pip install -r requirements.txt
```

Если версия находится только локально, загрузите её в Colab или подключите Google Drive и перейдите в корень проекта. Коммит и push для запуска не требуются. После отключения Colab не сохранённые файлы исчезают, поэтому результаты нужно скачать или перенести на Drive.

## 2. Проверить входные файлы

Из корня репозитория:

```python
import json
from pathlib import Path

manifest = json.loads(Path("data/metadata/govreport_manifest_all.json").read_text(encoding="utf-8"))
missing = [item["text_path"] for item in manifest if not Path(item["text_path"]).is_file()]
assert not missing, missing
print(f"Записей: {len(manifest)}; отсутствующих TXT: {len(missing)}")
```

Исходные OCR-тексты находятся в `data/raw/reports_txt/`. Не изменяйте их и не меняйте порядок записей манифеста: `--doc-index` генератора зависит от этого порядка.

## 3. Запустить базовый генератор TEI

```bash
.venv/bin/python -m src.tei.build_sample_tei --doc-index 4 --use-natasha --output-dir data/interim/tei_build
```

Параметры:

- `--manifest` — по умолчанию `data/metadata/govreport_manifest_all.json`;
- `--doc-index N` — индекс записи манифеста с 0 (4 — отчёт 1828 года); без него обрабатываются все записи; `--limit N` ограничивает их количество;
- `--use-natasha` — NER Natasha с правиловым дополнением; если Natasha не загружается, скрипт завершается ошибкой, а не переходит молча на одни правила;
- `--output-dir` — по умолчанию `data/interim/tei_build`.

## 4. Последующие скрипты

| Этап | Команда | Аргументы |
|---|---|---|
| Выгрузка сущностей для классификации | `python -m src.tei.extract_entity_types` | `--input-xml`, `--output-csv` |
| Возврат `type` и `subtype` в XML | `python -m src.tei.inject_entity_types` | `--input-xml`, `--types-csv`, `--output-xml` |
| Выгрузка дат и простановка `xml:id` | `python -m src.tei.extract_dates` | `--input-xml`, `--output-csv`, `--output-xml` |
| Возврат `event_ref` в XML | `python -m src.tei.inject_dates` | `--input-xml`, `--dates-csv`, `--output-xml` |
| Извлечение сущностей из `standOff` | `python -m src.entities.extract_entities` | `--reports-dir`, `--output-json` |
| Дедупликация мест и организаций | `python -m src.entities.deduplicate_entities` | `--input-json`, `--output-json` |
| Authority-файл | `python -m src.entities.build_authority` | `--input-xml ПУТЬ[=ИМЯ] ...`, `--output-json` |

Общие правила всех скриптов (`src/common/runio.py`):

- запись в `data/raw/`, `data/processed/tei/automatic/` и `data/processed/tei/reports/` отклоняется без флага `--allow-protected`;
- существующий выходной файл не перезаписывается без `--overwrite`;
- рядом с первым выходом создаётся `<выход>.run.json`: команда, дата, коммит и признак незакоммиченных изменений, версии Python, `natasha`, `lxml`, параметры, пути и sha256 входов и выходов.

## 5. Порядок ручной доработки отчёта

Для нового отчёта сначала создайте рабочую папку в `data/interim/<год>/`. Историческая структура уже доработанных отчётов выглядит так:

```text
data/processed/tei/reports/<год>_report/
  <рабочие TEI и CSV>
  tables/                 восстановленные таблицы
  sub/                    промежуточные XML, CSV и журналы
```

Этапы:

1. Получите базовый TEI генератором.
2. Восстановите таблицы в CSV и выборочно сверьте структуру и числа с PDF. Добавьте в TEI относительные ссылки `tables/<имя>.csv` и проверьте их от расположения XML.
3. Выгрузите сущности `extract_entity_types.py`, вручную заполните `Type` и `Subtype` в CSV и верните их `inject_entity_types.py`.
4. Выгрузите даты `extract_dates.py`, заполните `event_ref` по контексту, подготовьте `listEvent` и верните ссылки `inject_dates.py`.
5. При необходимости соберите производные сущности и authority-файл скриптами `src/entities/`. Не объединяйте персоны только по совпадению имени.

Перенос новой версии в `data/processed/tei/reports/` выполняется только после проверок из `WORKFLOW.md`; имя `final` само по себе такой проверкой не является.

## 6. Сохранить прогон

Команда, дата, версии и контрольные суммы сохраняются автоматически в `*.run.json`. Вручную рядом с результатом нужно сохранить только ручные CSV с классификацией сущностей и событий, а также предупреждения и список ещё не выполненных проверок.

Пробные результаты остаются в `data/interim/`, итоговый отчёт задачи — в `results/reports/`, ход работ — в `docs/journal.md`. Коммит и push выполняются только по явному поручению пользователя.

![Пример прежней файловой структуры в Colab](images/colab_files.png)

Скриншот относится к прежнему пути `data/reports_txt/`; актуальный исходный каталог — `data/raw/reports_txt/`.
