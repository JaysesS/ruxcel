# 09. Перейти из README к опубликованным Guides и API

Type: task
Status: resolved
Blocked by: tech-debt/docs-site/46

## What to build

После запуска сайта читатель открывает стабильную документацию и продолжает пример с B2 в интерактивном Create.

## Acceptance criteria

- [x] После [первого публичного выпуска сайта](../../tech-debt/docs-site/issues/46-enable-pages.md) подтверждены реальные адреса стабильной документации с учётом префикса проекта. Ссылки не ведут в dev или локальные прототипы.
- [x] Hosted docs pending заменён рабочими ссылками на Guides и API Reference. Из примера можно перейти к Create и проследить связь B2 с числом 24.
- [x] Проверены прямой вход, переходы из README и возврат к нужному разделу через внутреннюю навигацию. Остаются доступны сигнатуры и примеры из репозитория.
- [x] Ссылки проверены в обоих представлениях README. Команды установки и текущий статус пакета сохранены. Деплой сайта и выпуск пакета не входят в задачу.

## Comments

Часть [задачи 01](01-redesign-readme.md). [README](../../../../README.md) · [Условия проверки](../spec.md#testing-decisions).

## Answer

Проверены шесть публичных адресов под [latest](https://jaysess.github.io/ruxcel/latest/).
Create, Read, Edit, Templates, Benchmarks и API вернули HTTP 200.
В Create ячейка B2 содержит 24. В API есть якорь `ruxcel.Worksheet.write_matrix`.
В локальном рендеринге Comrak и PyPA ссылки и три внутренних перехода совпали.
