# 02: Сборка wheel и sdist

Type: task
Status: resolved
Blocked by: 01

## What to build

Пользователь получает воспроизводимые wheel и source distribution, которые устанавливаются в чистое окружение и предоставляют тот же импортируемый пакет.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), особенно Implementation Requirements, и [глоссарий Ruxcel](../../../CONTEXT.md). Сборка использует только согласованные `uv`, `maturin` и PyO3; это фундамент будущей публикации на PyPI.

## Acceptance criteria

- [x] Сборка создаёт wheel и sdist без ручного изменения артефактов.
- [x] Wheel устанавливается в чистое окружение, после чего работает `import ruxcel`.

## Answer

E2E-тест запускает `uv build`, проверяет выпуск wheel и sdist, устанавливает
каждый дистрибутив в чистое окружение и проверяет изолированный `import ruxcel`.
