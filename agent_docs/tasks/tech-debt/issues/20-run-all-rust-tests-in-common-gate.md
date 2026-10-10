# 20: Общий test gate не запускает Rust unit-тесты внутренних crates

Type: task
Status: resolved

## What to build

Одна документированная команда запускает Python e2e и Rust unit-тесты
корневого crate и трёх внутренних crates.

## Evidence

`make test` запускает только pytest. Отдельная команда Cargo в README
проверяет лишь 5 unit-тестов корневого package: у проекта нет Cargo
workspace, а 29 тестов domain, application и adapters находятся в отдельных
path crates. Поэтому обычный документированный прогон пропускает их.

## Blocked by

None — можно начать сразу.

## Acceptance criteria

- [x] Общий test target запускает unit-тесты всех четырёх Rust crates и Python
  e2e без изменения самих тестов.
- [x] README показывает эту команду как полный локальный прогон.
- [x] Проверено, что все четыре Rust набора действительно исполняются.

## Answer

make test запускает Rust unit-тесты root/domain/application/adapters (5/13/2/18), затем Python e2e. В текущем прогоне четыре существующие Python-проверки Table/Style падают; новые регрессии проходят.

## Comments
