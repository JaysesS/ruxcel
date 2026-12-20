"""Verify the rendered site against the source examples and the installed package."""

import ast
import re
from collections import defaultdict
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlsplit

import ruxcel

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def text(html: str) -> str:
    return unescape(re.sub("<[^>]+>", "", html)).strip()


def check_links() -> None:
    pages = {p.resolve(): p.read_text(encoding="utf-8") for p in SITE.rglob("*.html")}
    for page, source in pages.items():
        for href in re.findall(r'(?:src|href)="([^"]+)"', source):
            link = urlsplit(unescape(href))
            if link.scheme or link.netloc:
                continue
            target = (page.parent / unquote(link.path)).resolve() if link.path else page
            if target.is_dir():
                target /= "index.html"
            if not target.is_file() or not target.is_relative_to(SITE):
                raise ValueError(f"{page}: broken link {href}")
            if link.fragment and f'id="{unquote(link.fragment)}"' not in pages.get(target, ""):
                raise ValueError(f"{page}: missing anchor {href}")


def check_examples() -> None:
    examples = {p.name: p.read_text().strip() for p in (ROOT / "examples").glob("*.py")}
    seen: set[str] = set()
    for page in SITE.rglob("index.html"):
        source = page.read_text(encoding="utf-8")
        for name, body in re.findall(
            r'data-label="(\w+\.py)">.*?<pre[^>]*><code>(.*?)</code>', source, re.S
        ):
            if text(body) != examples[name]:
                raise ValueError(f"{page}: code differs from {name}")
            seen.add(name)
    if len(seen) != 17 or seen != examples.keys():
        raise ValueError(f"Expected 17 examples, missing {examples.keys() - seen}")
    if (
        examples["create.py"]
        != (ROOT / "README.md").read_text().split("```python\n")[1].split("```")[0].strip()
    ):
        raise ValueError("README quickstart differs from Create")


def declarations(tree: ast.Module) -> dict[str, list[str]]:
    expected: dict[str, list[str]] = defaultdict(list)

    def visit(node: ast.stmt, prefix: str = "") -> None:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            expected[node.name] = []
            for child in node.body:
                visit(child, node.name + ".")
        if isinstance(node, ast.Assign) and prefix and isinstance(node.targets[0], ast.Name):
            expected[prefix + node.targets[0].id] = []
        if not isinstance(node, ast.FunctionDef):
            return
        if node.name.startswith("_") and node.name not in {
            "__new__",
            "__enter__",
            "__exit__",
            "__iter__",
            "__next__",
        }:
            return
        decorators = {ast.unparse(d) for d in node.decorator_list}
        if any(d.endswith(".setter") for d in decorators):
            return
        if prefix and node.args.args and node.args.args[0].arg in {"cls", "self"}:
            node.args.args.pop(0)
        returns = ast.unparse(node.returns) if node.returns else "None"
        if "property" in decorators:
            signature = f"{node.name}: {returns}"
        else:
            signature = f"{node.name}({ast.unparse(node.args)}) -> {returns}"
        expected[prefix + node.name].append(signature)

    for item in tree.body:
        visit(item)
    return dict(expected)


def normalized(signature: str) -> str:
    return re.sub(r"\s+", "", signature).replace(",)", ")").replace('"', "'")


def check_api(html: str) -> None:
    stub = Path(ruxcel.__file__).with_suffix(".pyi")
    if stub.read_bytes() != (ROOT / "ruxcel.pyi").read_bytes():
        raise ValueError(f"Installed stub {stub} differs from ruxcel.pyi")
    if f"Python · ruxcel {ruxcel.__version__}" not in html:
        raise ValueError("Package version mismatch")
    tree = ast.parse(stub.read_text())
    expected = declarations(tree)
    blocks = re.split(r'<h[34] id="ruxcel\.([\w.]+)"', html)
    rendered = dict(zip(blocks[1::2], blocks[2::2], strict=True))
    missing = (set(expected) | {"UNSET", "__version__"}) - rendered.keys()
    if missing:
        raise ValueError(f"Missing API members: {sorted(missing)}")
    errors: list[str] = []
    for cls in (item for item in tree.body if isinstance(item, ast.ClassDef)):
        methods = [node for node in cls.body if isinstance(node, ast.FunctionDef)]
        setters = {
            node.name
            for node in methods
            if any(isinstance(d, ast.Attribute) and d.attr == "setter" for d in node.decorator_list)
        }
        for method in methods:
            if not any(
                isinstance(d, ast.Name) and d.id == "property" for d in method.decorator_list
            ):
                continue
            key = f"{cls.name}.{method.name}"
            access = "Read and write." if method.name in setters else "Read only."
            if key in expected and access not in rendered[key]:
                errors.append(f"{key}: expected {access}")
    for name, signatures in expected.items():
        if not signatures:
            continue
        block = rendered[name]
        if len(signatures) > 1:
            actual = re.findall(
                r'<div class="doc-signature [^"]*">.*?<code>(.*?)</code>', block, re.S
            )
        else:
            actual = re.findall(r"<code[^>]*>(.*?)</code>", block.split("</h", 1)[0], re.S)[:1]
        if [normalized(text(a)) for a in actual] != [normalized(s) for s in signatures]:
            errors.append(f"{name}: {[text(a) for a in actual]} != {signatures}")
    if errors:
        raise ValueError("Signature mismatch\n" + "\n".join(errors))
    print(f"Checked {len(rendered)} API entries against {stub}")


if __name__ == "__main__":
    check_links()
    check_examples()
    check_api((SITE / "api/index.html").read_text(encoding="utf-8"))
