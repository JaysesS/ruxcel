# 108. Отклонять переполнение классического ZIP при сохранении XLSX

Type: task
Status: resolved
Blocked by: 57

## What to build

Обеспечить [L4](../../excel-engine/spec.md#большие-части-xlsx-и-zip64)
при создании книги, повторной упаковке и редактировании, включая render.
Превышение вместимости полей ZIP до подтверждения ZIP64 в desktop Excel
должно приводить к атомарной `OSError`.

## Воспроизведение

В [E52](../../excel-engine/issues/52-zip64-compatibility.md) на исходном
коде `e92abdc` добавлены маленькие XML-части до 65 535 записей в каталоге.
Через `open_edit_bytes` добавлена внешняя гиперссылка, требующая ещё одной
части связей. Вместо отказа `to_bytes()` возвращает XLSX с 65 536 записями
и ZIP64 locator. После очистки ссылки в результате снова классический ZIP.

## Acceptance criteria

- [x] Проверить размеры частей, смещения, размер каталога и число записей
  на синтетических границах. Не отказывать по размеру всего XLSX.
- [x] Проверить исходную упаковку writer, повторную упаковку ошибок и
  метаданных, patcher. Не менять обычные книги и `LoadLimits`.
- [x] Проверить отказ с контекстом, прежний файл, неизменность логической
  Workbook и успешный повторный save после устранения причины.

## Comments

Проверки передать в [E50](../../excel-engine/issues/50-code-acceptance.md).

## Answer

2026-12-18, рабочее дерево поверх `e92abdc`. На исходной сборке
[публичный тест](../../../../tests/e2e/installed/zip_limits.py) дал 4 passed,
1 failed (`DID NOT RAISE OSError`). На дополнительном входе в 7 190 771
байт получался архив в 7 322 319 байт с 65 536 записями и ZIP64.

[Общий код адаптеров](../../../../src/adapters/classic_zip.rs) контролирует
исходный writer, обе последующие упаковки и patcher. Перед записью готовой
части проверяется несжатая длина с BOM. При завершении части смещение
обратного перехода к локальному заголовку проверяется до изменения курсора.
Так отсекаются и слишком длинные сжатые данные до повторной попытки
`finish_file` из Drop в zip 2.4.2. После каждой упаковки проверяется
фактическая граница каталога. Патчер дополнительно заранее сверяет число
сохранившихся и новых частей. Пределы `LoadLimits` не изменены.

Ошибка проходит через `ApplicationError::External` до создания Python bytes
и открытия временного файла. В проверке с гиперссылкой `to_bytes` и `save`
возвращают `OSError` с операцией, причиной и путём для `save`. Прежний
XLSX цел, временных файлов нет. Гиперссылка и отложенная матрица доступны.
После очистки ссылки повторный `save` даёт классический ZIP с 65 535
записями. XML и повторное открытие подтверждают C3 = 42. Проверены обе
ветви записи с ExcelError, напрямую и после render, path и bytes.
Обновлены [описание](../../../../docs/guides/create.md#save-changes),
docstrings и stub. Границы, ограничения и образцы приведены в
[E52](../../excel-engine/issues/52-zip64-compatibility.md#answer).

На свежей сборке 5 Python-тестов и 5 Rust-тестов прошли, mypy и rustfmt
для затронутых файлов без ошибок.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/zip_limits.py
cargo test --locked --offline --manifest-path src/adapters/Cargo.toml --lib -- classic_zip writes_new_domain_workbook_without_python patches_opened_workbook_without_python writes_excel_error_cell_without_python
target/ruxcel-check/bin/python -m mypy --cache-dir target/e52/mypy scripts/prepare_zip64_samples.py tests/e2e/installed/zip_limits.py
rustfmt --edition 2021 --check src/adapters/{classic_zip.rs,examples/zip64_samples.rs,patcher.rs}
```

19 декабря · При вычитке Z1 дополнительно проверена вместимость
16-битного поля длины имени в заголовке ZIP. При переходе от устаревшей
кодировки к UTF-8 длина имени в байтах может вырасти. Проверка
принимает 65 535 байт и отклоняет 65 536 при обычной и прямой записи
сжатых данных. До исправления расширенный тест
`accepts_the_full_width_of_each_classic_zip_field` падал на 65 536.
После исправления все 37 проверок адаптеров прошли.
