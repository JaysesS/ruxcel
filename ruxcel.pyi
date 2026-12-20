from collections.abc import Buffer, Iterable, Mapping
from datetime import date as _date
from datetime import datetime as _datetime
from datetime import time as _time
from decimal import Decimal
from enum import Enum
from os import PathLike
from typing import Literal, Protocol, Self, final, overload, override

from pandas import DataFrame as _PandasDataFrame
from polars import DataFrame as _PolarsDataFrame
from pyarrow import RecordBatch as _RecordBatch
from pyarrow import Table as _ArrowTable

type _Path = str | PathLike[str]
type _DataFrame = _ArrowTable | _RecordBatch | _PandasDataFrame | _PolarsDataFrame

__all__ = [
    "UNSET",
    "Alignment",
    "BatchCell",
    "BatchConfig",
    "BatchScanner",
    "Border",
    "BorderSide",
    "Cell",
    "CellType",
    "Color",
    "ExcelError",
    "ExcelTable",
    "Fill",
    "Font",
    "Formula",
    "Link",
    "LoadLimits",
    "OpenOptions",
    "Range",
    "ReadWorkbook",
    "RowBatch",
    "SortKey",
    "Style",
    "TableSpec",
    "Template",
    "Workbook",
    "WorkbookDefaults",
    "Worksheet",
    "_Unset",
    "__version__",
    "scan_batches",
]

__version__: str

class CellType(Enum):
    """Kinds of values exposed by Cell and BatchCell."""

    EMPTY = "EMPTY"
    """No stored value."""
    TEXT = "TEXT"
    """Text value."""
    NUMBER = "NUMBER"
    """Numeric value."""
    BOOLEAN = "BOOLEAN"
    """Boolean value."""
    DATE = "DATE"
    """Calendar date value."""
    DATETIME = "DATETIME"
    """Date and time value."""
    FORMULA = "FORMULA"
    """Formula expression."""
    LINK = "LINK"
    """Hyperlink value."""
    ERROR = "ERROR"
    """Excel error value."""

class ExcelError(Enum):
    """Excel error values that can be stored in a cell."""

    NULL = "#NULL!"
    """Invalid intersection error."""
    DIV0 = "#DIV/0!"
    """Division by zero error."""
    VALUE = "#VALUE!"
    """Invalid value error."""
    REF = "#REF!"
    """Invalid reference error."""
    NAME = "#NAME?"
    """Unknown name error."""
    NUM = "#NUM!"
    """Invalid numeric value error."""
    NA = "#N/A"
    """Value unavailable error."""

@final
class Formula:
    """A formula expression with an optional cached result.

    A new expression and its stored form must each fit in 8192 Unicode
    characters, excluding one leading '='. In new workbooks this includes
    function prefixes added during serialization, such as '_xlfn.'.
    Exceeding either limit raises ValueError before the workbook changes.
    """

    def __new__(
        cls,
        expression: str,
        cached_value: str | float | bool | ExcelError | None = None,
    ) -> Self:
        """Create a formula with an optional cached result."""
    @property
    def expression(self) -> str:
        """Return the formula expression."""
    @property
    def cached_value(self) -> str | int | float | bool | ExcelError | None:
        """Return the cached result, or None when no cache was supplied."""
    @property
    def has_cached_value(self) -> bool:
        """Report whether a cached result was supplied."""

@final
class Link:
    """A hyperlink target with optional display text."""

    def __new__(cls, url: str, display_text: str | None = None) -> Self:
        """Create a hyperlink with an optional label."""
    @property
    def url(self) -> str:
        """Return the hyperlink target."""
    @property
    def display_text(self) -> str | None:
        """Return the displayed label, if supplied."""

# Use the sentinel signatures from pandas-stubs. Importing their types directly
# would make every scalar accept Any when the optional stubs are absent.
class _PandasNA(Protocol):
    @override
    def __reduce__(self) -> Literal["NA"]: ...

class _PandasNaT(Protocol):
    def date(self) -> Self: ...
    def to_pydatetime(self) -> Self: ...

type _Missing = _PandasNA | _PandasNaT | None
type _Number = int | float | Decimal
type _Scalar = str | _Number | bool | _date | _datetime | Formula | Link | ExcelError | _Missing

@final
class LoadLimits:
    """Resource limits applied while opening XLSX packages."""

    def __new__(
        cls,
        max_compressed_bytes: int = 104_857_600,
        max_uncompressed_bytes: int = 1_073_741_824,
        max_compression_ratio: int = 100,
        max_xml_depth: int = 128,
    ) -> Self:
        """Limit XLSX size, total unpacked bytes, per-part compression ratio, and XML depth.

        All limits are inclusive and accept positional or keyword arguments.
        Byte counts and the ratio must fit an unsigned
        64-bit integer. XML depth must fit an unsigned platform-sized integer.

        Raises:
            TypeError: A limit is not an integer or is a bool.
            ValueError: A limit is zero, negative, or exceeds its supported range.
        """

@final
class OpenOptions:
    """Options for reading, editing, or templating an XLSX package."""

    def __new__(
        cls,
        warn_on_unsupported_artifacts: bool = True,
        load_limits: LoadLimits | None = None,
    ) -> Self:
        """Configure unsupported-artifact warnings and XLSX load limits."""

@final
class WorkbookDefaults:
    """Default timezone and number formats for new writes."""

    def __new__(
        cls,
        timezone: str | None = "UTC",
        number: str | None = "General",
        money: str | None = "$#,##0.00",
        percent: str | None = "0.00%",
        date: str | None = "yyyy-mm-dd",
        datetime: str | None = "yyyy-mm-dd hh:mm:ss",
        time: str | None = "hh:mm:ss",
    ) -> Self:
        """Set the timezone and formats used by semantic write aliases.

        Passing None selects the displayed built-in default for that argument.

        Raises:
            ValueError: A number format is empty.
            zoneinfo.ZoneInfoNotFoundError: The timezone is unknown.
        """

@final
class BatchConfig:
    """Row and column bounds for streaming worksheet scans."""

    def __new__(
        cls,
        start_row: int = 1,
        start_column: str | None = None,
        *,
        end_column: str,
        batch_size: int = 1000,
        metadata: bool = False,
    ) -> Self:
        """Select a 1-based starting row, inclusive columns, and batch size.

        Rows run from 1 through 1,048,576. Columns use uppercase names from A
        through XFD. A missing or None start_column selects A.
        A positive batch_size may exceed the worksheet row count if it fits
        a platform-sized unsigned integer.

        Raises:
            TypeError: A column name is not a string, or start_row or batch_size
                is not an integer or is a bool.
            ValueError: A column name is invalid or the bounds or batch size are out of range.
        """

@final
class BatchCell:
    """An immutable cell snapshot returned by a batch scan."""

    @property
    def value(self) -> str:
        """Return the cell's text representation."""
    @property
    def type(self) -> CellType:
        """Return the kind of stored value."""
    @property
    def number(self) -> float:
        """Return the numeric value.

        Raises:
            TypeError: The cell is not numeric.
        """
    @property
    def boolean(self) -> bool:
        """Return the Boolean value.

        Raises:
            TypeError: The cell is not Boolean.
        """
    @property
    def date(self) -> _date:
        """Return the calendar date.

        Raises:
            TypeError: The cell is not a date.
        """
    @property
    def datetime(self) -> _datetime:
        """Return the date and time.

        Raises:
            TypeError: The cell is not a datetime.
        """
    @property
    def formula(self) -> str:
        """Return the formula expression.

        Raises:
            TypeError: The cell is not a formula.
        """
    @property
    def cached_value(self) -> str:
        """Return the formula's cached result as text.

        Raises:
            TypeError: No cached result is available.
        """
    @property
    def has_cached_value(self) -> bool:
        """Report whether the formula has a cached result."""
    @property
    def link(self) -> Link:
        """Return the hyperlink.

        Raises:
            TypeError: The cell is not a hyperlink.
        """
    @property
    def error(self) -> ExcelError:
        """Return the Excel error.

        Raises:
            TypeError: The cell is not an error.
        """

@final
class RowBatch:
    """A consecutive group of rows from a batch scan."""

    @property
    def start_row(self) -> int:
        """Return the 1-based row number of the first row."""
    @property
    def rows(self) -> tuple[tuple[BatchCell, ...], ...]:
        """Return immutable rows of BatchCell snapshots."""

@final
class BatchScanner:
    """An iterator that streams worksheet rows and owns scan resources."""

    def __enter__(self) -> Self:
        """Enter a context that closes the scanner on exit."""
    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        """Close the scanner when leaving the context."""
    def __iter__(self) -> BatchScanner:
        """Return this scanner as its own iterator."""
    def __next__(self) -> RowBatch:
        """Read the next row batch.

        Raises:
            StopIteration: The worksheet scan is complete.
            OSError: A load limit is exceeded or the source cannot be read.
            ValueError: A selected cell contains invalid data.
        """
    def close(self) -> None:
        """Release scan resources; subsequent iteration is exhausted."""

def scan_batches(
    source: bytes | _Path,
    *,
    sheet: str,
    config: BatchConfig,
    load_limits: LoadLimits | None = None,
) -> BatchScanner:
    """Stream a worksheet from XLSX bytes or a path in bounded row batches.

    Args:
        sheet: Name of the worksheet to scan.
        config: Inclusive column bounds and batch size.
        load_limits: Optional limits for trusted inputs. None uses LoadLimits().

    The first iteration checks the package size and declared ZIP sizes and
    ratios. Actual sizes, ratios and XML depth are checked as parts are read.
    With metadata enabled, a hyperlink pass reads the whole selected sheet
    before the first batch. A limit violation raises OSError on iteration,
    ends the scan and leaves previously returned batches usable.

    Returns:
        A scanner that should be closed or used as a context manager.
    """

@final
class Color:
    """A color used by font, fill, and border styles."""

    @classmethod
    def hex(cls, value: str) -> Color:
        """Create a color from a hexadecimal RGB value.

        Raises:
            ValueError: The color is invalid.
        """
    @classmethod
    def rgb(cls, red: int, green: int, blue: int) -> Color:
        """Create a color from red, green, and blue channels.

        Raises:
            ValueError: A channel is outside its allowed range.
        """
    @classmethod
    def rgba(cls, red: int, green: int, blue: int, alpha: float) -> Color:
        """Create a color with an alpha channel; only opaque colors are supported.

        Raises:
            ValueError: A channel is invalid or alpha is not opaque.
        """

@final
class _Unset: ...

UNSET: _Unset

@final
class Font:
    """Font attributes for a full style or a style patch."""

    def __new__(
        cls,
        *,
        name: str | _Unset | None = ...,
        size: float | _Unset | None = ...,
        bold: bool | _Unset | None = ...,
        italic: bool | _Unset | None = ...,
        underline: Literal["single", "double", "singleAccounting", "doubleAccounting"]
        | _Unset
        | None = ...,
        strike: bool | _Unset | None = ...,
        color: Color | _Unset | None = ...,
    ) -> Self:
        """Set font attributes; UNSET leaves an attribute unchanged in a patch."""

    @property
    def name(self) -> str | None:
        """Return the font family, if specified."""
    @property
    def size(self) -> float | None:
        """Return the font size, if specified."""

    @property
    def bold(self) -> bool | None:
        """Return the bold setting, if specified."""

    @property
    def italic(self) -> bool | None:
        """Return the italic setting, if specified."""
    @property
    def underline(self) -> str | None:
        """Return the underline setting, if specified."""
    @property
    def strike(self) -> bool | None:
        """Return the strikethrough setting, if specified."""

    @property
    def color(self) -> Color | None:
        """Return the font color, if specified."""

@final
class Fill:
    """Fill attributes for a full style or a style patch."""

    def __new__(
        cls,
        *,
        pattern: Literal["solid"] | _Unset | None = ...,
        color: Color | _Unset | None = ...,
    ) -> Self:
        """Set a solid fill pattern and color; UNSET preserves patch targets."""
    @property
    def pattern(self) -> str | None:
        """Return the fill pattern, if specified."""
    @property
    def color(self) -> Color | None:
        """Return the fill color, if specified."""

@final
class BorderSide:
    """Style and color of one cell border side."""

    def __new__(
        cls, *, style: str | _Unset | None = ..., color: Color | _Unset | None = ...
    ) -> Self:
        """Set a border side's line style and color."""
    @property
    def style(self) -> str | None:
        """Return the border line style, if specified."""
    @property
    def color(self) -> Color | None:
        """Return the border color, if specified."""

@final
class Border:
    """The five sides of a cell border."""

    def __new__(
        cls,
        *,
        left: BorderSide | _Unset | None = ...,
        right: BorderSide | _Unset | None = ...,
        top: BorderSide | _Unset | None = ...,
        bottom: BorderSide | _Unset | None = ...,
        diagonal: BorderSide | _Unset | None = ...,
    ) -> Self:
        """Set border sides; UNSET preserves a side during patching."""
    @property
    def left(self) -> BorderSide | None:
        """Return the left border side, if specified."""
    @property
    def right(self) -> BorderSide | None:
        """Return the right border side, if specified."""
    @property
    def top(self) -> BorderSide | None:
        """Return the top border side, if specified."""
    @property
    def bottom(self) -> BorderSide | None:
        """Return the bottom border side, if specified."""
    @property
    def diagonal(self) -> BorderSide | None:
        """Return the diagonal border side, if specified."""

@final
class Alignment:
    """Text alignment and layout attributes of a cell."""

    def __new__(
        cls,
        *,
        horizontal: str | _Unset | None = ...,
        vertical: str | _Unset | None = ...,
        wrap: bool | _Unset | None = ...,
        shrink: bool | _Unset | None = ...,
        indent: int | _Unset | None = ...,
        rotation: int | _Unset | None = ...,
    ) -> Self:
        """Set text alignment, wrapping, indentation, and rotation."""
    @property
    def horizontal(self) -> str | None:
        """Return the horizontal alignment, if specified."""
    @property
    def vertical(self) -> str | None:
        """Return the vertical alignment, if specified."""
    @property
    def wrap(self) -> bool | None:
        """Return the wrap-text setting, if specified."""
    @property
    def shrink(self) -> bool | None:
        """Return the shrink-to-fit setting, if specified."""
    @property
    def indent(self) -> int | None:
        """Return the indentation, if specified."""
    @property
    def rotation(self) -> int | None:
        """Return the text rotation, if specified."""

@final
class Style:
    """A cell style or a patch applied to an existing style."""

    def __new__(
        cls,
        *,
        number_format: str | _Unset | None = ...,
        font: Font | _Unset | None = ...,
        fill: Fill | _Unset | None = ...,
        border: Border | _Unset | None = ...,
        alignment: Alignment | _Unset | None = ...,
    ) -> Self:
        """Set a number format and nested cell style components."""

    @property
    def number_format(self) -> str | None:
        """Return the number format, if specified."""

    @property
    def font(self) -> Font | None:
        """Return the font, if specified."""
    @property
    def fill(self) -> Fill | None:
        """Return the fill, if specified."""
    @property
    def border(self) -> Border | None:
        """Return the border, if specified."""
    @property
    def alignment(self) -> Alignment | None:
        """Return the alignment, if specified."""

    def apply(self, patch: Style) -> Style:
        """Return a new style with the supplied patch applied."""
    @staticmethod
    def default() -> Style:
        """Return the default cell style."""

@final
class TableSpec:
    """Column, header, totals, formatting, and sort settings for a table.

    Creating or shrinking a table requires at least one data row.
    A blank row counts. Header and totals rows are excluded.

    New names must be unique across the workbook ignoring case. Use up to
    255 ASCII letters, digits or underscores, starting with a letter or
    underscore. A name cannot match an A1 address within the worksheet.
    Creating or renaming a table with an invalid name raises ValueError
    before the workbook changes. With name=None, creation picks an unused
    Table number and apply_spec keeps the current name.
    """

    def __new__(
        cls,
        headers: list[str] | None = None,
        header_first_row: bool = False,
        name: str | None = None,
        style: str | None = None,
        totals: Mapping[str, str] | None = None,
        range: str | None = None,
        column_formats: Mapping[str, str] | None = None,
        sort_by: Iterable[SortKey] | None = None,
    ) -> Self:
        """Configure a table's headers, range, style, totals, formats, and sorting.

        Raises:
            ValueError: Headers, name, range, or totals are invalid.
        """

    @property
    def headers(self) -> list[str] | None:
        """Return explicit table headers, if supplied."""
    @headers.setter
    def headers(self, value: list[str] | None) -> None:
        """Set explicit headers; they must match the table width."""
    @property
    def header_first_row(self) -> bool:
        """Report whether the first data row provides headers."""
    @property
    def name(self) -> str | None:
        """Return the table name, if supplied."""
    @name.setter
    def name(self, value: str | None) -> None:
        """Set a non-empty name or use None for automatic naming on creation."""
    @property
    def style(self) -> str | None:
        """Return the table style name, if supplied."""
    @style.setter
    def style(self, value: str | None) -> None:
        """Set the built-in Excel table style name."""
    @property
    def totals(self) -> Mapping[str, str] | None:
        """Return per-column totals definitions, if supplied."""
    @totals.setter
    def totals(self, value: Mapping[str, str] | None) -> None:
        """Set totals functions by column header."""
    @property
    def range(self) -> str | None:
        """Return the explicit table range, if supplied."""
    @range.setter
    def range(self, value: str | None) -> None:
        """Set the table's explicit A1 range."""
    @property
    def column_formats(self) -> Mapping[str, str]:
        """Return per-column number formats."""
    @column_formats.setter
    def column_formats(self, value: Mapping[str, str]) -> None:
        """Set number formats by column header."""
    @property
    def sort_by(self) -> list[SortKey]:
        """Return the table's sort keys in priority order."""
    @sort_by.setter
    def sort_by(self, value: Iterable[SortKey]) -> None:
        """Set the ordered columns used to sort table rows."""

@final
class SortKey:
    """A column used to sort table rows."""

    def __new__(cls, column: str | int, descending: bool = False) -> Self:
        """Select a table column by header or 1-based index.

        Raises:
            TypeError: The column is neither a header nor an index.
            ValueError: The column is empty or its index is not positive.
        """
    @property
    def column(self) -> str | int:
        """Return the selected header or 1-based index."""
    @property
    def descending(self) -> bool:
        """Report whether rows sort in descending order."""

@final
class ExcelTable:
    """A table attached to a worksheet.

    References follow renames and survive deletion of other tables. After
    deletion or worksheet clearing, all table operations raise ValueError,
    even if a new table reuses the name.
    """

    @property
    def name(self) -> str:
        """Return the table name."""
    @property
    def spec(self) -> TableSpec:
        """Return the current table configuration."""
    @property
    def top_left(self) -> Cell:
        """Return the cell at the table's upper-left corner."""
    def apply_spec(self, spec: TableSpec) -> None:
        """Update the table, including its headers and totals, atomically.

        Resizing does not move cells. A new header can reuse matching text,
        a blank cell or a former total of this table. Other occupied cells
        cannot become headers. Existing table headers can be renamed.

        If an opened table has no header row, its first row contains data.
        Renaming columns updates their metadata without creating a header row.

        While a source table has no data rows, you can reapply its current
        specification, rename it or change its built-in style. Other changes
        require expanding the table to include a data row.

        After writes on any sheet, call Workbook.commit() before applying
        a spec with nonempty sort_by, even if the sort keys are unchanged.

        Raises:
            ValueError: The specification conflicts with table bounds or data,
                or pending writes require commit() before sorting.
        """
    def delete(self) -> None:
        """Remove the table from its worksheet.

        Raises:
            ValueError: The table no longer exists or is a Pivot source.
        """

@final
class Workbook:
    """A mutable workbook that can be saved or serialized as XLSX."""

    @classmethod
    def new(
        cls,
        named_styles: Mapping[str, Style] | None = None,
        *,
        defaults: WorkbookDefaults | None = None,
    ) -> Workbook:
        """Create an empty mutable workbook with optional named styles and defaults."""

    @classmethod
    def open_read_bytes(cls, bytes: bytes, options: OpenOptions | None = None) -> ReadWorkbook:
        """Open XLSX bytes for read-only worksheet access.

        Raises:
            OSError: The package is invalid or exceeds load limits.
        """

    @classmethod
    def open_read(cls, path: _Path, options: OpenOptions | None = None) -> ReadWorkbook:
        """Open an XLSX path for read-only worksheet access.

        Raises:
            OSError: The file cannot be read, is invalid, or exceeds load limits.
        """

    @classmethod
    def open_edit_bytes(
        cls,
        bytes: bytes,
        options: OpenOptions | None = None,
        *,
        named_styles: Mapping[str, Style] | None = None,
    ) -> Workbook:
        """Open XLSX bytes for editing, preserving supported package content.

        Raises:
            OSError: The package is invalid or exceeds load limits.
        """

    @classmethod
    def open_edit(
        cls,
        path: _Path,
        options: OpenOptions | None = None,
        *,
        named_styles: Mapping[str, Style] | None = None,
    ) -> Workbook:
        """Open an XLSX path for editing, preserving supported package content.

        Raises:
            OSError: The file cannot be read, is invalid, or exceeds load limits.
        """

    @classmethod
    def open_template_bytes(
        cls,
        bytes: bytes,
        options: OpenOptions | None = None,
        *,
        render_formulas: bool = False,
    ) -> Template:
        """Open XLSX bytes as a reusable template.

        Args:
            render_formulas: Replace placeholders inside formulas when rendering.

        Raises:
            OSError: The package is invalid or exceeds load limits.
        """

    @classmethod
    def open_template(
        cls,
        path: _Path,
        options: OpenOptions | None = None,
        *,
        render_formulas: bool = False,
    ) -> Template:
        """Open an XLSX path as a reusable template.

        Args:
            render_formulas: Replace placeholders inside formulas when rendering.

        Raises:
            OSError: The file cannot be read, is invalid, or exceeds load limits.
        """

    def add_worksheet(self, name: str) -> Worksheet:
        """Add a worksheet with a unique valid name.

        Raises:
            ValueError: The name is invalid or already exists.
        """
    def worksheet(self, name: str) -> Worksheet:
        """Return a worksheet by name.

        Raises:
            ValueError: No worksheet has that name.
        """
    def to_bytes(self) -> bytes:
        """Serialize the current workbook to XLSX bytes.

        Raises:
            ValueError: Workbook data is invalid.
            OSError: Package I/O fails or the output requires ZIP64.
        """
    def save(self, path: _Path) -> None:
        """Save the current workbook to an XLSX path, replacing the target only on success.

        Raises:
            TypeError: The path is not a string or a string-valued path-like object.
            ValueError: The path or workbook data is invalid.
            OSError: XLSX processing, file writing, or replacement fails, or the output requires ZIP64.
        """
    def commit(self) -> None:
        """Materialize pending writes before structural edits such as row insertion."""

@final
class Template:
    """A compiled workbook template rendered with a context."""

    @classmethod
    def compile(cls, workbook: Workbook, *, render_formulas: bool = False) -> Template:
        """Compile a mutable workbook for repeated rendering.

        Args:
            render_formulas: Replace placeholders inside formulas when rendering.
        """
    def render(self, context: Mapping[str, object]) -> Workbook:
        """Render placeholders using context values and return a workbook.

        Raises:
            ValueError: A placeholder is malformed, a required value is missing,
                or a rendered formula exceeds the expression length limit.
        """

@final
class ReadWorkbook:
    """A read-only workbook opened from an XLSX package."""

    def worksheet(self, name: str) -> Worksheet:
        """Return a read-only worksheet by name.

        Raises:
            ValueError: No worksheet has that name.
        """

@final
class Worksheet:
    """A worksheet view for reading and editing cells and layout."""

    @property
    def name(self) -> str:
        """Return the worksheet name."""

    def set_named_style(self, address: str, name: str) -> None:
        """Apply a registered named style to one cell.

        Raises:
            KeyError: The style name is not registered.
        """
    def set_column_width(self, column: str, width: float) -> None:
        """Set the width of an uppercase column from A through XFD in Excel units.

        Raises:
            TypeError: The column name is not a string.
            ValueError: The width is not positive or the column is invalid.
        """
    def set_row_height(self, row: int, height: float) -> None:
        """Set a positive, finite height in points for a 1-based row.

        Raises:
            TypeError: The row is not an integer or is a bool.
            ValueError: The row is outside worksheet bounds or the height is invalid.
        """
    def freeze_panes(self, rows: int, columns: int) -> None:
        """Freeze top rows and left columns. Use (0, 0) to unfreeze the sheet.

        Raises:
            TypeError: A count is not an integer or is a bool.
            ValueError: A count is negative or leaves no unfrozen row or column.
        """
    def column_width(self, column: str) -> float | None:
        """Return an explicit column width, or None if unset.

        Raises:
            TypeError: The column name is not a string.
            ValueError: The column is not an uppercase name from A through XFD.
        """
    def row_height(self, row: int) -> float | None:
        """Return an explicit row height, or None if unset.

        Raises:
            TypeError: The row is not an integer or is a bool.
            ValueError: The row is outside worksheet bounds.
        """
    def frozen_panes(self) -> tuple[int, int] | None:
        """Return frozen row and column counts, or None if unset."""
    def insert_rows(
        self, row: int, count: int = 1, format_from: Literal["above", "below"] = "above"
    ) -> None:
        """Insert rows and adjust supported references and layout.

        Args:
            row: The 1-based row before which to insert.
            count: A positive number of rows that fit within the worksheet.
            format_from: Copy formatting from the row above or below.

        Raises:
            TypeError: The row or count is not an integer or is a bool.
            ValueError: Bounds or format are invalid, a shifted formula is too
                long, or pending writes need commit().
        """
    def add_table(self, range: str, spec: TableSpec) -> ExcelTable:
        """Create a table over an A1 range using the supplied specification.

        Include at least one data row. An entirely blank row counts.
        With spec.headers the whole input range contains data.

        Call Workbook.commit() after writes on any sheet before inserting a header
        row with spec.headers or sorting existing rows with spec.sort_by.

        Raises:
            ValueError: The range or table configuration is invalid, or pending
                writes require commit() before header insertion or sorting.
        """
    def tables(self) -> list[ExcelTable]:
        """Return the tables attached to this worksheet."""
    def table(self, name: str) -> ExcelTable:
        """Find a table by name, ignoring case.

        Raises:
            ValueError: No table has that name.
        """
    def merge(self, range: str) -> None:
        """Merge an A1 range, keeping the upper-left cell's value.

        Raises:
            ValueError: The range is invalid or conflicts with existing content.
        """
    def unmerge(self, range: str) -> None:
        """Remove a merge from an A1 range."""
    def clear(self) -> None:
        """Clear worksheet cells, layout, tables, and Pivot output.

        Raises:
            ValueError: A table is used by a Pivot on another sheet.
        """
    def range(self, address: str) -> Range:
        """Return a rectangular range selected by A1 notation.

        Raises:
            ValueError: The address is invalid.
        """
    def fill_range(self, address: str, value: _Scalar) -> None:
        """Fill every cell in an A1 range with the same value.

        Raises:
            ValueError: The number, formula or range is invalid, the fill limit is exceeded,
                or the range intersects a table header or totals row.
        """
    def cell(self, address: str) -> Cell:
        """Return a cell view at an A1 address; empty cells remain addressable.

        Raises:
            ValueError: The address is invalid.
        """

    @overload
    def write(self, address: str, *, text: str | _Missing, style: Style = ...) -> None:
        """Write one semantic value to a cell.

        Use exactly one of text, number, money, percent, boolean, blank=True,
        date, datetime, time, formula, link, or error. All aliases except blank
        accept None, pandas.NA and pandas.NaT as blank values. These preserve
        the direct style unless a replacement style is supplied and never apply
        the alias's format. For other values, style.number_format takes precedence.

        The number, money and percent aliases accept int, float and Decimal.
        Numbers must be finite and have at most 15 significant digits.
        A nonzero Decimal that would round to zero or lose significant digits
        as a subnormal float raises ValueError. The same limits apply to batch
        writes and fills, where strings remain text and bool values remain booleans.

        The formula alias accepts a string or Formula. Exceeding 8192 Unicode
        characters before or after adding function prefixes raises ValueError.
        One leading '=' does not count towards the limit.

        Use ExcelTable.apply_spec to change table headers or totals. Direct
        styles can still be set on those rows through Cell or Range.

        Raises:
            TypeError: The alias is missing, ambiguous or unknown, or a numeric
                alias receives an unsupported type such as str or bool.
            ValueError: The address or value is invalid, or the cell belongs
                to a table header or totals row.
        """
    @overload
    def write(self, address: str, *, number: _Number | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, money: _Number | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, percent: _Number | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, boolean: bool | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, blank: Literal[True], style: Style = ...) -> None: ...
    @overload
    def write(self, address: str, *, date: _date | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(
        self,
        address: str,
        *,
        datetime: _datetime | _Missing,
        style: Style = ...,
    ) -> None: ...
    @overload
    def write(self, address: str, *, time: _time | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(
        self, address: str, *, formula: str | Formula | _Missing, style: Style = ...
    ) -> None: ...
    @overload
    def write(self, address: str, *, link: str | Link | _Missing, style: Style = ...) -> None: ...
    @overload
    def write(
        self,
        address: str,
        *,
        error: ExcelError | _Missing,
        style: Style = ...,
    ) -> None: ...
    def write_row(self, address: str, values: Iterable[_Scalar]) -> None:
        """Write consecutive values starting at an A1 cell.

        None, pandas.NA and pandas.NaT write blanks and preserve direct styles.

        Raises:
            ValueError: A number or formula is invalid, the write exceeds worksheet bounds,
                or it intersects a table header or totals row.
        """
    def write_column(self, address: str, values: Iterable[_Scalar]) -> None:
        """Write values downward starting at an A1 cell.

        Raises:
            ValueError: A number or formula is invalid, the write exceeds worksheet bounds,
                or it intersects a table header or totals row.
        """
    @overload
    def write_matrix(
        self,
        address: str,
        values: Iterable[Iterable[_Scalar]] | Buffer,
        table: TableSpec,
    ) -> ExcelTable:
        """Write a rectangular matrix, optionally creating an Excel table.

        With a table, supply at least one data row in addition to the header.
        A row of blank cells counts.

        Returns:
            The created table when a table specification is supplied; otherwise None.

        Raises:
            ValueError: A number or formula is invalid, rows are ragged, bounds are exceeded,
                or table data is invalid.
        """
    @overload
    def write_matrix(
        self,
        address: str,
        values: Iterable[Iterable[_Scalar]] | Buffer,
        table: None = None,
    ) -> None:
        """Write matrix data without creating an Excel table.

        Raises:
            ValueError: A formula is too long or the matrix intersects a table header or totals row.
        """
    @overload
    def write_dataframe(self, address: str, values: _DataFrame, table: TableSpec) -> ExcelTable:
        """Write an Arrow, pandas, or Polars frame, optionally as a table.

        Numeric NaN raises ValueError. For example, pandas may convert
        [1, None] to a float64 column with NaN before this call. Values
        received as None, pd.NA or pd.NaT become blanks. For a nullable
        numeric column, use pd.Series([1, pd.NA], dtype="Float64").

        Ruxcel accepts Arrow Decimal128 and Decimal256 values with up to
        15 significant digits. For Decimal32 and Decimal64, any non-null
        value, including zero, raises ValueError. Without an Excel table,
        a column with no rows writes only a header. A column of nulls
        writes a header and blank cells. Requesting a table for a frame with
        no rows raises ValueError before writing any headers.

        Returns:
            The created table when a table specification is supplied; otherwise None.

        Raises:
            ImportError: The required dataframe adapter is unavailable.
            ValueError: Input or table data is unsupported.
        """
    @overload
    def write_dataframe(self, address: str, values: _DataFrame, table: None = None) -> None:
        """Write dataframe data without creating an Excel table.

        Raises:
            ValueError: The frame intersects a table header or totals row.
        """

@final
class Range:
    """A rectangular worksheet region selected by A1 notation."""

    def merge(self) -> None:
        """Merge this range, keeping the upper-left cell's value."""
    def unmerge(self) -> None:
        """Remove a merge from this range."""
    def fill(self, value: _Scalar) -> None:
        """Fill each cell with one value, subject to the public fill limit.

        Raises:
            ValueError: A number or formula is invalid, the range exceeds the fill limit,
                or it intersects a table header or totals row.
        """
    def clear(self) -> None:
        """Clear values and styles in this range.

        Raises:
            ValueError: The range includes a table header or totals row,
                or crosses a table boundary.
        """
    def set_style(self, style: Style) -> None:
        """Replace the style of every cell in this range."""
    def set_named_style(self, name: str) -> None:
        """Apply a registered named style to every cell in this range.

        Raises:
            KeyError: The style name is not registered.
        """
    def patch_style(self, style: Style) -> None:
        """Apply a partial style without replacing unspecified attributes."""

@final
class Cell:
    """A cell view with typed accessors and style operations."""

    @property
    def value(self) -> str:
        """Return the cell's text representation; empty cells return an empty string."""

    @property
    def style(self) -> Style:
        """Return the resolved cell style."""

    @property
    def type(self) -> CellType:
        """Return the stored value kind."""

    @property
    def number(self) -> float:
        """Return the numeric value.

        Raises:
            TypeError: The cell is not numeric.
        """

    @property
    def boolean(self) -> bool:
        """Return the Boolean value.

        Raises:
            TypeError: The cell is not Boolean.
        """

    @property
    def date(self) -> _date:
        """Return the calendar date.

        Raises:
            TypeError: The cell is not a date.
        """

    @property
    def datetime(self) -> _datetime:
        """Return the date and time.

        Raises:
            TypeError: The cell is not a datetime.
        """

    @property
    def formula(self) -> Formula:
        """Return the formula and its optional cached result.

        Raises:
            TypeError: The cell is not a formula.
        """

    @property
    def link(self) -> Link:
        """Return the hyperlink.

        Raises:
            TypeError: The cell is not a hyperlink.
        """

    @property
    def error(self) -> ExcelError:
        """Return the Excel error.

        Raises:
            TypeError: The cell is not an error.
        """

    def set_style(self, style: Style) -> None:
        """Replace this cell's style."""
    def patch_style(self, style: Style) -> None:
        """Apply a partial style without replacing unspecified attributes."""
    def set_named_style(self, name: str) -> None:
        """Apply a registered named style to this cell.

        Raises:
            KeyError: The style name is not registered.
        """
    def clear(self) -> None:
        """Clear this cell's value and style, removing any merge containing it.

        Raises:
            ValueError: The cell belongs to a table header or totals row.
        """
