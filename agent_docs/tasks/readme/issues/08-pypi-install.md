# 08. Перейти от установки из исходников к выпуску в PyPI

Type: task
Status: resolved
Blocked by: excel-engine/42

## What to build

После подтверждённого выпуска пользователь открывает публичную страницу Ruxcel и устанавливает базовый пакет или нужный extra без локальной копии репозитория.

## Acceptance criteria

- [x] Для [подтверждённого релиза](../../excel-engine/issues/42-publish-first-release-to-pypi.md) проверены публичная страница проекта, версия, поддержка Python и установка в чистом окружении за пределами исходников.
- [x] PyPI pending заменён рабочей ссылкой. Обновлены команды в Quickstart и Data integrations, включая pandas, Arrow и Polars. Сборка из исходников остаётся доступна участникам проекта.
- [x] Выполнены скопированный пример на установленном релизе и проверка установок с extras. Сверены лист Bugs и результат экспорта. При отсутствии подтверждения сохраняется прежний путь установки.
- [x] Проверен рендеринг изменённого README. Состояние ссылок на документацию сохранено. Задача не выпускает новый пакет.

## Comments

Часть [задачи 01](01-redesign-readme.md). [README](../../../../README.md) · [Условия проверки](../spec.md#testing-decisions).

## Answer

На основе `1bbd4f7` обновлены Quickstart, команды extras и ссылка на [PyPI](https://pypi.org/project/ruxcel/).
В чистом окружении CPython 3.14 на Linux установлена версия 0.1.0 из PyPI.
SHA-256 wheel совпал с реестром релизов. Проверены все 12 ячеек Bugs!A1:C4.
В окружении с extras прошли `pip check` и примеры pandas, Arrow и Polars.

В локальных METADATA и PKG-INFO проверены README и ссылки Source и Documentation.
Оба адреса вернули HTTP 200. Прошли рендеринг PyPA, проверка sdist и `twine check --strict`.
Новый пакет не публиковался. Ссылки внутри разделов Guides и API относятся к [задаче 09](09-published-guides.md).
