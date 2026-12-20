"""Present the extension stub as a package readable by mkdocstrings."""

import ast
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _is_overload(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        isinstance(decorator, ast.Name) and decorator.id == "overload"
        for decorator in function.decorator_list
    )


def _include_stub_only_overloads(module: ast.Module) -> None:
    """Give Griffe a declaration to which it can attach pure stub overloads."""
    for cls in (node for node in module.body if isinstance(node, ast.ClassDef)):
        implemented = {
            node.name
            for node in cls.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not _is_overload(node)
        }
        additions: list[tuple[int, ast.FunctionDef | ast.AsyncFunctionDef]] = []
        for index, node in enumerate(cls.body):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not _is_overload(node) or node.name in implemented:
                continue
            if any(
                isinstance(later, (ast.FunctionDef, ast.AsyncFunctionDef))
                and later.name == node.name
                for later in cls.body[index + 1 :]
            ):
                continue
            overloads = [
                candidate
                for candidate in cls.body
                if isinstance(candidate, (ast.FunctionDef, ast.AsyncFunctionDef))
                and candidate.name == node.name
            ]
            implementation = deepcopy(overloads[0])
            first_doc = ast.get_docstring(overloads[0]) or ""
            other_docs = [
                doc
                for overload in overloads[1:]
                if (doc := ast.get_docstring(overload)) and doc != first_doc
            ]
            if other_docs:
                summary, separator, details = first_doc.partition("\n\n")
                combined = summary + "\n\n" + "\n\n".join(other_docs)
                if separator:
                    combined += separator + details
                implementation.body[0] = ast.Expr(value=ast.Constant(value=combined))
            implementation.decorator_list = [
                decorator
                for decorator in implementation.decorator_list
                if not (isinstance(decorator, ast.Name) and decorator.id == "overload")
            ]
            additions.append((index + 1, implementation))
        for index, implementation in reversed(additions):
            cls.body.insert(index, implementation)


def on_pre_build(**_kwargs: object) -> None:
    module = ast.parse((ROOT / "ruxcel.pyi").read_text(encoding="utf-8"))
    _include_stub_only_overloads(module)
    stub_package = ROOT / "_docs_stubs" / "ruxcel"
    stub_package.mkdir(parents=True, exist_ok=True)
    (stub_package / "__init__.pyi").write_text(ast.unparse(module) + "\n", encoding="utf-8")
