# 74. Завершать итерацию BatchScanner сразу после close

Type: task
Status: resolved
Blocked by: none

## What to build

Соблюдать публичное обещание `BatchScanner.close()` об исчерпании итератора независимо от содержимого очереди. Сохранить выдачу и поздние ошибки у открытого reader. Не менять контракт LoadLimits.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. В двух строках A1 и A2 записать `first` и `second`. Открыть `scan_batches(data, sheet='Data', config=BatchConfig(end_column='A', batch_size=1))`. Прочитать одну порцию и дать reader поместить вторую в очередь, например, открыв `Workbook.open_read_bytes(data)`. Вызвать `scanner.close()`. Вместо `None` выражение `next(scanner, None)` возвращает вторую порцию. С ошибочным индексом строки в A2 возможно исключение после закрытия.

## Ожидаемое поведение и Acceptance criteria

- [x] Воспроизвести без нестабильных допущений о времени, например в детерминированном тесте application с уже поставленным в очередь результатом и ошибкой. Проверить явное закрытие, повторное закрытие и выход из контекста через установленный API.
- [x] Сохранить первую полученную порцию, убедиться в отсутствии зависания и последующей выдачи строк и исключений закрытым потоком. Проверить обычную итерацию до конца и позднюю ошибку при открытом потоке.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `747f5bd` тест application получил `Ok(Ok("queued"))` после закрытия вместо
`Err(RecvError)`. `FakeBatchReader` сигнализирует по отдельному каналу только
после отправки данных или ошибки. Проверка не требует `sleep`.

`BatchScan::close` теперь отсоединяет приёмник до ожидания рабочего потока.
Готовый результат удаляется, а последующие вызовы `recv` сразу завершаются
с `RecvError`, который Python API уже преобразует в `StopIteration`.
Порядок проверок `scan_batches` и контракт `LoadLimits` сохранены.

На установленной сборке проверены оба режима `metadata`, явное и повторное
закрытие, выход из контекста и сохранность первой порции. Открытый поток
читает обе строки или выдаёт `ValueError` для неверного индекса общей строки
в `Data!A2` на второй итерации. Дополнительный пример в памяти с тремя
строками, включая закрытие до первого чтения, завершился без зависаний.

- `cargo test --offline --locked --manifest-path src/application/Cargo.toml batch_tests` — 2 passed.
- После `bash target/ruxcel-rebuild.sh` команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'scan_batches or invalid_shared_string_index_rejects_open_and_scan or batch_config'` — 72 passed, включая 6 новых случаев.
- `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings` прошли для корневого crate и отдельно с `--manifest-path src/application/Cargo.toml`. Прошли `ruff-check` для `workbook.py` и `mypy --strict tests/e2e/typecheck/valid.py`.
