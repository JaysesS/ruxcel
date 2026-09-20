# 19: Публичные stubs расходятся с runtime

Type: task
Status: resolved

## Context

ADR-0005 требует полный и точный контракт установленного пакета. В текущем
`ruxcel.pyi` нет `BatchScanner.close`, setter `TableSpec.sort_by` и overload
`Worksheet.write(time=...)`, хотя runtime их предоставляет (`src/lib.rs:1680`,
`:864`, `:3647`). BatchConfig имеет более узкую positional/keyword signature,
а `write_dataframe(values: object)` не ограничивает поддержанные входы.

## Reproduction

Передать mypy/pyright пример с `scanner.close()`, `spec.sort_by = [...]` и
`ws.write("A1", time=datetime.time(12, 30))` против установленного wheel.
Поддержанные runtime-вызовы отвергаются stub-контрактом.

## Acceptance criteria

- [x] Исправлены перечисленные расхождения без изменения runtime API.
- [x] Проверены public exports, сигнатуры, properties/setters и scalar inputs
  по runtime, а не только существующему короткому typecheck-примеру.
- [x] Положительные и отрицательные mypy/pyright-примеры работают против
  установленного wheel и sdist; unsupported DataFrame inputs отвергаются.
- [x] Новые Formula/Link/Style/open_template stubs реализуются вместе со
  своими feature-задачами; отсутствующая возможность не объявляется готовой.

## Notes

`scan_batches` уже есть в stub. `Cell.cached_value` не добавляется как будто
он существует: Formula contract проходит через excel-engine/19 и bug-fixes/11.
Выбрана bug-fixes, поскольку это воспроизводимое нарушение ADR/public typing,
а не косметическая документация из tech-debt/01.

## Downstream

Исправление вместе с [tech-debt/01](../../tech-debt/issues/01-public-stub-docstrings.md)
разблокирует [tech-debt/09](../../tech-debt/issues/09-build-generated-api-docs.md),
где `ruxcel.pyi` используется как источник API Reference.

## Answer

`ruxcel.pyi` синхронизирован с runtime для BatchScanner, TableSpec,
BatchConfig, `Worksheet.write(time=...)`, matrix/dataframe return overloads и
поддержанных dataframe classes. Положительные и отрицательные mypy/pyright
примеры расширены и проверены через wheel и sdist с dataframe extras.

## Recheck 2026-09-13

- `uv run pytest tests/e2e/test_installed_typing.py` — passed.
