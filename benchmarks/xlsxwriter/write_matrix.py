from collections.abc import Callable
from datetime import date, datetime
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
    if participant != "xlsxwriter" or mode not in (
        "normal",
        "constant_memory",
        "in_memory",
    ):
        raise ValueError(f"Unknown W1 participant or mode {participant}/{mode}")

    xlsxwriter = import_module("xlsxwriter")
    # XlsxWriter disables constant_memory when in_memory is enabled.
    options = {
        "constant_memory": mode == "constant_memory",
        "in_memory": mode == "in_memory",
    }

    def write(rows: list[list[object]]) -> bytes:
        with BytesIO() as output:
            with xlsxwriter.Workbook(output, options) as workbook:
                sheet = workbook.add_worksheet("Data")
                # write_string preserves empty text, literal formulas and URLs.
                writers: dict[
                    type[object], tuple[Callable[[int, int, object, object], int], object]
                ] = {
                    int: (sheet.write_number, None),
                    str: (sheet.write_string, None),
                }
                if profile == "mixed":
                    day = workbook.add_format({"num_format": "yyyy-mm-dd"})
                    timestamp = workbook.add_format({"num_format": "yyyy-mm-dd hh:mm:ss"})
                    writers.update(
                        {
                            bool: (sheet.write_boolean, None),
                            date: (sheet.write_datetime, day),
                            datetime: (sheet.write_datetime, timestamp),
                            type(None): (sheet.write_blank, None),
                        }
                    )

                for row_index, row in enumerate(rows):
                    for column, value in enumerate(row):
                        method, style = writers[type(value)]
                        status = method(row_index, column, value, style)
                        if status != 0:
                            raise ValueError(
                                f"XlsxWriter returned {status} at row {row_index + 1}, "
                                f"column {column + 1}"
                            )
            return output.getvalue()

    return write
