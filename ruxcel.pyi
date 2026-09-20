from collections.abc import Buffer, Iterable, Mapping
from datetime import date as _date
from datetime import datetime as _datetime
from datetime import time as _time
from enum import Enum
from os import PathLike
from typing import Literal, Self, overload

from pandas import DataFrame as _PandasDataFrame
from polars import DataFrame as _PolarsDataFrame
from pyarrow import RecordBatch as _RecordBatch
from pyarrow import Table as _ArrowTable

type _Path = str | PathLike[str]
type _Scalar = str | int | float | bool | None
type _DataFrame = _ArrowTable | _RecordBatch | _PandasDataFrame | _PolarsDataFrame

__version__: str


class CellType(Enum):
    EMPTY = "EMPTY"
    TEXT = "TEXT"
    NUMBER = "NUMBER"
    BOOLEAN = "BOOLEAN"
    DATE = "DATE"
    DATETIME = "DATETIME"
    FORMULA = "FORMULA"
    LINK = "LINK"
    ERROR = "ERROR"


class ExcelError(Enum):
    NULL = "#NULL!"
    DIV0 = "#DIV/0!"
    VALUE = "#VALUE!"
    REF = "#REF!"
    NAME = "#NAME?"
    NUM = "#NUM!"
    NA = "#N/A"


class Formula:
    @property
    def expression(self) -> str: ...
    @property
    def cached_value(self) -> str | int | float | bool | ExcelError | None: ...
    @property
    def has_cached_value(self) -> bool: ...


class Link:
    def __init__(self, url: str, display_text: str | None = None) -> None: ...
    @property
    def url(self) -> str: ...
    @property
    def display_text(self) -> str | None: ...


class LoadLimits:
    def __init__(
        self,
        *,
        max_compressed_bytes: int = 100 * 1024 * 1024,
        max_uncompressed_bytes: int = 1024 * 1024 * 1024,
        max_compression_ratio: int = 100,
        max_xml_depth: int = 128,
    ) -> None: ...


class OpenOptions:
    def __init__(
        self,
        warn_on_unsupported_artifacts: bool = True,
        load_limits: LoadLimits | None = None,
    ) -> None: ...


class WorkbookDefaults:
    def __init__(
        self,
        timezone: str = "UTC",
        number: str = "General",
        money: str = "$#,##0.00",
        percent: str = "0.00%",
        date: str = "yyyy-mm-dd",
        datetime: str = "yyyy-mm-dd hh:mm:ss",
        time: str = "hh:mm:ss",
    ) -> None: ...


class BatchConfig:
    def __init__(
        self,
        start_row: int = 1,
        start_column: str | None = None,
        *,
        end_column: str,
        batch_size: int = 1000,
        metadata: bool = False,
    ) -> None: ...


class BatchCell:
    @property
    def value(self) -> str: ...
    @property
    def type(self) -> CellType: ...
    @property
    def number(self) -> float: ...
    @property
    def boolean(self) -> bool: ...
    @property
    def date(self) -> _date: ...
    @property
    def datetime(self) -> _datetime: ...
    @property
    def formula(self) -> str: ...
    @property
    def cached_value(self) -> str: ...
    @property
    def has_cached_value(self) -> bool: ...
    @property
    def link(self) -> Link: ...
    @property
    def error(self) -> ExcelError: ...


class RowBatch:
    @property
    def start_row(self) -> int: ...
    @property
    def rows(self) -> tuple[tuple[BatchCell, ...], ...]: ...


class BatchScanner:
    def __enter__(self) -> Self: ...
    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None: ...
    def __iter__(self) -> BatchScanner: ...
    def __next__(self) -> RowBatch: ...
    def close(self) -> None: ...


def scan_batches(
    source: bytes | _Path,
    *,
    sheet: str,
    config: BatchConfig,
) -> BatchScanner: ...


class Font:
    def __init__(
        self,
        *,
        bold: bool | None = ...,
        color: str | None = ...,
    ) -> None: ...

    @property
    def bold(self) -> bool | None: ...

    @property
    def color(self) -> str | None: ...


class Style:
    def __init__(
        self,
        *,
        number_format: str | None = ...,
        font: Font | None = ...,
    ) -> None: ...

    @property
    def number_format(self) -> str | None: ...

    @property
    def font(self) -> Font | None: ...

    def apply(self, patch: Style) -> Style: ...


class TableSpec:
    def __init__(
        self,
        headers: list[str] | None = None,
        header_first_row: bool = False,
        name: str | None = None,
        style: str | None = None,
        totals: Mapping[str, str] | None = None,
        range: str | None = None,
        sort_by: Iterable[SortKey] | None = None,
    ) -> None: ...

    @property
    def headers(self) -> list[str] | None: ...
    @headers.setter
    def headers(self, value: list[str] | None) -> None: ...
    @property
    def header_first_row(self) -> bool: ...
    @property
    def name(self) -> str | None: ...
    @name.setter
    def name(self, value: str | None) -> None: ...
    @property
    def style(self) -> str | None: ...
    @style.setter
    def style(self, value: str | None) -> None: ...
    @property
    def totals(self) -> Mapping[str, str] | None: ...
    @totals.setter
    def totals(self, value: Mapping[str, str] | None) -> None: ...
    @property
    def range(self) -> str | None: ...
    @range.setter
    def range(self, value: str | None) -> None: ...
    @property
    def sort_by(self) -> list[SortKey]: ...
    @sort_by.setter
    def sort_by(self, value: Iterable[SortKey]) -> None: ...


class SortKey:
    def __init__(self, column: str, descending: bool = False) -> None: ...
    @property
    def column(self) -> str: ...
    @property
    def descending(self) -> bool: ...


class ExcelTable:
    @property
    def name(self) -> str: ...
    @property
    def spec(self) -> TableSpec: ...
    @property
    def top_left(self) -> Cell: ...
    def apply_spec(self, spec: TableSpec) -> None: ...


class Workbook:
    @classmethod
    def new(
        cls,
        named_styles: Mapping[str, Style] | None = None,
        *,
        defaults: WorkbookDefaults | None = None,
    ) -> Workbook: ...

    @classmethod
    def open_read_bytes(
        cls, bytes: bytes, options: OpenOptions | None = None
    ) -> ReadWorkbook: ...

    @classmethod
    def open_read(cls, path: _Path, options: OpenOptions | None = None) -> ReadWorkbook: ...

    @classmethod
    def open_edit_bytes(
        cls,
        bytes: bytes,
        options: OpenOptions | None = None,
    ) -> Workbook: ...

    @classmethod
    def open_edit(
        cls,
        path: _Path,
        options: OpenOptions | None = None,
    ) -> Workbook: ...

    def add_worksheet(self, name: str) -> Worksheet: ...
    def worksheet(self, name: str) -> Worksheet: ...
    def to_bytes(self) -> bytes: ...
    def save(self, path: _Path) -> None: ...
    def commit(self) -> None: ...


class Template:
    @classmethod
    def compile(cls, workbook: Workbook) -> Template: ...
    def render(self, context: Mapping[str, object]) -> Workbook: ...


class ReadWorkbook:
    def worksheet(self, name: str) -> Worksheet: ...


class Worksheet:
    @property
    def name(self) -> str: ...

    def set_named_style(self, address: str, name: str) -> None: ...
    def set_column_width(self, column: str, width: float) -> None: ...
    def set_row_height(self, row: int, height: float) -> None: ...
    def freeze_panes(self, rows: int, columns: int) -> None: ...
    def column_width(self, column: str) -> float | None: ...
    def row_height(self, row: int) -> float | None: ...
    def frozen_panes(self) -> tuple[int, int] | None: ...
    def insert_rows(
        self, row: int, count: int = 1, format_from: Literal["above", "below"] = "above"
    ) -> None: ...
    def add_table(self, range: str, spec: TableSpec) -> ExcelTable: ...
    def tables(self) -> list[ExcelTable]: ...
    def table(self, name: str) -> ExcelTable: ...
    def merge(self, range: str) -> None: ...
    def unmerge(self, range: str) -> None: ...
    def clear(self) -> None: ...
    def range(self, address: str) -> Range: ...
    def fill_range(self, address: str, value: _Scalar) -> None: ...
    def cell(self, address: str) -> Cell: ...

    @overload
    def write(self, address: str, *, text: str | None, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, number: float | None, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, money: float, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, percent: float, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, boolean: bool | None, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, blank: Literal[True], style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, date: _date | None, style: Style = ...) -> None: ...
    @overload
    def write(
        self,
        address: str,
        *,
        datetime: _datetime | None,
        style: Style = ...,
    ) -> None: ...
    @overload
    def write(self, address: str, *, time: _time | None, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, formula: str | None, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, link: str | Link | None, style: Style = ...) -> None: ...
    @overload
    def write(
        self,
        address: str,
        *,
        error: ExcelError | None,
        style: Style = ...,
    ) -> None: ...

    def write_row(self, address: str, values: Iterable[_Scalar]) -> None: ...
    def write_column(self, address: str, values: Iterable[_Scalar]) -> None: ...
    @overload
    def write_matrix(
        self,
        address: str,
        values: Iterable[Iterable[_Scalar]] | Buffer,
        table: TableSpec,
    ) -> ExcelTable: ...
    @overload
    def write_matrix(
        self,
        address: str,
        values: Iterable[Iterable[_Scalar]] | Buffer,
        table: None = None,
    ) -> None: ...
    @overload
    def write_dataframe(
        self, address: str, values: _DataFrame, table: TableSpec
    ) -> ExcelTable: ...
    @overload
    def write_dataframe(
        self, address: str, values: _DataFrame, table: None = None
    ) -> None: ...


class Range:
    def fill(self, value: _Scalar) -> None: ...
    def clear(self) -> None: ...
    def set_style(self, style: Style) -> None: ...
    def patch_style(self, style: Style) -> None: ...


class Cell:
    @property
    def value(self) -> str: ...

    @property
    def style(self) -> Style: ...

    @property
    def type(self) -> CellType: ...

    @property
    def number(self) -> float: ...

    @property
    def boolean(self) -> bool: ...

    @property
    def date(self) -> _date: ...

    @property
    def datetime(self) -> _datetime: ...

    @property
    def formula(self) -> Formula: ...

    @property
    def link(self) -> Link: ...

    @property
    def error(self) -> ExcelError: ...

    def set_style(self, style: Style) -> None: ...
    def patch_style(self, style: Style) -> None: ...
    def set_named_style(self, name: str) -> None: ...
    def clear(self) -> None: ...
