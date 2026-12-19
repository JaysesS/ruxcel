# 27. Исключить target из фонового анализа Pylance

Type: task
Status: resolved

## Задача

Исключить каталог сборки `target/` в настройках VS Code для Ruxcel.
Сохранить анализ исходников и тестов, а также стандартные исключения Pylance.

## Проверка

Проверить синтаксис настроек и выбор файлов Pylance в открытом проекте.

## Answer

В `.vscode/settings.json` добавлены `target` и `_docs_stubs` из `.gitignore`
в `python.analysis.exclude`. Сохранены стандартные исключения для
`node_modules`, `__pycache__` и скрытых путей, включая `.venv`.
JSON корректен. При первой проверке после исключения `target` Pylance
нашёл 33 исходных файла вместо 3 348.
