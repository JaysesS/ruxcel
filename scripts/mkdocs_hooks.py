"""Present the extension stub as a package readable by mkdocstrings."""

import ast
import os
import subprocess
import sys
import tomllib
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


def on_startup(**_kwargs: object) -> None:
    # mkdocstrings expands its search paths during configuration, before pre_build.
    (ROOT / "_docs_stubs").mkdir(exist_ok=True)


def on_pre_build(**_kwargs: object) -> None:
    module = ast.parse((ROOT / "ruxcel.pyi").read_text(encoding="utf-8"))
    PAGE_DATA.update(_page_data())
    _include_stub_only_overloads(module)
    for cls in (node for node in module.body if isinstance(node, ast.ClassDef)):
        methods = [node for node in cls.body if isinstance(node, ast.FunctionDef)]
        setters = {
            node.name
            for node in methods
            if any(isinstance(d, ast.Attribute) and d.attr == "setter" for d in node.decorator_list)
        }
        for node in methods:
            if any(isinstance(d, ast.Name) and d.id == "property" for d in node.decorator_list):
                access = "Read and write." if node.name in setters else "Read only."
                node.body[0] = ast.Expr(
                    value=ast.Constant(value=f"{ast.get_docstring(node)}\n\n{access}")
                )
    stub_package = ROOT / "_docs_stubs" / "ruxcel"
    stub_package.mkdir(parents=True, exist_ok=True)
    (stub_package / "__init__.pyi").write_text(ast.unparse(module) + "\n", encoding="utf-8")


def _page_data() -> dict[str, object]:
    """Render plain HTML first, with optional enhancements in the browser."""
    module = ast.parse((ROOT / "ruxcel.pyi").read_text(encoding="utf-8"))
    api = [
        item.name
        for item in module.body
        if isinstance(item, ast.ClassDef) and not item.name.startswith("_")
    ]
    version: str = tomllib.loads((ROOT / "Cargo.toml").read_text())["package"]["version"]
    release = os.environ.get("RUXCEL_DOCS_RELEASE")
    if release and release != version:
        raise ValueError(f"Documentation version {release} differs from package {version}")
    revision = (
        os.environ.get("RUXCEL_DOCS_REVISION")
        or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    )
    comparison = ""
    if (
        not release
        and not os.environ.get("RUXCEL_DOCS_ARCHIVE")
        and (ROOT / "benchmarks/results/site.json").exists()
    ):
        comparison = subprocess.check_output(
            [sys.executable, "scripts/site_w1.py"],
            cwd=ROOT,
            text=True,
            env={**os.environ, "PYTHONPATH": str(ROOT / "benchmarks")},
        ).strip()
    context: dict[str, object] = {"comparison": comparison}
    context.update(
        scripts={
            p.stem: p.read_text(encoding="utf-8").rstrip() for p in (ROOT / "examples").glob("*.py")
        },
        package_version=version,
        release=release,
        revision=revision[:8],
        classes=[
            "Workbook",
            "Worksheet",
            "Cell",
            "Template",
            "ReadWorkbook",
            *sorted(set(api) - {"Workbook", "Worksheet", "Cell", "Template", "ReadWorkbook"}),
        ],
    )
    return context


PAGE_DATA: dict[str, object] = {}


def on_page_context(context: dict[str, object], **_kwargs: object) -> dict[str, object]:
    context.update(PAGE_DATA)
    return context
