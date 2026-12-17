# 34. save и to_bytes возвращают RuntimeError вместо ошибок контракта

Type: task
Status: resolved
Blocked by: none

## What to build

По типу исключения и тексту операции пользователь различает неверный ввод
и сбой сохранения. Ошибка записи сохраняет старую целевую книгу.

## Воспроизведение

Сохранить Workbook с одним листом в несуществующий родительский каталог.
Ожидается `OSError` с контекстом `save`. На `6dfa5e9` оба метода преобразуют
ошибки в `RuntimeError`. Docstrings повторяют это расхождение с
[публичным контрактом](../../excel-engine/spec.md#implementation-decisions).
Сначала зафиксировать поведение установленной сборки.

## Acceptance criteria

- [x] Различать ошибки типа, значения и I/O на публичной границе, указывать
  операцию и доступный контекст. Не классифицировать ошибку по локализованному
  тексту ОС.
- [x] Проверить отказ записи и замены, сохранность прежнего файла и очистку
  временных файлов. Проверить отдельную ошибку сериализации через `to_bytes`
  или узкий тест преобразования ошибки, если её нельзя получить публично.
- [x] Согласовать runtime и docstrings. Успешные path и bytes round-trip
  и повторное сохранение остаются эквивалентны.

## Comments

## Answer

На установленной сборке `1d34d1a` сохранение в отсутствующий каталог
завершалось `RuntimeError` без операции и пути. Такой же тип возвращался для
пустого пути, NUL и ошибки сериализации текста в 32 768 символов. При
`save(42)` у `TypeError` отсутствовало имя операции.

Теперь проверка пути выполняется до сериализации. Неверный тип даёт
`TypeError`, неверное значение пути или данных книги — `ValueError`.
Ошибки пакета XLSX и файловой системы дают `OSError`. Writer сохраняет
контекст листа и ячейки или диапазона, а Python API добавляет `to_bytes`
либо `save` с путём. Для выбора исключения используется тип ошибки
`ApplicationError`, без разбора сообщений ОС. Обновлены runtime docstrings
и `ruxcel.pyi`.

Проверены отказы при создании временного файла, частичной записи
(`RLIMIT_FSIZE` в отдельном Unix-процессе), замене цели и сериализации.
Старая книга осталась побайтно неизменной, временных файлов не осталось.
Проверки B33 для отсутствующих частей XLSX теперь требуют `OSError`.
Повторные path и bytes round-trip проверены через Python API и ZIP/XML.

После ревью `eaa630e` на `0d9790f` воспроизведено расхождение writer и
patcher. Открытая Workbook пропускала изменённый текст и подпись Link
в 32 768 символов, а также URL в 2 081 символ. Теперь до сериализации
проверяются значения новой книги или только изменённые ячейки открытой
книги. Для длинных URL учитывается именно `MaxUrlLengthExceeded` writer,
который отдельно считает фрагмент после `#`. Внутренние ссылки открытой
книги и неизменённый исходный текст сохраняются.

Проверены одиночная и batch-запись в новую и открытую Workbook, в том числе
на добавленный лист. В обоих методах превышение длины даёт `ValueError`
с `Report!B2`. Прежний файл сохраняется. ZIP/XML подтверждает запись
32 767 символов текста и подписи Link, а также URL в 2 080 символов.
На Unix ошибки `save` для путей с байтами `FE` и `FF` теперь различимы
благодаря экранированию не-UTF-8 имён.

Установленный wheel CPython 3.14 после ревью — 98 passed, Rust — 10 passed.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'workbook_save or workbook_serializes_to_bytes or workbook_opens or open_edit_add_worksheet or worksheet_relationship or worksheet_writes_text or worksheet_writes_links_and_excel_errors or worksheet_round_trips_full_direct_style_and_formula_cache or worksheet_batch_writes_common_scalar_values or styled_blanks_survive_save or direct_styles_on_table_header_and_totals'
cargo test --lib --locked --offline -- saves_named_worksheet serializes_named_worksheet preserves_target_when_serialization_fails
cargo test --manifest-path src/application/Cargo.toml --locked --offline create_edit_open_and_save_use_ports
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline -- writes_new_domain_workbook_without_python patches_opened_workbook_without_python filesystem::tests
```

Прошли Ruff, `cargo fmt -- --check`, mypy для `ruxcel.pyi` и
`scripts/check_api_docstrings.py`. Docstrings обоих методов совпали с
установленным stub. Отдельный запуск mypy на исключённом из общей проверки
`workbook.py` показал те же 10 ошибок, что на `1d34d1a`. Вне изменённых
строк `workbook_service.rs` сохранились прежние отличия от rustfmt.
