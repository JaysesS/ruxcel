from contextlib import closing
from importlib import import_module
from io import BytesIO

from common.data import PROFILES
from common.writer import Writer, prepare_ruxcel


def prepare_writer(participant: str, mode: str, profile: str) -> Writer:
    """Import only the selected W1 participant before starting the timer."""
    if profile not in PROFILES:
        raise ValueError(f"Unknown W1 profile {profile}")
    if participant == "ruxcel":
        return prepare_ruxcel(mode)
    if participant != "openpyxl" or mode not in ("normal", "write_only"):
        raise ValueError(f"Unknown W1 participant or mode {participant}/{mode}")

    openpyxl = import_module("openpyxl")
    rich_text = import_module("openpyxl.cell.rich_text")
    write_only = mode == "write_only"

    def write(rows: list[list[object]]) -> bytes:
        with (
            closing(openpyxl.Workbook(write_only=write_only)) as workbook,
            BytesIO() as output,
        ):
            if write_only:
                sheet = workbook.create_sheet("Data")
            else:
                sheet = workbook.active
                sheet.title = "Data"

            append = sheet.append
            if profile == "mixed":
                # One unformatted text run preserves empty and formula-like strings.
                empty = rich_text.CellRichText([""])
                for row in rows:
                    values = row.copy()
                    for column, value in enumerate(row):
                        if not isinstance(value, str):
                            continue
                        if not value:
                            values[column] = empty
                        elif value.startswith("="):
                            values[column] = rich_text.CellRichText([value])
                    append(values)
            else:
                for row in rows:
                    append(row)
            workbook.save(output)
            return output.getvalue()

    return write
