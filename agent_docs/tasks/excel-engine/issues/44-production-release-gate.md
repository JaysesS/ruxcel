# 44: Барьер production PyPI-релиза

Type: grilling
Status: needs-info

## Goal

Определить, может ли первый production-релиз выйти при известных
воспроизводимых нарушениях публичного контракта Excel Engine.

## Blocking question

- Блокируют ли открытые задачи `bug-fixes` production PyPI, оставляя TestPyPI
  доступным для проверки упаковки?

## Recommendation

Блокировать production PyPI до исправления известных регрессий; TestPyPI
использовать только для проверки release-артефактов.

## Exit criteria

- Политика зафиксирована в этой задаче и в задаче 42.
