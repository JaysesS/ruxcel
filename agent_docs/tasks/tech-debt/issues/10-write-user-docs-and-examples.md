# 10: Написать пользовательскую документацию и исполнимые примеры

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Написать English-only пользовательскую документацию Ruxcel, которая проводит
читателя от установки до создания, чтения, редактирования и шаблонизации XLSX.

## Prerequisite

- [tech-debt/09: Каркас генерируемой API-документации](09-build-generated-api-docs.md) — resolved.

## Agreed

- Основной читатель — пользователь Python API, а не контрибьютор Rust-core.
- Первый путь: установить Ruxcel, создать Workbook, записать данные и сохранить
  XLSX за 5–10 минут.
- Навигация v1: Home, Getting Started, Guides (Create, Read, Edit, Templates),
  Concepts и API Reference.
- Документируется только реализованный публичный API; roadmap и будущий API не
  публикуются.
- Getting Started показывает `pip install ruxcel`; публичная публикация сайта
  ожидает первого релиза пакета в PyPI.
- Основные примеры являются исполнимыми `.py`-файлами и встраиваются в страницы
  без копирования кода.
- Выполнение Python в браузере и XLSX-песочница не входят в scope.

## Scope

- Написать Home с назначением, поддержанными workflows и ссылкой на Getting Started.
- Написать Getting Started с установкой и первым сохраняемым XLSX.
- Написать Guides для Create, Read, Edit и Templates; Template guide использует
  только существующие `Template.compile` и `Template.render`.
- Написать Concepts о Workbook model, cell values, best-effort edit и публично
  значимых ограничениях.
- Хранить основные примеры как самостоятельные Python-файлы и включать их в
  Markdown pages через возможности текущего docs toolchain.
- Запускать примеры автоматически в изолированном временном каталоге как часть
  `make docs`, не сохраняя сгенерированные XLSX в репозитории.

## Acceptance criteria

- [ ] Вся согласованная навигация доступна из собранного сайта и написана на English.
- [ ] Getting Started выполняет первый пользовательский путь без обращения к
  contributor documentation.
- [ ] Каждый Guide содержит цель, исполнимый пример и ссылку на соответствующий API.
- [ ] `make docs` выполняет все встроенные Python-примеры и падает при их ошибке.
- [ ] Один и тот же example source используется для выполнения и отображения на сайте.
- [ ] Страницы не описывают отсутствующий или только запланированный API.

## Comments
