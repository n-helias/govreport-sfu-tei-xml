# Валидация по TEI P5 (tei_all.rng)

Сформировано `src/checks/validate_tei.py`; схема, команда и sha256 — `validation.csv.run.json`. Проверена только грамматика RELAX NG (libxml2), без Schematron.

| Слой | Статус | Файлов |
|---|---|---|
| automatic | invalid | 1 |
| automatic | valid | 32 |
| reports | invalid | 15 |
| reports | not_wellformed | 3 |
| reports | valid | 2 |

## Частые сообщения об ошибках

| Сообщение | Раз |
|---|---|
| Invalid attribute type for element placeName | 370 |
| Invalid attribute subtype for element placeName | 256 |
| Invalid attribute type for element orgName | 101 |
| Invalid attribute subtype for element orgName | 35 |
| Invalid attribute subtype for element persName | 27 |
| Did not expect element place there | 24 |
| Did not expect element org there | 24 |
| Did not expect element person there | 12 |
| Expecting element desc, got place | 12 |
| Element listPlace has extra content: place | 12 |
| Expecting element desc, got org | 12 |
| Element listOrg has extra content: org | 12 |
| Invalid attribute type for element persName | 11 |
| Did not expect element ref there | 9 |
| Expecting element desc, got person | 8 |
