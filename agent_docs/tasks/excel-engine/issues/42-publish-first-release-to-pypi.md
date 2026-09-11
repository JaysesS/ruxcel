# 42: Публикация первого релиза в PyPI

Type: task
Status: needs-info
Blocked by: 41, 44

## What to build

Пользователь получает первый публичный релиз Ruxcel, устанавливаемый через `pip install ruxcel`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [глоссарий Ruxcel](../../../CONTEXT.md) и результаты задачи 41. Для действия нужны подтверждённые имя пакета, версия и доступ владельца к PyPI; не запрашивать и не сохранять токены в репозитории.

## Acceptance criteria

- [ ] Утверждённые wheel и sdist опубликованы владельцем в production PyPI.
- [ ] Пакет устанавливается из PyPI в чистое окружение и проходит smoke-check импорта.

## Comments

Для первого публичного релиза подтверждены имя пакета `ruxcel` и версия
`0.1.0`. Публикация ожидает завершения задачи 41 и доступа владельца к PyPI.
После успешного релиза можно публично публиковать сайт из
[tech-debt/10](../../tech-debt/issues/10-write-user-docs-and-examples.md) с
рабочей командой `pip install ruxcel`; локальная docs build не блокирует PyPI.

## Blocking questions

- [Политика известных регрессий, 44 Q1](44-production-release-gate.md#q1--известные-нарушения-контракта).
- [Место сравнений и оптимизаций в релизе, 44 Q2](44-production-release-gate.md#q2--сравнения-и-оптимизации-до-релиза).
- Вопросы подготовки артефактов перечислены в
  [41](41-prepare-pypi-release.md#blocking-questions), включая MIT и матрицу сред.

После ответов и выполнения зависимостей — `ready-for-human`. Подготовленные
артефакты и доступ к PyPI сами по себе не закрывают функциональную приёмку.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q2 — Formula/Link/Template](47-public-api-decisions.md#q2--formula-link-и-template-options).
- [47 Q3 — TableSpec](47-public-api-decisions.md#q3--tablespec).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).
- [44 Q3 — границы ядра](44-production-release-gate.md#q3--независимое-ядро).
- [45 Q2 — desktop Excel](45-release-support-matrix.md#q2--desktop-excel).
- [bug-fixes/17 Q1 — лимит fill](../../bug-fixes/issues/17-range-fill-limit.md#q1--лимит-fill).
- [44 Q1 — известные регрессии](44-production-release-gate.md#q1--известные-нарушения-контракта).
- [tech-debt/04 Q1 — MIT copyright](../../tech-debt/issues/04-add-mit-license.md#q1--copyright-notice).
- [44 Q2 — сравнения до релиза](44-production-release-gate.md#q2--сравнения-и-оптимизации-до-релиза).
- [45 Q1 — Python/platform](45-release-support-matrix.md#q1--python-и-платформы).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
