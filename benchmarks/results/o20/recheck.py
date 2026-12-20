"""Recompute O2 thresholds for targeted internal rechecks against the full baseline."""

import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.series import Record, load


def compare(ids: list[str]) -> str:
    assert len(ids) == 2 or len(ids) >= 5
    earlier = [load(s) for s in ids[5:]]
    ids = ids[:5]
    series = [load(s) for s in ids]
    out = [
        "# O20 · Повтор внутренних операций",
        "",
        " · ".join(f"[{s}](../{s}/summary.md)" for s in ids),
        "",
        "Время в мс, память в МиБ, размер в байтах. Номера из A. D до округления.",
        "",
        "| Вход | Метрика | A | B | D₀ | C1 | Контроль | C2 | D | Δ1 | Δ2 | Итог |",
        "|---|---|" + "---:|" * 10,
    ]
    if earlier:
        links = [f"[{m['series']}](../{m['series']}/summary.md)" for m, _ in earlier]
        out[4:4] = ["В размах D включены и предыдущие контроли " + ", ".join(links) + ".", ""]
    for index in series[-1][0]["reference_jobs"]:
        groups: list[list[Record]] = []
        job = series[0][0]["jobs"][index]
        for j, (meta, data) in enumerate(series):
            n = meta["jobs"].index(job) if j else index
            assert meta["jobs"][n] == job
            assert meta["wheel_sha256"] == series[2 if j in (2, 4) else 0][0]["wheel_sha256"]
            group = [r for r in data if r["job"] == n]
            assert [r["repeat"] for r in group] == list(range(6))
            assert all(r["status"] == "ok" and r["validation"] == "passed" for r in group)
            groups.append(group[1:])
        for key in ("elapsed_ns", "write_ns", "first_ns", "peak_kib", "size_bytes"):
            if groups[0][0].get(key) is None:
                continue
            values = [[r[key] for r in group] for group in groups]
            med = [median(v) for v in values]
            a, b = med[:2]
            noise = max(
                abs(a - b),
                *(
                    median(abs(x - m) for x in group)
                    for group, m in zip(values[:2], med[:2], strict=True)
                ),
            )
            cells = [a, b, noise]
            flag = "·"
            if len(med) == 5:
                first, control, second = med[2:]
                controls = [a, b, control]
                for meta, records in earlier:
                    if job not in meta["jobs"]:
                        continue
                    assert meta["wheel_sha256"] == series[0][0]["wheel_sha256"]
                    previous_job = meta["jobs"].index(job)
                    prev = [r for r in records if r["job"] == previous_job and r["repeat"] > 0]
                    assert len(prev) == 5
                    assert all(r["validation"] == "passed" for r in prev)
                    controls.append(median(r[key] for r in prev))
                limit = max(noise, max(controls) - min(controls))
                one, two = first - b, second - control
                if min(one, two) > limit:
                    flag = "↑"
                if max(one, two) < -limit:
                    flag = "↓"
                cells.extend([first, control, second, limit, one, two])
            scale = 1e6 if key.endswith("_ns") else 1024 if key.endswith("_kib") else 1
            fields = [f"{value / scale:.6f}" for value in cells] + ["—"] * (9 - len(cells))
            out.append(
                f"| {job['case']} {index} {job['mode']} | {key} | "
                + " | ".join(fields)
                + f" | {flag} |"
            )
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(compare(sys.argv[1:]), end="")
