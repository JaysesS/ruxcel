"""Recompute paired thresholds from public API S1 samples."""

import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.series import Record, load


def compare(ids: list[str]) -> str:
    if len(ids) not in (2, 5):
        raise ValueError("A B [C1 control C2]")
    data = [load(s) for s in ids]
    head = data[0][0]
    out = ["# O20 · O2", "", " · ".join(f"[{s}](../{s}/summary.md)" for s in ids), "",
           "Время в мс, пик в МиБ, размер в байтах. Сравнение медиан до округления.",
           "D₀ по A и B, D с учётом размаха всех трёх контролей.", "",
           "| Вход | k | Метрика | A | B | MAD A | MAD B | D₀ | C1 | Контроль | C2 | D | Δ1 | Δ2 | Итог |",
           "|---|---:|---|"+"---:|"*12]
    for i, job in enumerate(head["jobs"]):
        groups: list[list[Record]] = []
        for j, (meta, rows) in enumerate(data):
            assert meta["jobs"] == head["jobs"]
            assert meta["wheel_sha256"] == data[2 if j in (2, 4) else 0][0]["wheel_sha256"]
            group = [r for r in rows if r["job"] == i]
            assert [r["repeat"] for r in group] == list(range(6))
            assert all(r["input_sha256"] == job["input_sha256"] and r["validation"] == "passed" for r in group)
            groups.append(group[1:])
        assert len({r["xml_sha256"] for group in groups for r in group}) == 1, job
        for key in ("elapsed_ns", "peak_kib", "size_bytes", "write_ns", "change_ns", "export_ns",
                    "render_ns", "compile_ns", "open_ns", "edit_ns", "patch_ns", "path_ns"):
            if key not in groups[0][0]:
                continue
            values = [[r[key] for r in g] for g in groups]
            med = [median(v) for v in values]
            a, b = med[:2]
            mad = [median(abs(v-m) for v in g) for m, g in zip(med[:2], values[:2], strict=True)]
            d = max(abs(a-b), *mad)
            cells = [a, b, *mad, d]
            label = "·"
            if len(med) == 5:
                c1, ctrl, c2 = med[2:]
                d = max(d, abs(a-ctrl), abs(b-ctrl))
                x, y = c1-b, c2-ctrl
                label = "↓" if max(x, y) < -d else "↑" if min(x, y) > d else "·"
                cells += [c1, ctrl, c2, d, x, y]
            scale = 1e6 if key.endswith("_ns") else 1024 if key.endswith("_kib") else 1
            row = [job["mode"], str(job["k"]), key.split("_")[0]]
            row += [f"{v/scale:.5f}" if scale != 1 else str(v) for v in cells]
            row += ["—"]*(14-len(row)) + [label]
            out.append("| " + " | ".join(row) + " |")
    out += ["", "```bash", "python benchmarks/results/o20/compare.py " + " ".join(ids), "```"]
    return "\n".join(out)


if __name__ == "__main__":
    print(compare(sys.argv[1:]))
