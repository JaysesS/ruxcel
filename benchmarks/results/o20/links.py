import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter_ns
from zipfile import ZipFile

import ruxcel as rx

path = Path(sys.argv[1])
print(sha256(path.read_bytes()).hexdigest())
for edit in [False, True]:
    book = rx.Workbook.open_edit(path)
    if edit:
        book.worksheet("Data2").write("A3", number=-1)
    start = perf_counter_ns()
    raw = book.to_bytes()
    elapsed = perf_counter_ns() - start
    with ZipFile(BytesIO(raw)) as archive:
        assert archive.testzip() is None
    opened = rx.Workbook.open_read_bytes(raw)
    for i in range(1, 4):
        assert opened.worksheet(f"Data{i}").cell("C2").link.url == f"https://example.com/sheet-{i}"
    if edit:
        assert opened.worksheet("Data2").cell("A3").number == -1
    print(edit, len(raw), elapsed, flush=True)
