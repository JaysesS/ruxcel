# 81. Сохранять завершающую фигурную скобку в выражении Formula

Type: task
Status: resolved
Blocked by: none

## What to build

При создании новой книги сохранять полный текст Formula, завершающейся `}`. Поддержать повторное открытие и шаблоны, не добавлять публичного API создания формул массива.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. В новой книге выполнить `sheet.write('B2', formula='=1+{{ root.f }}')`. В XML после `to_bytes()` получается `<f>1+{{ root.f }</f>` с потерей последней скобки. `open_template_bytes(data, render_formulas=True).render({'f':2})` сообщает `Template: malformed placeholder`, хотя `Template.compile` работает. Обычный литерал массива `={1,2}` также теряет закрывающую скобку. Запись в открытую книгу и `=SUM({{ root.f }})` работают.

## Ожидаемое поведение и Acceptance criteria

- [x] Воспроизвести на формуле с завершающим placeholder и на обычном выражении с литералом массива в конце. Проверить новую и открытую книгу, bytes, XML, read, streaming, Template.compile и повторное открытие с render_formulas=True.
- [x] Сохранить поддержанные особенности writer, XML-экранирование, переводы строк и cache. Проверить смежные примеры, отсутствие изменения выражений с фигурными скобками внутри. Не пересчитывать формулы.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `b9f0a84` подтверждены потеря `}` у `={1,2}` и
`Template: malformed placeholder` для `=1+{{ root.f }}` после открытия из bytes.
`rust_xlsxwriter` снимает последнюю скобку даже без начального `{=`.
`writer_formula` теперь передаёт такие выражения в дополнительной паре
скобок, которую снимает writer. Обработка `{=…}` осталась прежней.
При подсчёте длины и записи используется одно выражение. С префиксом
`_xlfn.` и завершающей `}` сохраняются 8192 символа, 8193 отклоняются до
изменения ячейки. До исправления терялся символ и проверка пропускала 8193.

После `bash target/ruxcel-rebuild.sh` тест
`test_template_renders_only_original_formula_placeholders` прошёл в обоих
режимах (до исправления 1 failed, 1 passed).
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k formula`
дал 229 passed. Проверены XML и связи, read, streaming, оба способа
создания Template, CR/LF, кавычки, cache и метаданные динамической Formula.
В памяти дополнительно проверены по 13 выражений для новой и открытой книги
при двух сохранениях и повторном открытии без изменений.

`cargo test --manifest-path src/adapters/Cargo.toml --locked --offline formula`
дал 2 passed. Прошли `cargo fmt -- --check` и
`cargo clippy --locked --offline --all-targets -- -D warnings` в корне и
для adapters, а также hook `ruff-check`. Штатная конфигурация mypy исключает
`tests/`. Прямой запуск на `workbook.py` показал те же 34 ошибки, что и на `7b87e65`.

### Проверка начальной скобки по итогам ревью

На `385e3a6` у выражений без `=` writer независимо снимал начальную `{`.
Тест на `{1,2}+1` получил в XML `1,2}+1` только для новой книги.
У `{{ root.f }}+1` шаблон после открытия сообщал `malformed placeholder`.
`writer_formula` теперь защищает оба края, сохраняя прежний разбор `{=…}`.
Для `{1,2}+LET(…)` и `{1,2}+FILTER(…)` проверены 8192 и 8193 символа с
префиксами writer и сохранность исходной ячейки с cache при отказе.

После пересборки та же выборка `-k formula` дала 235 passed. Повторно
прошли 2 Rust-теста, fmt, clippy и ruff-check. Прямой запуск mypy для
`workbook.py` дал те же 34 ошибки, что на `05c8880`.
