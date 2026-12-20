"""Run once per installed wheel and compare stdout for the same five seeds."""

from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from random import Random
from xml.etree import ElementTree
from zipfile import ZipFile

import ruxcel as rx


def digest(sheet: rx.Worksheet) -> str:
    d = sha256()
    for r in range(1, 702):
        for c in "ABCDEFGH":
            v = sheet.cell(f"{c}{r}")
            s = v.style
            assert s.font is not None
            d.update(
                repr((v.type.name, v.value, s.font.bold, s.font.italic, s.number_format)).encode()
            )
    return d.hexdigest()


def run(seed: int) -> None:
    rng = Random(seed + 18)
    book = rx.Workbook.new(defaults=rx.WorkbookDefaults(number="0.000" if seed % 2 else "General"))
    s = book.add_worksheet("A")
    t = book.add_worksheet("B")
    values: list[int | float | str | date | None] = [
        1,
        3.5,
        True,
        "",
        "late",
        "=formula",
        None,
        "A\x01Z",
        date(2026, 1, 1),
        datetime(2026, 2, 2, 3, 4, 5, tzinfo=UTC).replace(tzinfo=None),
    ]

    def val() -> int | float | str | date | None:
        return rng.choice(values)

    s.write_matrix("B353", ([val() for _ in range(4)] for _ in range(346)))
    s.write_matrix("A1", ([val() for _ in range(4)] for _ in range(346)))
    t.write_matrix("A1", ([val(), val()] for _ in range(512)))
    s.write_matrix("F1", ([val(), val()] for _ in range(700)))
    s.write_matrix("B203", ([val() for _ in range(5)] for _ in range(250)))
    if seed % 2:
        book.commit()
    for i in range(160):
        c = rng.choice("ABCDEFG")
        r = rng.randint(1, 697)
        a = f"{c}{r}"
        area = s.range(f"{a}:{chr(ord(c) + 1)}{r + 3}")
        match rng.randrange(11):
            case 0:
                area.clear()
            case 1:
                area.patch_style(rx.Style(font=rx.Font(bold=True)))
            case 2:
                area.set_style(rx.Style(number_format="0.0"))
            case 3:
                s.write(a, text="edit")
            case 4:
                s.write_matrix(a, [[val(), val()], [val(), val()]])
            case 5:
                area.fill(val())
            case 6:
                s.cell(a).clear()
            case 7:
                s.write_row(a, [val(), val()])
            case 8:
                s.cell(a).patch_style(rx.Style(font=rx.Font(italic=True)))
            case 9:
                s.write(a, blank=True)
            case _:
                s.write(a, number=17)
        if i % 50 == 1:
            book.commit()
    before = digest(s)
    first = book.to_bytes()
    book.commit()
    s.write("C258", text="next")
    second = book.to_bytes()
    print(seed, before, digest(s), digest(t), flush=True)
    for payload in [first, second]:
        with ZipFile(BytesIO(payload)) as z:
            assert z.testzip() is None
            for path in z.namelist():
                ElementTree.fromstring(z.read(path))
        read = rx.Workbook.open_edit_bytes(payload)
        print(digest(read.worksheet("A")), digest(read.worksheet("B")), flush=True)
        read.worksheet("A").write("E99", text="added")
        again = rx.Workbook.open_read_bytes(read.to_bytes())
        print(digest(again.worksheet("A")), flush=True)


if __name__ == "__main__":
    for i in range(5):
        run(i)
