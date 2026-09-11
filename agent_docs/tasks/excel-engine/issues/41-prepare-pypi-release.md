# 41: Подготовка PyPI-релиза

Type: task
Status: ready-for-human
Blocked by: 02, 40

## What to build

Пользователь получает проверенный релизный wheel/sdist с финальными package metadata и README, готовый к публикации в PyPI.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), особенно Implementation Requirements, и [глоссарий Ruxcel](../../../CONTEXT.md). Сохранять установку через `uv`/`maturin`; проверить именно собранные артефакты в чистом окружении и TestPyPI до production release.

## Acceptance criteria

- [ ] Wheel и sdist проходят проверку metadata и устанавливаются в чистое окружение.
- [ ] README корректно отображается как описание пакета, а тестовый релиз доступен через TestPyPI.

## Comments

Добавлены package `description` и `readme` в Python и Cargo metadata; локально
собран sdist. Проверка wheel в чистом окружении и публикация в TestPyPI требуют
release build и доступа владельца к TestPyPI. Лицензия в репозитории не задана
и не была выдумана в metadata.
