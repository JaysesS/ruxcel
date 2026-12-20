"""Recompute O2 thresholds and paired changes from complete S1 series."""

import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.pairs import complete
from common.series import Record, load


def compare(ids: list[str]) -> str:
    if len(ids) not in (2, 5):
        raise ValueError("Expected A B [C1 control C2]")
    data = [load(s) for s in ids]
    origin, _ = data[0]
    fields = ["elapsed_ns", "peak_kib", "size_bytes", "extra_kib"]
    if origin["jobs"][0]["mode"] == "edit":
        fields = [
            *fields[:-1],
            "random_ns",
            "sequential_ns",
            "scattered_ns",
            "rewrite_ns",
            "export_ns",
            "committed_kib",
            "scattered_kib",
        ]
    lines = [
        "# O19 · O2",
        "",
        " · ".join(f"[{s}](../{s}/summary.md)" for s in ids),
        "",
        "Медианы в мс, МиБ и байтах. Δ = кандидат − соответствующая база.",
        "D учитывает размах медиан всех контролей и MAD исходных A, B.",
        "Стрелка отмечает две разницы одного знака строго за D.",
        "",
        "| Вход | Метрика | A | B | MAD A | MAD B | D₀ | C1 | Контроль | C2 | D | Δ1 | Δ2 | Итог |",
        "|---|---|" + "---:|" * 12,
    ]
    for index, job in enumerate(origin["jobs"]):
        groups: list[list[Record]] = []
        for j, (meta, rows) in enumerate(data):
            if j in (0, 1, 3):
                assert meta["wheel_sha256"] == origin["wheel_sha256"]
            else:
                assert meta["wheel_sha256"] == data[2][0]["wheel_sha256"]
            assert meta["jobs"] == origin["jobs"]
            group = [r for r in rows if r["job"] == index]
            assert complete(group, job["mode"])
            assert all(r["input_sha256"] == job["input_sha256"] for r in group)
            groups.append(group[1:])
        assert len({r["xml_sha256"] for g in groups for r in g}) == 1
        for field in fields:
            scale = 1e6 if field.endswith("_ns") else 1024 if field.endswith("_kib") else 1
            samples = [[r[field] for r in g] for g in groups]
            med = [median(v) for v in samples]
            a, b = med[:2]
            mad_a, mad_b = [
                median(abs(v - m) for v in g) for m, g in zip(med[:2], samples[:2], strict=True)
            ]
            d = max(abs(a - b), mad_a, mad_b)
            values = [a, b, mad_a, mad_b, d]
            label = "·"
            if len(med) == 5:
                c1, ctrl, c2 = med[2:]
                d = max(d, abs(a - ctrl), abs(b - ctrl))
                x, y = c1 - b, c2 - ctrl
                label = "↓" if max(x, y) < -d else "↑" if min(x, y) > d else "·"
                values += [c1, ctrl, c2, d, x, y]
            row = [
                f"{job['profile']} {job['mode']}",
                field.removesuffix("_ns").removesuffix("_kib")
                + (" RSS" if field == "scattered_kib" else ""),
            ]
            row.extend(f"{v / scale:.5f}" if scale != 1 else str(v) for v in values)
            row += ["—"] * (13 - len(row)) + [label]
            lines.append("| " + " | ".join(row) + " |")
    lines += ["", "```bash", "python benchmarks/results/o19/compare.py " + " ".join(ids), "```"]
    return "\n".join(lines)


if __name__ == "__main__":
    print(compare(sys.argv[1:]))
