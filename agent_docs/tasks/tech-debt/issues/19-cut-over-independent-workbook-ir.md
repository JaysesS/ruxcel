# 19: Завершить переключение на независимый Workbook IR

Type: task
Status: resolved
Blocked by: 18

## Context

Независимость считается достигнутой только после полного переключения
публичного API на новый путь и удаления legacy-реализации. Частичный перенос
модулей не является закрытием 07.

## Scope

Удалить оставшийся старый путь, подтвердить направление зависимостей и
выполнить финальные проверки. После этого закрыть родительскую задачу 07 и
обновить release gate.

## Acceptance criteria

- [x] Domain/IR собираются и тестируются без PyO3 и конкретных reader/writer.
- [x] В adapters нет domain rules, а OOXML/filesystem не используют PyO3.
- [x] Python API использует только application-сценарии и преобразование
  внешних типов/ошибок.
- [x] Нет legacy `WorkbookState`/read/write пути в `lib.rs`.
- [x] Применимые Rust, typecheck, e2e и lint проверки проходят; 07 обновлена
  как resolved с ссылками на выполненные инкременты.

## Answer

PyO3 `Template::render` делегирует application scenario; domain формульная
проверка и OOXML provenance разделены через port. Проверены Rust crates,
установленные sdist/wheel e2e и `make lint`.
