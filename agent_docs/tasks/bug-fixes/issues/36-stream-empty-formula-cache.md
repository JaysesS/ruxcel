# 36. Потоковое чтение теряет пустой строковый cache Formula

Type: task
Status: resolved
Blocked by: none

## What to build

Пользователь streaming отличает пустой строковый результат Formula от
отсутствующего cache теми же признаками, что и при обычном чтении.

## Воспроизведение

Сохранить соседние Formula с отсутствующим cache и с `cached_value=""`.
Убедиться в XML, что один cache отсутствует, а другой представлен явным
пустым строковым результатом. Открыть через `open_read_bytes` и `scan_batches`.

По коду `6dfa5e9` потоковый reader считает cache присутствующим только для
непустого текста. Проверить, различает ли `BatchCell.has_cached_value` эти
случаи. Начать с независимого fixture, чтобы исключить влияние writer.

## Acceptance criteria

- [x] `has_cached_value` ложно для отсутствующего результата и истинно для
  пустой строки, нуля и false. Прочитанный пустой cache равен `""`, запрос
  отсутствующего cache даёт `TypeError` согласно stub.
- [x] Сверить path и bytes, оба режима metadata, shared formulas и обычные
  Formula. Сохранить строковое представление `BatchCell.cached_value`.
  Пересчёт и изменение публичной формы API вне задачи.

## Comments

## Answer

На `c519b2f` независимый XML листа воспроизвёл ошибку во всех четырёх
сочетаниях path/bytes и metadata. Обычное чтение возвращало `""`, а
`scan_batches` отбрасывал cache при нулевой длине текста. Теперь
`XmlCell.value` хранит `Option<String>`. И `<v/>`, и `<v></v>` дают
пустую строку, как при обычном чтении, в том числе без атрибута `t`.
Отсутствие `v` даёт `has_cached_value=False` и `TypeError` при обращении
к `BatchCell.cached_value`. Для нуля и false сохранена строка `"0"`.

После пересборки wheel на CPython 3.14 прошли 4 варианта регрессии с
обычными и shared Formula, всего 55 проверок по команде
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'scan_batches or shared_formula or formula_cache or formula_preserves_cached_value_states'`.
Отдельно проверены ZIP/XML и чтение после `commit()` и `to_bytes()` у
новой и редактируемой Workbook с соседними Formula без cache и с пустой
строкой, нулём, false и текстом. Прошли Rust-тест
`reads_formula_caches_without_python`, fmt адаптера, корневой Clippy,
Ruff и mypy для scripts. При прямой проверке исключённого из mypy
`workbook.py` остались те же 10 ошибок, что на `c519b2f`. Отдельный
Clippy адаптера с `-D warnings` сообщает о четырёх прежних замечаниях
в неизменённом `src/adapters/ooxml.rs` (2205, 2530, 2586, 2931).
