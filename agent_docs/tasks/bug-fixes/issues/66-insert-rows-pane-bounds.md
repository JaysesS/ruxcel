# 66. Проверять границу закрепления до вставки строк

Type: task
Status: resolved
Blocked by: 48

## What to build

Если по текущим правилам сдвига панели результат вышел бы за допустимую границу [48](48-edited-freeze-panes.md), отклонять операцию до изменения книги. Правила сдвига относительно merge, link и панели подлежат отдельной [ручной проверке](../../excel-engine/issues/46-desktop-excel-acceptance.md).

## Проблема и воспроизведение

На `ce7e99d` через установленный Python API. На листе `Report` записать `A1='Keep'`, закрепить `freeze_panes(1_048_575, 0)`, выполнить `commit()` и `insert_rows(2)`. Вставка оставляет `frozen_panes() == (1_048_576, 0)`. Для новой книги `to_bytes()` затем возвращает `ValueError`. После `open_edit_bytes` записывается `ySplit=1048576` и при повторном открытии видна та же недопустимая панель. Воспроизведено при ревью [59](59-worksheet-integer-input-errors.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить ошибку `ValueError` с операцией, листом и строкой до изменения панели, ячеек и других листов. Сравнить новую и открытую Workbook, `commit`, сохранение, XML и повторное открытие.
- [x] Проверить предельный допустимый сдвиг, вставку ниже панели, несколько строк и сдвиг при `add_table` с явными заголовками, если применим. Не принимать решение о точной семантике Excel без ручной проверки.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `b06966a` все 8 проверок отказа завершились `DID NOT RAISE ValueError`.
Вставка строки и заголовка Table сдвигала закрепление до 1 048 576 строк,
ячейки и межлистовую Formula. Новая Workbook отклоняла `to_bytes()`, а
открытая записывала недопустимый `ySplit`.

В `src/domain/operations.rs` общая проверка границ теперь учитывает панель
выбранного листа, если вставка её сдвинет. До изменения Workbook вызывающий
код получает `ValueError` с `insert_rows` и `Report!2` либо `add_table` и
`Report!A2:A2`. Условие сдвига сохранено. Ручная сверка с desktop Excel
остаётся в [46](../../excel-engine/issues/46-desktop-excel-acceptance.md).

После пересборки все 14 новых случаев прошли на установленном пакете.
Проверены сохранность данных, Formula и панели другого листа после отказа,
после `commit()` и повторного открытия, ZIP/XML, вставка двух строк,
сдвиг до 1 048 575 строк и вставка ниже панели. С учётом смежных случаев
прошли 189 E2E и 3 теста domain.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'insert_rows or freeze_panes or add_table'
cargo test --manifest-path src/domain/Cargo.toml --locked --offline -- inserting_rows freeze_panes
```

Прошли Ruff, `cargo fmt --check` и Clippy для domain. При отдельной проверке
`workbook.py` через mypy вне штатного набора осталось 29 прежних ошибок.
Сверка с `b06966a` через `--shadow-file` дала те же сообщения без учёта номеров строк.
