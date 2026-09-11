# 41: Подготовка PyPI-релиза

Type: task
Status: needs-info
Blocked by: 02, 40, 45, tech-debt/04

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

## Blocking questions

- [Матрица Python/platform, 45 Q1](45-release-support-matrix.md#q1--python-и-платформы).
- [Copyright notice MIT](../../tech-debt/issues/04-add-mit-license.md#q1--copyright-notice).
- Финальная приёмка 40 зависит от
  [ресурсного предела fill](../../bug-fixes/issues/17-range-fill-limit.md#q1--лимит-fill)
  и [среды Excel, 45 Q2](45-release-support-matrix.md#q2--desktop-excel).

После ответов локальная подготовка доступна агенту; TestPyPI-публикацию
выполняет владелец. Доступ и результаты публикации в этом аудите не проверялись.

## Comments

Добавлены package `description` и `readme` в Python и Cargo metadata; локально
собран sdist. Проверка wheel в чистом окружении и публикация в TestPyPI требуют
release build и доступа владельца к TestPyPI. Для первого релиза выбрана MIT;
до публикации нужно добавить её текст в `LICENSE` и metadata дистрибутива.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q2 — Formula/Link/Template](47-public-api-decisions.md#q2--formula-link-и-template-options).
- [47 Q3 — TableSpec](47-public-api-decisions.md#q3--tablespec).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).
- [44 Q3 — границы ядра](44-production-release-gate.md#q3--независимое-ядро).
- [45 Q2 — desktop Excel](45-release-support-matrix.md#q2--desktop-excel).
- [bug-fixes/17 Q1 — лимит fill](../../bug-fixes/issues/17-range-fill-limit.md#q1--лимит-fill).
- [tech-debt/04 Q1 — MIT copyright](../../tech-debt/issues/04-add-mit-license.md#q1--copyright-notice).
- [45 Q1 — Python/platform](45-release-support-matrix.md#q1--python-и-платформы).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
