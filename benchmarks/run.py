"""Run reproducible Ruxcel series from the repository root, or rebuild a summary."""

import argparse
import itertools
import json
import subprocess
import sys
import zlib
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from common.data import WIDTH, matrix, matrix_hash
from common.series import (
    CACHE,
    Record,
    directory,
    launch,
    load,
    record,
    save,
    sha256,
    start,
)

PROFILES = ("numbers", "mixed")


def worker(job: Record) -> Record:
    if job["case"] == "O09":
        from internal.matrix_stages import run as profile_matrix

        return profile_matrix(job)
    if job["case"] == "I4":
        from internal.scalar import run as scalar

        return scalar(job, CACHE)
    if job["case"] == "I5":
        from internal.multisheet import run as multisheet

        return multisheet(job, CACHE)
    if job["case"] in ("I6", "I7"):
        from internal.structural import run as structural

        return structural(job)
    if job["case"] == "O14":
        from internal.write_memory import run as write_memory

        return write_memory(job, CACHE)
    if job["case"] == "O13":
        from internal.read_memory import run as read_memory

        return read_memory(job, CACHE)
    if job["case"] == "cache":
        from internal.preparation import run as time_cache

        return time_cache(job)
    if job["case"] == "W1":
        from common.pairs import worker as write

        return write(job)
    if job["case"] == "I2":
        from internal.streaming import run as scan

        return scan(
            job["profile"],
            CACHE / job["fixture"],
            job["source"],
            job["metadata"],
            job["batch_size"],
            job["early"],
        )
    from internal.materialization import run

    return run(job["profile"], job["mode"])


def baselines(cases: list[str], variant: str | None) -> list[Record]:
    jobs: list[Record] = []
    if "I4" in cases and variant in ("new", "edit"):
        from internal.scalar import jobs as scalar_jobs

        jobs.extend(scalar_jobs(CACHE, variant))
    if "I5" in cases and variant in ("control", "normal", "stress"):
        from internal.multisheet import jobs as multisheet_jobs

        jobs.extend(multisheet_jobs(CACHE, variant))
    for case in cases:
        if case in ("I6", "I7"):
            from internal.structural import jobs as structural_jobs

            jobs.extend(structural_jobs(case))
    if "O09" in cases:
        from internal.matrix_stages import jobs as matrix_jobs

        jobs.extend(matrix_jobs())
    if "O14" in cases:
        from internal.write_memory import jobs as write_jobs

        jobs.extend(write_jobs(CACHE))
    if "O13" in cases:
        from internal.read_memory import jobs as read_jobs

        jobs.extend(read_jobs(CACHE, split=variant == "split"))
    if "cache" in cases:
        from internal.preparation import jobs as cache_jobs

        jobs.extend(cache_jobs())
    for case, profile in itertools.product(
        [c for c in cases if c in ("I1", "I2", "I3")], PROFILES
    ):
        common: Record = {
            "pair": None,
            "participant": "ruxcel",
            "case": case,
            "profile": profile,
            "rows": 10_000 if case == "I2" else 1_000,
            "columns": WIDTH,
        }
        if case == "I2":
            from internal.streaming import prepare

            path = prepare(profile, CACHE)
            digest = sha256(path)
            for source, metadata, size, early in itertools.product(
                ("path", "bytes"), (False, True), (1, 1000), (True, False)
            ):
                jobs.append(
                    {
                        **common,
                        "mode": "first" if early else "full",
                        "source": source,
                        "metadata": metadata,
                        "batch_size": size,
                        "early": early,
                        "fixture": str(path.relative_to(CACHE)),
                        "input_sha256": digest,
                        "input_bytes": path.stat().st_size,
                    }
                )
        else:
            digest = matrix_hash(matrix(profile, common["rows"]))
            for mode in ("commit", "inside", "outside") if case == "I1" else ("write",):
                jobs.append({**common, "mode": mode, "input_sha256": digest})
    return jobs


def metric(rows: list[Record], field: str, divisor: int) -> str:
    values = [row[field] / divisor for row in rows]
    return f"{median(values):.3f} [{min(values):.3f}–{max(values):.3f}]"


def summary(series: str) -> None:
    meta, rows = load(series)
    if "pair" in meta:
        from common.pairs import summary as pair_summary

        pair_summary(meta, rows)
        return
    lines = [
        f"# Ruxcel {meta['ruxcel']} · {series}",
        "",
        (
            f"Исходники `{meta['sources_sha256'][:12]}`, Linux {meta['machine']['arch']}, "
            f"CPython {meta['machine']['python']}. [Среда](manifest.json) · [Процессы](raw.jsonl)."
        ),
        "",
        (
            "В каждом сценарии один прогрев и пять отдельных процессов для измерений. "
            "Показаны медиана и [min–max]. RSS включает подготовку и нативную память до проверки. "
            "Неполные серии исключены из статистики. Приёмка в Excel отложена."
        ),
        "",
        (
            "I1 и I3 используют готовую матрицу 1 000 × 20. В I1 измерены commit и первое чтение "
            "A1 внутри блока или U1 вне блока. В I3 измерено создание книги, запись и получение bytes."
        ),
        "",
        (
            "В I2 вход 10 000 × 20 с пропусками и ссылкой. Отсчёт начинается перед scan_batches. "
            "first завершается при доступе к rows[0], full потребляет весь отдельный поток. "
            "Сверка SHA-256 перед чтением может прогреть файловый кеш ОС."
        ),
        "",
        (
            "| Сценарий | Данные | Режим | Вход | Metadata | Порция | Успех | Время, мс | "
            "Первая строка, мс | RSS до, МиБ | Пик, МиБ | XLSX, байт |"
        ),
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if meta.get("cases") == ["O13"]:
        lines[6:10] = [
            (
                "Лист Data содержит P3. На Pad одна ячейка и отступ в XML для измерения влияния размера ZIP. "
                "Во входе указаны число строк, сжатие Pad, размер отступа в МиБ и источник. "
                "SHA-256 перед проверкой может прогреть файловый кеш ОС."
            ),
            "",
            (
                "Открытие измерено до возврата книги или сканера. Время первой строки включает получение её типизированных значений. "
                "Полный проход включает построчный SHA-256. В first время остановлено на первой строке. "
                "В reject проверяется ожидаемый отказ по коэффициенту сжатия. RSS после освобождения учитывает входные bytes, "
                "если они были у вызывающего кода."
            ),
            "",
        ]
        if any("-split-" in job["label"] for job in meta["jobs"]):
            lines[6] = (
                "Контроль памяти архива. В Data числа P3, в 12 соседних листах по одному числу "
                "и 1 МиБ пробелов в XML без сжатия. Каждый Pad проверен после таймера. "
                "SHA-256 до запуска может прогреть файловый кеш ОС."
            )
    if meta.get("cases") == ["cache"]:
        lines[6:10] = [
            (
                "Подготовка матрицы 10 000 × 20 без записи XLSX. Generate включает генерацию и хеширование строк. "
                "Reload включает восстановление из локального JSONL и проверку обоих хешей. Файловый кеш ОС не очищался."
            ),
            "",
        ]
    extra = {}
    if "I4" in meta.get("cases", []):
        lines[6:10] = [
            (
                "I4. Текст в A1:A1000. Создание или открытие и подготовка входа завершены до таймера. "
                "Время включает запись и получение bytes. Дополнительно показан участок до вызова to_bytes."
            ),
            "",
        ]
        extra["write_ns"] = ("Запись, мс", 10**6)
    if "I5" in meta.get("cases", []):
        lines[6:10] = [
            (
                "I5. Три листа Data1–Data3, измерены открытие и сохранение в новый файл. "
                "Для save_edit до замера изменена только Data2!A3. SHA-256 исходника прогревает файловый кеш. "
                "Все распакованные части сверены с эталоном. Результаты save при прогреве также переоткрыты."
            ),
            "",
        ]
    structural = any(c in meta.get("cases", []) for c in ("I6", "I7"))
    reliable_peak = not structural or all(
        r.get("peak_source") == "VmHWM" for r in rows if r["status"] == "ok"
    )
    if structural:
        lines[6:10] = [
            (
                "I6. 24 одиночные вставки с commit или одна вставка count=24 и commit. "
                "Пик включает подготовку. Проверены контрольные суммы до и после XLSX."
            ),
            "",
            (
                "I7. Измерен Template.render. Пик сброшен после compile. Проверены 32 слота, "
                "стиль, нетронутый лист, исходный шаблон и повторное открытие XLSX."
            ),
            "",
        ]
        if not reliable_peak:
            lines[6:6] = [
                (
                    "Пик RSS исключён из этой сводки. В raw сохранён ru_maxrss, "
                    "который может включать память родительского процесса до exec."
                ),
                "",
            ]
    if "O09" in meta.get("cases", []):
        lines[6:10] = [
            (
                "Диагностика W1 на 2 000 × 20. Создание книги и листа входит в полное время. "
                "Запись включает вызов write_matrix и подготовку порций. Commit вызван явно перед "
                "to_bytes, у chunks — после каждой тысячи строк. Сравнения библиотек на этом входе нет."
            ),
            "",
        ]
        extra.update(
            {
                "write_ns": ("Запись, мс", 10**6),
                "commit_ns": ("Commit, мс", 10**6),
                "output_ns": ("Вывод, мс", 10**6),
            }
        )
        if meta.get("diagnostic_only"):
            lines[6:6] = [
                (
                    "Диагностическая сборка с Instant внутри Rust. "
                    "Разбивка помогает выбрать участки для экспериментов. "
                    "Внешнее время этой сборки нельзя сопоставлять с W1. "
                    "Построение заполняет rust_xlsxwriter, ZIP включает save_to_writer и завершение архива, "
                    "финализация включает изменение XML и переупаковку. Метки времени выводились в stderr."
                ),
                "",
            ]
            extra.update(
                {
                    "copy_ns": ("Копия, мс", 10**6),
                    "validate_ns": ("Проверка, мс", 10**6),
                    "build_ns": ("Построение, мс", 10**6),
                    "package_ns": ("ZIP, мс", 10**6),
                    "errors_ns": ("Ошибки, мс", 10**6),
                    "finalize_ns": ("Финализация, мс", 10**6),
                }
            )
    if "O14" in meta.get("cases", []):
        lines[6:10] = [
            (
                "O14. Полное время включает создание или открытие, правку, commit и выдачу результата. "
                "Path и bytes обозначают способ вывода. Пик выделенных дисковых блоков в папке вывода "
                "измерен каждые 10 мс и после выхода. Кратковременные пики могут быть выше. "
                "Все результаты проверены вне измерения."
            ),
            "",
        ]
        extra.update(
            {
                "build_ns": ("Создание, мс", 10**6),
                "open_ns": ("Открытие, мс", 10**6),
                "edit_ns": ("Правка, мс", 10**6),
                "commit_ns": ("Commit, мс", 10**6),
                "output_ns": ("Вывод, мс", 10**6),
                "rss_ready_kib": ("До вывода, МиБ", 1024),
                "rss_output_kib": ("После вывода, МиБ", 1024),
                "disk_peak_bytes": ("Диск, МиБ", 1024**2),
            }
        )

    if "O13" in meta.get("cases", []):
        extra.update(
            {
                "open_ns": ("Открытие, мс", 10**6),
                "rss_open_kib": ("После открытия, МиБ", 1024),
                "rss_first_kib": ("Первая строка, МиБ", 1024),
                "rss_released_kib": ("После закрытия, МиБ", 1024),
                "rss_final_kib": ("После освобождения входа, МиБ", 1024),
            }
        )
    for name, _ in extra.values():
        lines[-2] += f" {name} |"
        lines[-1] += "---:|"
    for index, job in enumerate(meta["jobs"]):
        group = [r for r in rows if r["job"] == index]
        valid = [r for r in group if r["status"] == "ok" and r["phase"] == "measure"]
        good = (
            len(valid) == 5
            and len(group) == 6
            and all(r["status"] == "ok" for r in group)
        )
        label = [
            job["case"],
            job["profile"],
            job["mode"],
            job.get("label", job.get("source", "—")),
            str(job.get("metadata", "—")),
            str(job.get("batch_size", "—")),
            f"{len(valid)}/5",
        ]
        measures = [
            metric(valid, key, scale)
            if good
            and valid[0].get(key) is not None
            and (key != "peak_kib" or reliable_peak)
            else "—"
            for key, scale in (
                ("elapsed_ns", 10**6),
                ("first_ns", 10**6),
                ("rss_kib", 1024),
                ("peak_kib", 1024),
            )
        ]
        size = (
            metric(valid, "size_bytes", 1) if good and valid[0]["size_bytes"] else "—"
        )
        measures.append(size)
        for key, (_, scale) in extra.items():
            measures.append(
                metric(valid, key, scale)
                if good and valid[0].get(key) is not None
                else "—"
            )
        lines.append("| " + " | ".join([*label, *measures]) + " |")
    for row in rows:
        if row["status"] != "ok":
            lines.append(
                f"\n- Процесс {row['order']} · {row['status']} · {row['reason']}"
            )
    lines.extend(
        [
            "",
            "## Воспроизведение",
            "",
            (
                "Из корня в окружении с проверенным release wheel. "
                "Для новых измерений укажите свободный ID серии."
            ),
            "",
            "```bash",
            meta["command"],
            f"python benchmarks/run.py --summary {series}",
            "```",
            "",
        ]
    )
    (directory(series) / "summary.md").write_text("\n".join(lines))


def run_internal(job: Record, repetition: int) -> Record:
    python = Path(sys.executable)
    if job["case"] in ("I5", "O14"):
        with TemporaryDirectory(dir=CACHE) as output:
            result = launch(
                python,
                {**job, "output_dir": Path(output).name, "reopen": repetition == 0},
            )
    else:
        result = launch(python, job)
    if (
        result["status"] == "ok"
        and job["case"] == "I6"
        and result["digest"] != result["xlsx_digest"]
    ):
        result.update(
            status="incorrect", reason="I6 XLSX digest mismatch", validation="failed"
        )
    return result


def repeat_jobs(
    meta: Record, jobs: list[Record], origin: str, selection: list[int] | None
) -> list[Record]:
    """Reuse a recorded design. The two wheels still run in fresh processes."""
    baseline, _ = load(origin)
    for field in ("generator", "threads_and_seed", "rss_limit_kib", "timeout_s"):
        if baseline[field] != meta[field]:
            raise ValueError(f"Different benchmark settings: {field}")
    if baseline["machine"]["python"] != meta["machine"]["python"]:
        raise ValueError("Python does not match the baseline")
    if baseline.get("jobs") != jobs:
        raise ValueError("Input definitions differ from the baseline")
    if selection is None:
        selection = list(range(len(jobs)))
    if (
        not selection
        or len(set(selection)) != len(selection)
        or any(i < 0 or i >= len(jobs) for i in selection)
    ):
        raise ValueError("Invalid job selection")
    meta.update(reference=origin, reference_jobs=selection)
    if baseline["wheel_sha256"] == meta["wheel_sha256"]:
        # The old wheel can be sampled again while the tree holds the candidate.
        meta["working_sources_sha256"] = meta["sources_sha256"]
        meta["sources_sha256"] = baseline["sources_sha256"]
        meta["commit"] = baseline["commit"]
    return [jobs[i] for i in selection]


def run_baselines(
    series: str,
    cases: list[str],
    wheel: Path,
    variant: str | None = None,
    origin: str | None = None,
    selection: list[int] | None = None,
) -> None:
    meta = start(series, wheel)
    jobs = baselines(cases, variant)
    if origin:
        jobs = repeat_jobs(meta, jobs, origin, selection)
    meta.update(
        jobs=jobs,
        cases=cases,
        cache="SHA-256 before every path or bytes scan, OS cache not flushed",
        i2_input={
            "compression": f"zipfile.ZIP_DEFLATED default zlib {zlib.ZLIB_RUNTIME_VERSION}",
            "gaps": [2, 1000, 1001, 9999],
            "link": "T1 https://example.com Details",
            "zip_date": "1980-01-01",
            "core_time": "2000-01-01T00:00:00Z",
        },
    )
    if "I2" not in cases:
        del meta["i2_input"]
    save(meta)
    failed = False
    fingerprints: dict[str, str] = {}
    try:
        for index, job in enumerate(jobs):
            print(
                index + 1,
                "/",
                len(jobs),
                job["case"],
                job["profile"],
                job["mode"],
                flush=True,
            )
            for repetition in range(6):
                entry = {
                    **job,
                    "job": index,
                    "order": index * 6 + repetition + 1,
                    "phase": "warmup" if repetition == 0 else "measure",
                    "repeat": repetition,
                }
                if "fixture" in job and sha256(CACHE / job["fixture"]) != job.get(
                    "cache_sha256", job["input_sha256"]
                ):
                    raise ValueError(
                        f"Input changed during measurement: {job['fixture']}"
                    )
                result = run_internal(job, repetition)
                if job["case"] in ("I4", "I6") and result["status"] == "ok":
                    fingerprint = result[
                        "digest" if job["case"] == "I6" else "styles_sha256"
                    ]
                    if (
                        fingerprints.setdefault(job["input_sha256"], fingerprint)
                        != fingerprint
                    ):
                        result.update(
                            status="incorrect",
                            reason="Different results across modes",
                            validation="failed",
                        )
                record(series, entry, result)
                if repetition == 5:
                    save(meta)
                if result["status"] != "ok":
                    print(result, flush=True)
                    failed = True
                    if result["status"] == "incorrect":
                        raise ValueError(
                            "Check correctness before measuring this case again"
                        )
                    break
    finally:
        save(meta)
        if "raw_sha256" in meta:
            summary(series)
    if failed:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        nargs="+",
        choices=(
            "I1",
            "I2",
            "I3",
            "I4",
            "I5",
            "I6",
            "I7",
            "W1",
            "cache",
            "O09",
            "O13",
            "O14",
        ),
    )
    pairs = parser.add_mutually_exclusive_group()
    pairs.add_argument("--pair", choices=("openpyxl", "xlsxwriter"))
    pairs.add_argument("--all-pairs", action="store_true")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--check", action="store_true")
    stage.add_argument("--pilot", action="store_true")
    stage.add_argument("--from-pilot")
    parser.add_argument(
        "--variant", choices=("new", "edit", "control", "normal", "stress", "split")
    )
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--summary")
    parser.add_argument(
        "--report",
        nargs=2,
        metavar=("OPENPYXL", "XLSXWRITER"),
        help="Rebuild the combined W1 Markdown on stdout",
    )
    parser.add_argument(
        "--reference", help="Prior internal series ID with the same inputs"
    )
    parser.add_argument(
        "--jobs", nargs="+", type=int, help="Zero-based job indices in that series"
    )
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.jobs and not args.reference:
        parser.error("--jobs needs --reference")
    if args.reference and (
        not args.case or "W1" in args.case or args.summary or args.worker
    ):
        parser.error("--reference is only for internal samples")
    if args.worker:
        job = json.loads(args.worker)
        try:
            result = worker(job)
            # Inspect the loaded extension only after timing and peak RSS sampling.
            extension = sys.modules.get("ruxcel.ruxcel")
            if extension is not None and extension.__file__:
                result["extension_sha256"] = sha256(Path(extension.__file__))
            if (
                "input_sha256" in job
                and result.get("input_sha256", job["input_sha256"])
                != job["input_sha256"]
            ):
                raise ValueError("Worker input digest mismatch")
            print(json.dumps({"status": "ok", "validation": "passed", **result}))
        except (AssertionError, ValueError) as error:
            print(
                json.dumps(
                    {
                        "status": "incorrect",
                        "reason": repr(error),
                        "validation": "failed",
                    }
                )
            )
        except MemoryError:
            print(json.dumps({"status": "oom", "reason": "MemoryError"}))
    elif args.report:
        from common.pairs import report

        print(report(*args.report))
    elif args.summary:
        summary(args.summary)
    elif args.case == ["W1"] and args.series and args.wheel and args.all_pairs:
        from common.pairs import INCORRECT_RUXCEL, python_for

        failures = []
        for pair in ("openpyxl", "xlsxwriter"):
            if not python_for(pair).is_file():
                parser.error(f"Missing environment for {pair}")
        for pair in ("openpyxl", "xlsxwriter"):
            flags = [
                str(python_for(pair)),
                sys.argv[0],
                "--case",
                "W1",
                "--pair",
                pair,
                "--wheel",
                str(args.wheel),
                "--series",
                f"{args.series}-{pair}",
            ]
            if args.from_pilot:
                flags.extend(["--from-pilot", f"{args.from_pilot}-{pair}"])
            elif args.check or args.pilot:
                flags.append("--check" if args.check else "--pilot")
            else:
                parser.error("Choose --check, --pilot or --from-pilot ID")
            status = subprocess.call(flags)
            if status == INCORRECT_RUXCEL:
                raise SystemExit(f"Incorrect Ruxcel result in {pair}, stopping W1")
            if status:
                failures.append(pair)
        if failures:
            raise SystemExit(f"Failed pairs: {failures}")
    elif args.case == ["W1"] and args.series and args.wheel and args.pair:
        from common.pairs import python_for, run

        if not (args.check or args.pilot or args.from_pilot):
            parser.error("W1 requires --check, --pilot or --from-pilot ID")
        python = python_for(args.pair)
        if Path(sys.prefix) != python.parent.parent:
            raise SystemExit(subprocess.call([str(python), *sys.argv]))
        run(
            args.series,
            args.pair,
            args.wheel,
            "check" if args.check else "pilot" if args.pilot else "main",
            args.from_pilot,
        )
    elif args.case and (
        "W1" in args.case or args.pair or args.pilot or args.check or args.from_pilot
    ):
        parser.error("Use --case W1 --pair NAME --series ID --wheel PATH")
    elif args.series and args.wheel and args.case:
        if set(args.case) <= {"I1", "I2", "I3"} or set(args.case) <= {"I6", "I7"}:
            allowed: tuple[str | None, ...] = (None,)
        elif args.case == ["I4"]:
            allowed = ("new", "edit")
        elif args.case == ["I5"]:
            allowed = ("control", "normal", "stress")
        elif args.case == ["O13"]:
            allowed = (None, "split")
        elif len(args.case) == 1:
            allowed = (None,)
        else:
            parser.error("Use separate series for distinct workloads")
        if args.variant not in allowed:
            parser.error(f"Expected --variant from {allowed}")
        run_baselines(
            args.series, args.case, args.wheel, args.variant, args.reference, args.jobs
        )
    else:
        parser.error("Provide --summary ID or --series ID --wheel PATH --case I1 I2 I3")


if __name__ == "__main__":
    main()
