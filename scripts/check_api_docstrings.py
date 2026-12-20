"""Check documentation coverage of the public API declared in ruxcel.pyi."""

import ast
from pathlib import Path

STUB = Path(__file__).resolve().parents[1] / "ruxcel.pyi"


def _has_docstring(
    node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    return bool(ast.get_docstring(node))


def _is_setter(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        isinstance(decorator, ast.Attribute) and decorator.attr in {"setter", "deleter"}
        for decorator in node.decorator_list
    )


def _is_public_callable(name: str) -> bool:
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def _enum_members(cls: ast.ClassDef) -> list[str]:
    if not any(isinstance(base, ast.Name) and base.id == "Enum" for base in cls.bases):
        return []
    missing: list[str] = []
    for index, node in enumerate(cls.body):
        if not isinstance(node, ast.Assign):
            continue
        names = [target.id for target in node.targets if isinstance(target, ast.Name)]
        for name in names:
            if name.startswith("_"):
                continue
            next_node = cls.body[index + 1] if index + 1 < len(cls.body) else None
            documented = (
                isinstance(next_node, ast.Expr)
                and isinstance(next_node.value, ast.Constant)
                and isinstance(next_node.value.value, str)
                and bool(next_node.value.value.strip())
            )
            if not documented:
                missing.append(f"{cls.name}.{name}")
    return missing


def missing_docstrings(source: str) -> list[str]:
    module = ast.parse(source)
    missing: list[str] = []
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_public_callable(node.name) and not _has_docstring(node):
                missing.append(node.name)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            if not _has_docstring(node):
                missing.append(node.name)
            missing.extend(_enum_members(node))
            callables: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}
            for member in node.body:
                if (
                    isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and _is_public_callable(member.name)
                    and not _is_setter(member)
                ):
                    callables.setdefault(member.name, []).append(member)
            for name, declarations in callables.items():
                if node.name == "Worksheet" and name == "write":
                    if not any(_has_docstring(declaration) for declaration in declarations):
                        missing.append(f"{node.name}.{name}")
                    continue
                for index, declaration in enumerate(declarations, start=1):
                    if not _has_docstring(declaration):
                        label = f"{node.name}.{name}"
                        if len(declarations) > 1:
                            label += f" (overload {index})"
                        missing.append(label)
    return missing


def main() -> int:
    missing = missing_docstrings(STUB.read_text(encoding="utf-8"))
    if missing:
        print("Missing public API docstrings in ruxcel.pyi:")
        for name in missing:
            print(f"  {name}")
        return 1
    print("Public API docstrings: complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
