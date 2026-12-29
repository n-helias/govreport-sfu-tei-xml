# Запуск конвейера GovReport

Отдельная инструкция по запуску конвейера OCR → TEI → сущности → даты и события → authority. Поведение скриптов при структурной реорганизации не менялось: часть исторических файлов требует ручной настройки путей.

## 1. Подготовить среду

### Вариант A — локальный Python

Требуется Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install lxml natasha
```

Дальнейшие команды выполняются от корня репозитория. Зафиксируйте версии для отчёта о прогоне:

```bash
python3 --version
python3 -m pip show lxml natasha
```

### Вариант B — Google Colab

Если нужная версия опубликована в форке, в новом ноутбуке [Google Colab](https://colab.research.google.com/) выполните:

```python
!git clone https://github.com/n-helias/govreport-sfu-tei-xml.git
%cd govreport-sfu-tei-xml
!python -m pip install lxml natasha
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

Действующий генератор — `src/tei/build_sample_tei.py`; прежние версии сохранены в `src/tei/legacy/`.

```bash
python3 src/tei/build_sample_tei.py --manifest data/metadata/govreport_manifest_all.json --output-dir data/interim/tei --doc-index 0 --use-natasha
```

В ноутбуке Colab перед командой ставится `!`:

```python
!python src/tei/build_sample_tei.py --manifest data/metadata/govreport_manifest_all.json --output-dir data/interim/tei --doc-index 0 --use-natasha
```

Параметры:

- `--doc-index 0` — пример нулевого индекса записи манифеста; выберите индекс нужного отчёта;
- `--use-natasha` — NER Natasha с предусмотренным скриптом правиловым дополнением;
- `--output-dir data/interim/tei` — пробный результат, не перезаписывающий `data/processed/tei/automatic/`;
- без `--doc-index` обрабатываются все записи; `--limit N` ограничивает их количество.

## 4. Настроить последующие скрипты

Эти скрипты перенесены без изменения кода. Перед запуском замените в них абсолютные пути прежнего компьютера на пути внутри `data/interim/<год>/` или рабочей папки отчёта.

| Этап | Скрипт | Настраиваемые переменные |
|---|---|---|
| Выгрузка сущностей для классификации | `src/tei/extract_entity_types.py` | `working_directory`, `input_file`, `output_file` |
| Возврат `type` и `subtype` в XML | `src/tei/inject_entity_types.py` | `working_directory`, `input_xml`, `input_csv`, `output_xml` |
| Выгрузка дат и простановка `xml:id` | `src/tei/extract_dates.py` | `path`, `input_f`, `out_csv`, `out_xml` |
| Возврат `event_ref` в XML | `src/tei/inject_dates.py` | `xml_path`, `csv_path`, `output_path` |
| Извлечение сущностей из `standOff` | `src/entities/extract_entities.py` | `reports_dir`, `output_file` |
| Дедупликация мест и организаций | `src/entities/deduplicate_entities.py` | входной JSON в `main()`, `output_file` |
| Authority-файл | `src/entities/build_authority.py` | `file_1851`, `file_1828`, `output_json` |

Не запускайте скрипты с непроверенными прежними путями: они могут создать файл не в том каталоге или перезаписать существующий результат.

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

Вместе с результатом зафиксируйте:

- отчёт и `--doc-index`;
- полную команду и дату запуска;
- версии Python, `lxml`, `natasha` и использованной модели;
- входные и выходные пути;
- ручные CSV с классификацией сущностей и событий;
- предупреждения и список проверок, которые ещё нужно выполнить.

Пробные результаты остаются в `data/interim/`, итоговый отчёт задачи — в `results/reports/`, ход работ — в `docs/journal.md`. Коммит и push выполняются только по явному поручению пользователя.

![Пример прежней файловой структуры в Colab](images/colab_files.png)

Скриншот относится к прежнему пути `data/reports_txt/`; актуальный исходный каталог — `data/raw/reports_txt/`.
