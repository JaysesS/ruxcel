"""Recompute paired thresholds from public API S1 samples."""

import json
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
    out = [
        "# O20 · O2",
        "",
        " · ".join(f"[{s}](../{s}/summary.md)" for s in ids),
        "",
        "Время в мс, пик в МиБ, размер в байтах. Сравнение медиан до округления.",
        "D₀ по A и B, D с учётом размаха всех трёх контролей.",
        "",
        "| Вход | k | Метрика | A | B | MAD A | MAD B | D₀ | C1 | Контроль | C2 | D | Δ1 | Δ2 | Итог |",
        "|---|---:|---|" + "---:|" * 12,
    ]
    if "profile" in head["jobs"][0]:
        out[-2] = out[-2].replace(" k ", " Строк ")
    for job in data[-1][0]["jobs"]:
        assert job in head["jobs"]
        groups: list[list[Record]] = []
        for j, (meta, rows) in enumerate(data):
            assert meta["jobs"] == data[0 if j < 2 else -1][0]["jobs"]
            i = meta["jobs"].index(job)
            assert meta["wheel_sha256"] == data[2 if j in (2, 4) else 0][0]["wheel_sha256"]
            group = [r for r in rows if r["job"] == i]
            assert [r["repeat"] for r in group] == list(range(6))
            assert all(
                r["input_sha256"] == job["input_sha256"] and r["validation"] == "passed"
                for r in group
            )
            groups.append(group[1:])
        xml = {r["xml_sha256"] for group in groups for r in group}
        if len(xml) > 1:
            assert job["mode"] in ("template", "insert", "formula")
            proofs = Path(__file__).with_name("equivalence.jsonl").read_text().splitlines()
            verified = {
                p["xml"]: p["logical"]
                for p in map(json.loads, proofs)
                if all(p[key] == job[key] for key in ("mode", "k", "input_sha256"))
            }
            assert len({verified[digest] for digest in xml}) == 1, job
            out.append(f"| {job['mode']} | {job['k']} | [XML](equivalence.jsonl) |" + " — |" * 12)
        for key in (
            "elapsed_ns",
            "peak_kib",
            "size_bytes",
            "write_ns",
            "change_ns",
            "export_ns",
            "render_ns",
            "compile_ns",
            "open_ns",
            "edit_ns",
            "patch_ns",
            "path_ns",
            "unchanged_ns",
            "one_ns",
            "first_save_ns",
            "many_ns",
            "second_save_ns",
        ):
            if key not in groups[0][0]:
                continue
            values = [[r[key] for r in g] for g in groups]
            med = [median(v) for v in values]
            a, b = med[:2]
            mad = [median(abs(v - m) for v in g) for m, g in zip(med[:2], values[:2], strict=True)]
            d = max(abs(a - b), *mad)
            cells = [a, b, *mad, d]
            label = "·"
            if len(med) == 5:
                c1, ctrl, c2 = med[2:]
                d = max(d, abs(a - ctrl), abs(b - ctrl))
                x, y = c1 - b, c2 - ctrl
                label = "↓" if max(x, y) < -d else "↑" if min(x, y) > d else "·"
                cells += [c1, ctrl, c2, d, x, y]
            scale = 1e6 if key.endswith("_ns") else 1024 if key.endswith("_kib") else 1
            label_job = f"{job['profile']} {job['mode']}" if "profile" in job else job["mode"]
            row = [label_job, str(job.get("k", job.get("rows"))), key.split("_")[0]]
            row += [f"{v / scale:.5f}" if scale != 1 else str(v) for v in cells]
            row += ["—"] * (14 - len(row)) + [label]
            out.append("| " + " | ".join(row) + " |")
    out += ["", "```bash", "python benchmarks/results/o20/compare.py " + " ".join(ids), "```"]
    return "\n".join(out)


if __name__ == "__main__":
    print(compare(sys.argv[1:]))
