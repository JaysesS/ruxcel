"""One isolated W1 pair per series, using the pair's interpreter throughout."""

import itertools
import runpy
import sys
import zlib
from collections.abc import Iterator
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from common.data import PROFILES, WIDTH, matrix_hash
from common.measure import peak_kib, rss_kib
from common.series import (
    CACHE,
    ROOT,
    Record,
    directory,
    launch,
    load,
    record,
    save,
    source_digest,
    start,
)

INCORRECT_RUXCEL = 3
MODES = {
    "ruxcel": ("matrix", "chunks"),
    "openpyxl": ("normal", "write_only"),
    "xlsxwriter": ("normal", "constant_memory", "in_memory"),
}
SIZES = (10_000, 100_000)


def python_for(pair: str) -> Path:
    return ROOT / "benchmarks" / pair / ".venv/bin/python"


def worker(job: Record) -> Record:
    from common.cache import prepare, read_verified

    profile, n, control = job["profile"], job["rows"], job["control"]
    if job["mode"] == "prepare":
        return prepare(CACHE, profile, n, control=control)
    pair, participant = job["pair"], job["participant"]
    if pair not in MODES or pair == "ruxcel" or participant not in ("ruxcel", pair):
        raise ValueError("Invalid pair or participant")
    module = runpy.run_path(str(ROOT / "benchmarks" / pair / "write_matrix.py"))
    write = module["prepare_writer"](participant, job["mode"], profile)
    if "ruxcel" in sys.modules and pair in sys.modules:
        raise ValueError("Unexpected import of both participants")
    load_start = perf_counter_ns()
    rows, info = read_verified(CACHE, profile, n, control=control)
    if any(job[k] != v for k, v in info.items()):
        raise ValueError("Cache changed after preparation")
    load_ns = perf_counter_ns() - load_start
    before = rss_kib()
    started = perf_counter_ns()
    payload = write(rows)
    elapsed = perf_counter_ns() - started
    peak = peak_kib()
    result: Record = {
        "elapsed_ns": elapsed,
        "rss_kib": before,
        "peak_kib": peak,
        "size_bytes": len(payload),
        "prepare_ns": load_ns,
    }
    # Keep validation, including imports and public reopening, outside the measurement.
    check_start = perf_counter_ns()
    from common.recheck import verify

    try:
        if job.get("phase") in ("warmup", "measure"):
            result["xml_sha256"], result["check_method"] = verify(
                payload,
                rows,
                job["input_sha256"],
                job.get("warmup_xml_sha256"),
                reopen=participant == "ruxcel",
            )
        else:
            from common.validate import validate_matrix

            if matrix_hash(rows) != job["input_sha256"]:
                raise ValueError("The writer mutated the input")
            validate_matrix(payload, rows, reopen=participant == "ruxcel")

    except (ValueError, AssertionError) as error:
        result.update(status="incorrect", validation="failed", reason=str(error)[:450])
    result["validation_ns"] = perf_counter_ns() - check_start
    return result


def alternating(first: str, second: str, repetition: int) -> tuple[str, str]:
    return (first, second) if repetition % 2 == 0 else (second, first)


def choose(rows: list[Record], participant: str) -> str | None:
    candidates = [
        r for r in rows if r["participant"] == participant and r["phase"] == "pilot"
    ]
    if sorted(r["mode"] for r in candidates) != sorted(MODES[participant]):
        raise ValueError("Pilot does not cover the expected modes")
    passed = [
        r for r in candidates if r["status"] == "ok" and r["validation"] == "passed"
    ]
    if not passed:
        return None
    return str(min(passed, key=lambda r: r["elapsed_ns"])["mode"])


def complete(rows: list[Record], mode: str) -> bool:
    return len(rows) == 6 and all(
        r["repeat"] == i
        and r["phase"] == ("warmup" if i == 0 else "measure")
        and r["mode"] == mode
        and r["status"] == "ok"
        and r["validation"] == "passed"
        and r["elapsed_ns"] > 0
        and r["size_bytes"] > 0
        and r["peak_kib"] > 0
        for i, r in enumerate(rows)
    )


def ratio(rows: list[Record], pair: str, modes: Record) -> float | None:
    if len(rows) != 12 or len({r["input_sha256"] for r in rows}) != 1:
        return None
    schedule = [p for i in range(6) for p in alternating("ruxcel", pair, i)]
    if [r["participant"] for r in rows] != schedule:
        return None
    times = {}
    for p in (pair, "ruxcel"):
        group = [r for r in rows if r["participant"] == p]
        if not complete(group, modes[p]):
            return None
        times[p] = median(r["elapsed_ns"] for r in group[1:])
    return float(times[pair] / times["ruxcel"])


def _range(group: list[Record], key: str, scale: int) -> str:
    values = [r[key] / scale for r in group]
    return f"{median(values):.2f} [{min(values):.2f}–{max(values):.2f}]"


def result_cells(group: list[Record], pair: str, modes: Record) -> list[str]:
    value = ratio(group, pair, modes)
    cells = []
    for p in ("ruxcel", pair):
        processes = [r for r in group if r["participant"] == p]
        if modes.get(p) and complete(processes, modes[p]):
            rows = processes[1:]
            cells.extend(
                [
                    modes[p],
                    _range(rows, "elapsed_ns", 10**6),
                    _range(rows, "peak_kib", 1024),
                    _range(rows, "size_bytes", 1),
                ]
            )
        else:
            passed = sum(
                r["phase"] == "measure"
                and r["status"] == "ok"
                and r["validation"] == "passed"
                for r in processes
            )
            cells.extend([modes.get(p) or "—", f"{passed}/5", "—", "—"])
    cells.append(f"{value:.3f}×" if value else "—")
    return cells


def combinations(
    meta: Record, rows: list[Record]
) -> Iterator[tuple[Record, list[Record]]]:
    pair = meta["pair"]
    plan = meta["selected"]
    if meta["inputs"] != plan[: len(meta["inputs"])]:
        raise ValueError("Pilot selection and main inputs differ")
    for i, assignment in enumerate(plan):
        current = [r for r in rows if r["job"] == i and r["phase"] != "prepare"]
        if (
            assignment["job"] != i
            or assignment["pair"] != pair
            or any(
                any(r[k] != v for k, v in assignment.items() if k != "modes")
                for r in current
            )
        ):
            raise ValueError("W1 input does not match the manifest")
        yield assignment, current


def report(openpyxl: str, xlsxwriter: str) -> str:
    """Rebuild the two independent W1 tables without invoking any writers."""
    lines = [
        "# W1 · Запись готовой матрицы в XLSX bytes",
        "",
        (
            "Время от создания книги до получения bytes. Прогрев исключён. "
            "Показаны медианы и границы пяти измерений. Пик RSS включает вход и нативные выделения."
        ),
        (
            "В последнем столбце время второй библиотеки разделено на время Ruxcel. "
            "Значение выше единицы означает меньшее время Ruxcel. При неполной проверке отношение пропущено."
        ),
        "",
    ]
    reference = None
    for series, pair in ((openpyxl, "openpyxl"), (xlsxwriter, "xlsxwriter")):
        meta, rows = load(series)
        if meta["stage"] != "main" or meta["pair"] != pair:
            raise ValueError(f"Expected a main series for {pair}")
        origin, pilots = load(meta["pilots"])
        if origin["stage"] != "pilot" or any(
            origin[k] != meta[k]
            for k in (
                "pair",
                "writer_sha256",
                "wheel_sha256",
                "versions",
                "generator",
                "sources_sha256",
            )
        ):
            raise ValueError(f"Unexpected pilot settings for {pair}")
        common = (
            meta["wheel_sha256"],
            meta["sources_sha256"],
            meta["generator"],
            meta["machine"]["python"],
            meta["threads_and_seed"],
            [
                (j["profile"], j["rows"], j["input_sha256"], j["cache_sha256"])
                for j in meta["selected"]
            ],
        )
        if reference is not None and common != reference:
            raise ValueError("The pairs use different inputs or environments")
        reference = common
        if len(meta["selected"]) != len(PROFILES) * len(SIZES):
            raise ValueError("Incomplete W1 plan")
        lines.extend(
            [
                f"## Ruxcel {meta['ruxcel']} и {pair} {meta['versions'][pair]}",
                "",
                f"Исходники `{meta['sources_sha256'][:12]}`, CPython {meta['machine']['python']}, генератор v{meta['generator']}.",
                (
                    f"[Команды и пропуски]({series}/summary.md) · [Среда]({series}/manifest.json) · "
                    f"[Процессы]({series}/raw.jsonl) · [Режимы на пилотах]({meta['pilots']}/summary.md)"
                ),
                "",
                f"| Профиль | Строк | Ruxcel | мс | МиБ | XLSX, байт | {pair} | мс | МиБ | XLSX, байт | Отношение |",
                "|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|",
            ]
        )
        for assignment, current in combinations(meta, rows):
            i = assignment["job"]
            pilot = origin["inputs"][i]
            trial = [r for r in pilots if r["job"] == i]
            expected = {p: choose(trial, p) for p in (pair, "ruxcel")}
            if assignment != {**pilot, "modes": expected}:
                raise ValueError("Main inputs or modes differ from pilot selection")
            columns = [
                assignment["profile"],
                str(assignment["rows"]),
                *result_cells(current, pair, expected),
            ]
            lines.append("| " + " | ".join(columns) + " |")
        lines.append("")
    lines.extend(
        [
            "## Пересчёт из исходных данных",
            "",
            "```bash",
            f"python3 benchmarks/run.py --report {openpyxl} {xlsxwriter}",
            "```",
        ]
    )
    return "\n".join(lines)


def summary(meta: Record, rows: list[Record]) -> None:
    series, pair, phase = meta["series"], meta["pair"], meta["stage"]
    lines = [
        f"# W1 · {series} · {phase}",
        "",
        f"Ruxcel {meta['ruxcel']} и {pair} {meta['versions'][pair]}, CPython {meta['machine']['python']}.",
        "[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).",
        "",
        "От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.",
        "Пик RSS включает загрузку входа и нативную память процесса до проверки.",
        "Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.",
        "",
    ]
    if pair == "xlsxwriter":
        lines[-2] = (
            "В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM."
        )
    if phase == "main":
        lines.extend(
            [
                f"[Пилоты](../{meta['pilots']}/summary.md). Один прогрев и пять измерений на участника.",
                "Показаны медиана и [min–max]. Последний столбец делит время аналога на время Ruxcel.",
                "Отношение доступно только для полностью проверенных пар с чередованием порядка.",
                "",
                f"| Профиль | Строк | Ruxcel | мс | МиБ | XLSX, байт | {pair} | мс | МиБ | XLSX, байт | Отношение |",
                "|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|",
            ]
        )
        for assignment, current in combinations(meta, rows):
            if not current:
                lines.append(
                    f"| {assignment['profile']} | {assignment['rows']} | Серия прервана до записи | — | — | — | — | — | — | — | — |"
                )
                continue
            columns = [
                assignment["profile"],
                str(assignment["rows"]),
                *result_cells(current, pair, assignment["modes"]),
            ]
            lines.append("| " + " | ".join(columns) + " |")
    else:
        lines.extend(
            [
                "Эти прогоны исключены из итоговой статистики.",
                "",
                "| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |",
                "|---|---:|---|---|---:|---:|---:|---|",
            ]
        )
        for r in rows:
            if r["phase"] == "prepare":
                continue
            elapsed = f"{r['elapsed_ns'] / 1e6:.3f}" if r["elapsed_ns"] else "—"
            peak = f"{r['peak_kib'] / 1024:.2f}" if r["peak_kib"] else "—"
            lines.append(
                f"| {r['profile']} | {r['rows']} | {r['participant']} | {r['mode']} | {elapsed} | {peak} | {r['size_bytes'] or '—'} | {r['status']} |"
            )
    lines += [
        f"\n- Процесс {r['order']} · {r['status']} · {r['reason']}"
        for r in rows
        if r["status"] != "ok"
    ]
    lines.extend(
        [
            "",
            "Для новых измерений укажите свободный ID серии.",
            "",
            "```bash",
            meta["command"],
            f"python benchmarks/run.py --summary {series}",
            "```",
            "",
        ]
    )
    (directory(series) / "summary.md").write_text("\n".join(lines))


def _plan(stage: str, pair: str, modes: Record) -> list[tuple[str, str, str, int]]:
    if stage == "main":
        return [
            (p, modes[p], "measure" if i else "warmup", i)
            for i in range(6)
            for p in alternating("ruxcel", pair, i)
        ]
    return [
        (p, MODES[p][i], stage, i)
        for i in range(max(len(MODES["ruxcel"]), len(MODES[pair])))
        for p in alternating("ruxcel", pair, i)
        if i < len(MODES[p])
    ]


def run(series: str, pair: str, wheel: Path, stage: str, pilots: str | None) -> None:
    python = python_for(pair)
    if Path(sys.prefix) != python.parent.parent:
        raise ValueError("Use the isolated interpreter for this pair")
    names = (pair, "et-xmlfile", "lxml") if pair == "openpyxl" else (pair,)
    versions = {name: version(name) for name in names}
    meta = start(series, wheel)
    meta.update(
        stage=stage,
        pair=pair,
        versions=versions,
        writer_sha256=source_digest(
            "benchmarks/common/cache.py",
            "benchmarks/common/data.py",
            "benchmarks/common/writer.py",
            "benchmarks/common/validate.py",
            f"benchmarks/{pair}/write_matrix.py",
            f"benchmarks/{pair}/requirements.txt",
        ),
        pilots=pilots,
        inputs=[],
        cache="Versioned JSONL with file and typed row SHA-256, OS cache not flushed",
        compression=f"Default Deflate, Python zlib {zlib.ZLIB_RUNTIME_VERSION}",
        temp="target/benchmark-cache",
        warmups=int(stage == "main"),
        repetitions=5 if stage == "main" else 0,
    )
    old: list[Record] = []
    if pilots:
        origin, old = load(pilots)
        if (
            origin["stage"] != "pilot"
            or origin["machine"]["python"] != meta["machine"]["python"]
            or any(
                origin[k] != meta[k]
                for k in (
                    "pair",
                    "wheel_sha256",
                    "writer_sha256",
                    "versions",
                    "generator",
                    "sources_sha256",
                )
            )
        ):
            raise ValueError("Pilot does not match the main run")
        meta["selected"] = [
            {
                **item,
                "modes": {
                    p: choose([r for r in old if r["job"] == item["job"]], p)
                    for p in ("ruxcel", pair)
                },
            }
            for item in origin["inputs"]
        ]
        if len(meta["selected"]) != len(PROFILES) * len(SIZES):
            raise ValueError("Incomplete pilot coverage")
        save(meta)
    control = stage == "check"
    order = 0
    failed = False
    try:
        for index, (profile, n) in enumerate(
            itertools.product(PROFILES, (16,) if control else SIZES)
        ):
            base: Record = {
                "case": "W1",
                "job": index,
                "rows": n,
                "columns": WIDTH,
                "pair": pair,
                "profile": profile,
                "control": control,
            }
            prep = {
                **base,
                "participant": "generator",
                "phase": "prepare",
                "mode": "prepare",
                "repeat": 0,
            }
            data = launch(python, prep)
            order += 1
            record(series, {**prep, "order": order}, data)
            if data["status"] != "ok":
                raise ValueError(f"Cache preparation failed: {data}")
            base.update(
                {
                    k: data[k]
                    for k in ("fixture", "input_sha256", "cache_sha256", "input_bytes")
                }
            )
            modes: Record = {}
            if pilots:
                selected = meta["selected"][index]
                if any(selected[k] != v for k, v in base.items()):
                    raise ValueError("Inputs differ from pilot")
                modes = selected["modes"]
            meta["inputs"].append({**base, "modes": modes})
            save(meta)
            if pilots and not all(modes.values()):
                order += 1
                record(
                    series,
                    {
                        **base,
                        "participant": "pair",
                        "phase": "skip",
                        "mode": "none",
                        "repeat": 0,
                        "order": order,
                    },
                    {
                        "status": "unsupported",
                        "reason": "No correct pilot mode, see pilot results",
                    },
                )
                failed = True
                continue
            references: dict[str, str] = {}
            for participant, mode, phase, repeat in _plan(stage, pair, modes):
                order += 1
                job = {
                    **base,
                    "participant": participant,
                    "mode": mode,
                    "phase": phase,
                    "repeat": repeat,
                    "order": order,
                }
                print(
                    series,
                    order,
                    n,
                    profile,
                    participant,
                    mode,
                    phase,
                    repeat,
                    flush=True,
                )
                if phase == "measure" and participant in references:
                    job["warmup_xml_sha256"] = references[participant]
                result = launch(python, job)
                if phase == "warmup" and result["status"] == "ok":
                    references[participant] = result["xml_sha256"]
                record(series, job, result)
                save(meta)
                if result["status"] != "ok":
                    print(result, flush=True)
                    failed = True
                    if participant == "ruxcel" and result["status"] == "incorrect":
                        raise SystemExit(INCORRECT_RUXCEL)
                    if stage == "main" and result["status"] in ("timeout", "oom"):
                        break
    finally:
        save(meta)
        if "raw_sha256" in meta:
            summary(*load(series))
    if failed:
        raise SystemExit(1)
