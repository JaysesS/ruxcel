# 30. insert_rows меняет имена столбцов и отвергает внутренние ссылки

Type: task
Status: claimed
Blocked by: none

## What to build

После вставки строк Formula ссылается на сдвинутые ячейки. Имена колонок
Excel Table и строковые литералы остаются неизменными.

## Воспроизведение

На `6dfa5e9` проверен сдвиг ссылок в domain через rustc 1.88.0.
Вставлялась одна строка перед строкой 2, внутренний индекс 1.
Публичный сценарий для закрепления — `Workbook.commit()` и `insert_rows(2)`.
Для ссылки на Table расположить её вне места вставки.

| Formula | Лист вставки | Получено в domain | Ожидается |
| --- | --- | --- | --- |
| `=SUM(Items[Q2])` | Лист с формулой | `=SUM(Items[Q3])` | Сохранить имя Q2 |
| `=SUM(Items[Amount])+Data!A2` | Data | Ошибка внешней ссылки | `=SUM(Items[Amount])+Data!A3` |
| `='Лист'!A2` | Лист | Ошибка non-ASCII | `='Лист'!A3` |
| `=Data!A1048576` | Data | `=Data!A1048577` | Не выдавать адрес вне листа |
| `=Data!$A$2:$B4` | Data | `=Data!$A$3:$B5` | Контроль уже проходит |

## Acceptance criteria

- [x] Различать A1, quoted sheet names, строки и structured references по
  [контракту](../../excel-engine/spec.md#implementation-decisions). Сохранить
  атомарный отказ для внешних книг, 3D и неподдержанного синтаксиса по
  [ADR-0004](../../../adr/0004-formula-aware-row-insertion.md).
- [x] Проверить границу 1 048 576 при пустой последней строке, исключить
  некорректный адрес до изменения Workbook. Предпочтителен `ValueError`
  согласно общему правилу проверки границ.
- [x] Добавить регрессии domain и Python через создание, вставку и повторное
  открытие. Сохранность исходной формулы в другом part проверяет задача 31.

## Comments

## Answer

На установленной сборке воспроизведены четыре ошибки из таблицы. Контрольный
диапазон с mixed references сдвигался правильно. Причины — поиск A1 внутри
скобок, проверки всей строки формулы и отсутствие проверки границы после сдвига.

`src/domain/formulas.rs` разбирает квалификатор листа и обе границы A1,
пропускает строки и structured references. Выход за последнюю строку, внешние
и 3D-ссылки, INDIRECT, spill и абсолютный R1C1 вызывают отказ до изменения
Workbook. Ошибка прямого `insert_rows` указывает лист и строку вставки.
В Python проверены состояние после отказа, bytes round-trip и XML формул.
Сохранение исходной формулы в другом part открытой книги остаётся в задаче 31.

- `bash target/ruxcel-rebuild.sh`, затем
  `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'insert_rows or shared_formula or add_table'` — 32 passed.
- `cargo test --locked --offline --manifest-path src/domain/Cargo.toml formulas::tests` — 5 passed.
- Форматирование Rust, корневой `cargo clippy --locked --offline --all-targets -- -D warnings`
  и `uv run mypy scripts/*.py` прошли. Отдельный Clippy для domain по-прежнему
  отмечает `type_complexity` в `operations.rs:131`. Прямой запуск mypy для
  исключённого из конфигурации `workbook.py` показал те же 10 ошибок, что и до правок.
