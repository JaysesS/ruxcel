# 116. Проверять внутренние crates и весь Python-код из hooks

Type: task
Status: resolved
Blocked by: none

При [T30](../../tech-debt/issues/30-strict-lint.md) на d9e6fd2 проверка `pre-commit run --files src/domain/Cargo.toml` по исходной конфигурации
пропускает Cargo hooks, а при изменении domain/*.rs проверяется только корень.
Та же проблема у других вложенных манифестов и lock-файлов. Для ruxcel.pyi
и tests/ пропускается mypy. В результате ошибки в тестах и отдельных crates проходят
в коммит. T25 проверяла вложенные манифесты вручную.

Приёмка — адресные запуски на исходниках, lock-файлах и настройках, контролируемые
отказы на некорректном Rust и Python, чистый повторный полный запуск.

## Answer

На commit каждый Rust hook выбирает манифест по пути, включая зависимые
crates. Python-проверки охватывают весь проект. При push все четыре Rust
проверки обязательны, добавлены Pyright strict, свежая установка, проверка
сигнатур и примеров. Локальный pre-push установлен.

`pre-commit run --files <путь>` прошёл по отдельности на 21 пути.
Проверены имена выполненных hooks для .rs, Cargo.toml и Cargo.lock в каждом
crate, check_release.py, ruxcel.pyi, invalid.py, pyproject.toml, uv.lock,
clippy.toml, Makefile, конфигурации pre-commit и workflow. Для domain запускались
все четыре crates. Во временном примере domain Clippy отклонил dbg! в examples,
в scripts Ruff вернул F821, mypy вернул assignment и name-defined.
Оба примера удалены. Повторные проверки и время записаны в [T30](../../tech-debt/issues/30-strict-lint.md#answer).
