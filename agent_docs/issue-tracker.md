# Issue tracker: Local Markdown

Задачи и спецификации живут в `agent_docs/tasks/`.

## Conventions

- Одна функция на каталог: `agent_docs/tasks/<feature-slug>/`.
- Спецификация: `agent_docs/tasks/<feature-slug>/spec.md`.
- Задачи: `agent_docs/tasks/<feature-slug>/issues/<NN>-<slug>.md`, начиная с `01`.
- Состояние задачи — строка `Status:` в начале файла; значения описаны в `triage-labels.md`.
- Обсуждение дописывается в раздел `## Comments` внизу задачи.

## Publish and fetch

Когда скилл просит опубликовать задачу, создайте файл в `agent_docs/tasks/<feature-slug>/`. Когда скилл просит получить задачу, прочитайте переданный путь или задачу с указанным номером.

## Wayfinding

- Карта: `agent_docs/tasks/<effort>/map.md`.
- Дочерние задачи: `agent_docs/tasks/<effort>/issues/NN-<slug>.md`.
- Укажите `Type:` (`research`, `prototype`, `grilling` или `task`) и `Status:` (`claimed` или `resolved`).
- Зависимости указывайте строкой `Blocked by: NN, NN`.
- Первой берите открытую, незаблокированную и не занятую задачу с наименьшим номером.
- Перед работой установите `Status: claimed`; при завершении добавьте `## Answer`, установите `Status: resolved` и добавьте краткую ссылку на решение в `map.md`.
