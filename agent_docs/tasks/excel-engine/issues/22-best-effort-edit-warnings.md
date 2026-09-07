# 22: Предупреждения best-effort editing

Type: task
Status: resolved
Blocked by: 21

## What to build

Пользователь получает предупреждение о неподдерживаемых OOXML-артефактах при открытии XLSX для best-effort edit и может его отключить настройкой открытия.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md) и [глоссарий Ruxcel](../../../CONTEXT.md). Charts, slicers, ActiveX, external connections и drawings не получают гарантию round-trip.

## Acceptance criteria

- [ ] Не поддерживаемый артефакт вызывает предупреждение при открытии по умолчанию.
- [ ] `OpenOptions(warn_on_unsupported_artifacts=False)` отключает это предупреждение.

## Answer

`open_edit` предупреждает о charts, slicers, ActiveX, external connections и
drawings; `OpenOptions(warn_on_unsupported_artifacts=False)` отключает warning.
