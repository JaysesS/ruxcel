# 04: Добавить MIT-лицензию

Type: task
Status: resolved

## Goal

Первый публичный релиз Ruxcel явно распространяется на условиях MIT License.

## Known facts

- Пользователь выбрал MIT License для Ruxcel 0.1.0.
- В репозитории нет файла `LICENSE`, а metadata Python и Cargo не объявляют
  лицензию.

## Question to resolve

### Q1 — Copyright notice

- Какое точное copyright notice (правообладатель и первый год) поместить в
  текст MIT License? Его нельзя достоверно вывести из технических файлов.

## Exit criteria

- Добавлен канонический текст MIT License с подтверждённым copyright notice.
- Metadata дистрибутивов объявляют MIT и включают лицензию в release-артефакты.

## Notes

Задача не меняет публичный API.

## Comments

### Решение владельца — 2026-09-20

Q1: copyright notice для MIT License — `Copyright (c) 2026 Vladislav Olshansky`.

## Answer

Добавлен канонический текст MIT License с подтверждённым notice в `LICENSE`.
Python metadata (`pyproject.toml`) и все Cargo manifests объявляют MIT.
Проверены локально собранные wheel и sdist: оба содержат точный текст
`LICENSE`, `License-Expression: MIT` и `License-File: LICENSE`.
