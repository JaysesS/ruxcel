# 41: Подготовка PyPI-релиза

Type: task
Status: ready-for-agent
Blocked by: 02, 40, 45

## What to build

Пользователь получает проверенный релизный wheel/sdist с финальными package metadata и README, готовый к публикации в PyPI.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), особенно Implementation Requirements, и [глоссарий Ruxcel](../../../CONTEXT.md). Сохранять установку через `uv`/`maturin`; проверить именно собранные артефакты в чистом окружении и TestPyPI до production release.

## Acceptance criteria

- [ ] Wheel и sdist проходят проверку metadata и устанавливаются в чистое окружение.
- [ ] README корректно отображается как описание пакета, а тестовый релиз доступен через TestPyPI.
- [ ] Для каждого согласованного target проверены release wheel, sdist,
  metadata, MIT license, typing files и соответствующий Python interpreter.
- [ ] Зафиксированы команды, ревизия, версии инструментов и результаты
  проверки release-артефактов; локальная сборка не выдана за TestPyPI-проверку.

## Принятые решения

Матрица [45](45-release-support-matrix.md#comments) включает девять сочетаний
CPython и платформ. [MIT и copyright](../../tech-debt/issues/04-add-mit-license.md)
готовы. Приёмка [40](40-public-limits-and-compatibility-verification.md)
остаётся технической зависимостью. Локальная подготовка доступна заранее.
TestPyPI-публикацию выполняет владелец.

## Comments

Добавлены package `description` и `readme` в Python и Cargo metadata,
локально собран sdist. Проверка wheel в чистом окружении и публикация в
TestPyPI требуют release build и доступа владельца к TestPyPI.
Результаты для итоговой ревизии здесь ещё не записаны.
