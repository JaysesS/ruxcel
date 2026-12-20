"""Verify the small desktop Excel handoff before the manual Windows checks."""

import posixpath
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from ruxcel import Workbook


def verify(path: Path) -> tuple[int, int, int]:
    xml = links = 0
    with ZipFile(path) as archive:
        members = set(archive.namelist())
        assert len(members) == len(archive.namelist()), path
        assert archive.testzip() is None, path
        assert {"_rels/.rels", "xl/workbook.xml", "[Content_Types].xml"} <= members, path
        for name in sorted(members):
            if not name.endswith((".xml", ".rels")):
                continue
            root = ET.fromstring(archive.read(name))
            xml += 1
            if not name.endswith(".rels"):
                continue
            base = posixpath.dirname(posixpath.dirname(name))
            ids: set[str] = set()
            for rel in root:
                rid = rel.attrib["Id"]
                assert rid not in ids, (path, name, rid)
                ids.add(rid)
                if rel.get("TargetMode") == "External":
                    continue
                target = unquote(rel.attrib["Target"].split("#")[0])
                resolved = posixpath.normpath(posixpath.join(base, target)).lstrip("/")
                assert resolved in members, (path, name, target)
                links += 1
        sheets = ET.fromstring(archive.read("xl/workbook.xml")).findall(".//{*}sheet")
    assert sheets, path
    disk = Workbook.open_read(path)
    memory = Workbook.open_read_bytes(path.read_bytes())
    for item in sheets:
        title = item.attrib["name"]
        left, right = disk.worksheet(title), memory.worksheet(title)
        assert left.name == right.name == title, (path, title)
        assert left.cell("A1").value == right.cell("A1").value, (path, title)
    return len(sheets), xml, links


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable all fixture checks")
    files = sorted(Path(sys.argv[1]).glob("*.xlsx"))
    assert len(files) == 23, files
    sheets_total = parts_total = links_total = 0
    for file in files:
        count, parsed, internal = verify(file)
        sheets_total += count
        parts_total += parsed
        links_total += internal
        print(file.name, count, "sheets")
    print(
        len(files),
        "files",
        sheets_total,
        "sheets",
        parts_total,
        "XML parts",
        links_total,
        "internal links",
    )
