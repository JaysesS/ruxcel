# 41. Сохранить тип и отсутствие cache Formula при записи

Type: task
Status: resolved
Blocked by: none

## What to build

Сериализовать переданный cache с его типом. У Formula без cache не должно появляться значение. Пересчёт остаётся за Excel.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Записать `Formula("=1")`, `Formula("=1", "")` и `Formula("=1", False)` в соседние ячейки новой книги. У всех в XML `<v>0</v>`, при чтении у всех `0.0`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить отсутствие, пустую и непустую строки, число, bool и ExcelError через XML и обычное чтение.
- [x] Проверить создание, изменение и повторное сохранение. Потоковый reader проверяет задача 36.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На сборке `33ae592` все 8 вариантов `test_write_preserves_formula_cache`
воспроизвели ошибку. Writer определял тип по тексту результата и подставлял
ноль при отсутствии cache или пустой строке. Патчер также подставлял ноль
для `formula="=2"`.

Оба пути записи теперь формируют атрибут `t` и элемент `v` по типу cache.
Без cache элемент `v` отсутствует. Для новой Workbook сохраняются исходные
атрибуты ячейки и разметка `f`, включая array metadata. Формулы не вычисляются.
Три прежние фикстуры теперь задают входной cache явно.

После пересборки wheel проверены ZIP, XML и обычное чтение при создании,
замене формул, повторном сохранении и открытии без правок. Покрыты также
строка `"001"`, пробелы, XML-символы и возврат каретки.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k '(formula or cache or shared_anchor or batch_writes_common_scalar_values or table_writes_all_totals_functions or table_preserves_distinct_xml_headers_and_totals or template_snapshots_batch_writes_and_styles) and not full_direct_style'` — 109 passed.
- `cargo test --offline --locked --manifest-path src/adapters/Cargo.toml --lib ooxml::` — 15 passed.
- `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check`, `ruff-check` и `mypy scripts/*.py` прошли.

Отдельный `test_worksheet_round_trips_full_direct_style_and_formula_cache`
падает до проверки cache на шрифте Calibri вместо Arial (задача 40).
Чтение пустого cache в потоке относится к задаче 36.

### После ревью `4847073`

Для пяти функций итогов Excel Table тест обнаружил фиктивный `<v>0</v>`.
Теперь автоматически созданный `SUBTOTAL` записывается без результата.
В отдельной проверке записали `Formula('="foo"', 'foo')` поверх итога A3.
При повторном сохранении `SUBTOTAL(109,[Sum])` больше не получает чужой
строковый cache. Соседний пользовательский `SUBTOTAL` с числовым cache
и метаданные динамической формулы сохранились. Правила записи в строку
итогов не менялись.

Восемь вариантов cache дополнительно проверены на живой новой и открытой
Workbook до и после `commit()`. Удалён неиспользуемый `formula_cache_absent`.
Отсутствие результата определяется отсутствием записи в `formula_caches`.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k '(formula or cache or shared_anchor or batch_writes or totals or template or table_sort or insert_rows or merge_and_clear) and not full_direct_style'` — 232 passed.
- `cargo test --manifest-path src/domain/Cargo.toml --lib --locked --offline -- operations:: table_sort:: template::` — 16 passed. Повторный запуск Rust-тестов `ooxml::` — 15 passed.
- Rustfmt изменённых файлов, `ruff-check` и `mypy scripts/*.py` прошли. Проверка форматирования всей application crate сообщает о прежнем расхождении в `src/application/workbook_service.rs`.
