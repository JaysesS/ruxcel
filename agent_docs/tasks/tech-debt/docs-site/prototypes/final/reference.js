// Public API snapshot for the local prototype, extracted from ruxcel.pyi.
const reference = {
  "CellType": {
    "summary": "Kinds of values exposed by Cell and BatchCell.",
    "members": {
      "EMPTY": [
        [
          "EMPTY = 'EMPTY'",
          "No stored value."
        ]
      ],
      "TEXT": [
        [
          "TEXT = 'TEXT'",
          "Text value."
        ]
      ],
      "NUMBER": [
        [
          "NUMBER = 'NUMBER'",
          "Numeric value."
        ]
      ],
      "BOOLEAN": [
        [
          "BOOLEAN = 'BOOLEAN'",
          "Boolean value."
        ]
      ],
      "DATE": [
        [
          "DATE = 'DATE'",
          "Calendar date value."
        ]
      ],
      "DATETIME": [
        [
          "DATETIME = 'DATETIME'",
          "Date and time value."
        ]
      ],
      "FORMULA": [
        [
          "FORMULA = 'FORMULA'",
          "Formula expression."
        ]
      ],
      "LINK": [
        [
          "LINK = 'LINK'",
          "Hyperlink value."
        ]
      ],
      "ERROR": [
        [
          "ERROR = 'ERROR'",
          "Excel error value."
        ]
      ]
    }
  },
  "ExcelError": {
    "summary": "Excel error values that can be stored in a cell.",
    "members": {
      "NULL": [
        [
          "NULL = '#NULL!'",
          "Invalid intersection error."
        ]
      ],
      "DIV0": [
        [
          "DIV0 = '#DIV/0!'",
          "Division by zero error."
        ]
      ],
      "VALUE": [
        [
          "VALUE = '#VALUE!'",
          "Invalid value error."
        ]
      ],
      "REF": [
        [
          "REF = '#REF!'",
          "Invalid reference error."
        ]
      ],
      "NAME": [
        [
          "NAME = '#NAME?'",
          "Unknown name error."
        ]
      ],
      "NUM": [
        [
          "NUM = '#NUM!'",
          "Invalid numeric value error."
        ]
      ],
      "NA": [
        [
          "NA = '#N/A'",
          "Value unavailable error."
        ]
      ]
    }
  },
  "Formula": {
    "summary": "A formula expression with an optional cached result.",
    "members": {
      "Formula": [
        [
          "Formula(expression: str, cached_value: str | float | bool | ExcelError | None=None)",
          "Create a formula with an optional cached result."
        ]
      ],
      "expression": [
        [
          "expression : str",
          "Return the formula expression."
        ]
      ],
      "cached_value": [
        [
          "cached_value : str | int | float | bool | ExcelError | None",
          "Return the cached result, or None when no cache was supplied."
        ]
      ],
      "has_cached_value": [
        [
          "has_cached_value : bool",
          "Report whether a cached result was supplied."
        ]
      ]
    }
  },
  "Link": {
    "summary": "A hyperlink target with optional display text.",
    "members": {
      "Link": [
        [
          "Link(url: str, display_text: str | None=None)",
          "Create a hyperlink with an optional label."
        ]
      ],
      "url": [
        [
          "url : str",
          "Return the hyperlink target."
        ]
      ],
      "display_text": [
        [
          "display_text : str | None",
          "Return the displayed label, if supplied."
        ]
      ]
    }
  },
  "LoadLimits": {
    "summary": "Resource limits applied while opening XLSX packages.",
    "members": {
      "LoadLimits": [
        [
          "LoadLimits(*, max_compressed_bytes: int=100 * 1024 * 1024, max_uncompressed_bytes: int=1024 * 1024 * 1024, max_compression_ratio: int=100, max_xml_depth: int=128)",
          "Set positive limits for package size, expansion ratio, and XML depth.\n\nRaises:\n    ValueError: Any limit is not positive."
        ]
      ]
    }
  },
  "OpenOptions": {
    "summary": "Options for reading, editing, or templating an XLSX package.",
    "members": {
      "OpenOptions": [
        [
          "OpenOptions(warn_on_unsupported_artifacts: bool=True, load_limits: LoadLimits | None=None)",
          "Configure unsupported-artifact warnings and XLSX load limits."
        ]
      ]
    }
  },
  "WorkbookDefaults": {
    "summary": "Default timezone and number formats for new writes.",
    "members": {
      "WorkbookDefaults": [
        [
          "WorkbookDefaults(timezone: str='UTC', number: str='General', money: str='$#,##0.00', percent: str='0.00%', date: str='yyyy-mm-dd', datetime: str='yyyy-mm-dd hh:mm:ss', time: str='hh:mm:ss')",
          "Set the timezone and formats used by semantic write aliases.\n\nRaises:\n    ValueError: A number format is empty.\n    zoneinfo.ZoneInfoNotFoundError: The timezone is unknown."
        ]
      ]
    }
  },
  "BatchConfig": {
    "summary": "Row and column bounds for streaming worksheet scans.",
    "members": {
      "BatchConfig": [
        [
          "BatchConfig(start_row: int=1, start_column: str | None=None, *, end_column: str, batch_size: int=1000, metadata: bool=False)",
          "Select a 1-based starting row, inclusive columns, and batch size.\n\nRows run from 1 through 1,048,576. Columns use uppercase names from A\nthrough XFD. A missing or None start_column selects A.\nA positive batch_size may exceed the worksheet row count if it fits\na platform-sized unsigned integer.\n\nRaises:\n    TypeError: A column name is not a string, or start_row or batch_size\n        is not an integer or is a bool.\n    ValueError: A column name is invalid or the bounds or batch size are out of range."
        ]
      ]
    }
  },
  "BatchCell": {
    "summary": "An immutable cell snapshot returned by a batch scan.",
    "members": {
      "value": [
        [
          "value : str",
          "Return the cell's text representation."
        ]
      ],
      "type": [
        [
          "type : CellType",
          "Return the kind of stored value."
        ]
      ],
      "number": [
        [
          "number : float",
          "Return the numeric value.\n\nRaises:\n    TypeError: The cell is not numeric."
        ]
      ],
      "boolean": [
        [
          "boolean : bool",
          "Return the Boolean value.\n\nRaises:\n    TypeError: The cell is not Boolean."
        ]
      ],
      "date": [
        [
          "date : _date",
          "Return the calendar date.\n\nRaises:\n    TypeError: The cell is not a date."
        ]
      ],
      "datetime": [
        [
          "datetime : _datetime",
          "Return the date and time.\n\nRaises:\n    TypeError: The cell is not a datetime."
        ]
      ],
      "formula": [
        [
          "formula : str",
          "Return the formula expression.\n\nRaises:\n    TypeError: The cell is not a formula."
        ]
      ],
      "cached_value": [
        [
          "cached_value : str",
          "Return the formula's cached result as text.\n\nRaises:\n    TypeError: No cached result is available."
        ]
      ],
      "has_cached_value": [
        [
          "has_cached_value : bool",
          "Report whether the formula has a cached result."
        ]
      ],
      "link": [
        [
          "link : Link",
          "Return the hyperlink.\n\nRaises:\n    TypeError: The cell is not a hyperlink."
        ]
      ],
      "error": [
        [
          "error : ExcelError",
          "Return the Excel error.\n\nRaises:\n    TypeError: The cell is not an error."
        ]
      ]
    }
  },
  "RowBatch": {
    "summary": "A consecutive group of rows from a batch scan.",
    "members": {
      "start_row": [
        [
          "start_row : int",
          "Return the 1-based row number of the first row."
        ]
      ],
      "rows": [
        [
          "rows : tuple[tuple[BatchCell, ...], ...]",
          "Return immutable rows of BatchCell snapshots."
        ]
      ]
    }
  },
  "BatchScanner": {
    "summary": "An iterator that streams worksheet rows and owns scan resources.",
    "members": {
      "close": [
        [
          "close() → None",
          "Release scan resources; subsequent iteration is exhausted."
        ]
      ]
    }
  },
  "ruxcel": {
    "summary": "Module functions",
    "members": {
      "scan_batches": [
        [
          "scan_batches(source: bytes | _Path, *, sheet: str, config: BatchConfig) → BatchScanner",
          "Stream a worksheet from XLSX bytes or a path in bounded row batches.\n\nArgs:\n    sheet: Name of the worksheet to scan.\n    config: Inclusive column bounds and batch size.\n\nReturns:\n    A scanner that should be closed or used as a context manager."
        ]
      ]
    }
  },
  "Color": {
    "summary": "A color used by font, fill, and border styles.",
    "members": {
      "hex": [
        [
          "hex(value: str) → Color",
          "Create a color from a hexadecimal RGB value.\n\nRaises:\n    ValueError: The color is invalid."
        ]
      ],
      "rgb": [
        [
          "rgb(red: int, green: int, blue: int) → Color",
          "Create a color from red, green, and blue channels.\n\nRaises:\n    ValueError: A channel is outside its allowed range."
        ]
      ],
      "rgba": [
        [
          "rgba(red: int, green: int, blue: int, alpha: float) → Color",
          "Create a color with an alpha channel; only opaque colors are supported.\n\nRaises:\n    ValueError: A channel is invalid or alpha is not opaque."
        ]
      ]
    }
  },
  "Font": {
    "summary": "Font attributes for a full style or a style patch.",
    "members": {
      "Font": [
        [
          "Font(*, name: str | None | _Unset=..., size: float | None | _Unset=..., bold: bool | None | _Unset=..., italic: bool | None | _Unset=..., underline: Literal['single', 'double', 'singleAccounting', 'doubleAccounting'] | None | _Unset=..., strike: bool | None | _Unset=..., color: Color | None | _Unset=...)",
          "Set font attributes; UNSET leaves an attribute unchanged in a patch."
        ]
      ],
      "name": [
        [
          "name : str | None",
          "Return the font family, if specified."
        ]
      ],
      "size": [
        [
          "size : float | None",
          "Return the font size, if specified."
        ]
      ],
      "bold": [
        [
          "bold : bool | None",
          "Return the bold setting, if specified."
        ]
      ],
      "italic": [
        [
          "italic : bool | None",
          "Return the italic setting, if specified."
        ]
      ],
      "underline": [
        [
          "underline : str | None",
          "Return the underline setting, if specified."
        ]
      ],
      "strike": [
        [
          "strike : bool | None",
          "Return the strikethrough setting, if specified."
        ]
      ],
      "color": [
        [
          "color : Color | None",
          "Return the font color, if specified."
        ]
      ]
    }
  },
  "Fill": {
    "summary": "Fill attributes for a full style or a style patch.",
    "members": {
      "Fill": [
        [
          "Fill(*, pattern: Literal['solid'] | None | _Unset=..., color: Color | None | _Unset=...)",
          "Set a solid fill pattern and color; UNSET preserves patch targets."
        ]
      ],
      "pattern": [
        [
          "pattern : str | None",
          "Return the fill pattern, if specified."
        ]
      ],
      "color": [
        [
          "color : Color | None",
          "Return the fill color, if specified."
        ]
      ]
    }
  },
  "BorderSide": {
    "summary": "Style and color of one cell border side.",
    "members": {
      "BorderSide": [
        [
          "BorderSide(*, style: str | None | _Unset=..., color: Color | None | _Unset=...)",
          "Set a border side's line style and color."
        ]
      ],
      "style": [
        [
          "style : str | None",
          "Return the border line style, if specified."
        ]
      ],
      "color": [
        [
          "color : Color | None",
          "Return the border color, if specified."
        ]
      ]
    }
  },
  "Border": {
    "summary": "The five sides of a cell border.",
    "members": {
      "Border": [
        [
          "Border(*, left: BorderSide | None | _Unset=..., right: BorderSide | None | _Unset=..., top: BorderSide | None | _Unset=..., bottom: BorderSide | None | _Unset=..., diagonal: BorderSide | None | _Unset=...)",
          "Set border sides; UNSET preserves a side during patching."
        ]
      ],
      "left": [
        [
          "left : BorderSide | None",
          "Return the left border side, if specified."
        ]
      ],
      "right": [
        [
          "right : BorderSide | None",
          "Return the right border side, if specified."
        ]
      ],
      "top": [
        [
          "top : BorderSide | None",
          "Return the top border side, if specified."
        ]
      ],
      "bottom": [
        [
          "bottom : BorderSide | None",
          "Return the bottom border side, if specified."
        ]
      ],
      "diagonal": [
        [
          "diagonal : BorderSide | None",
          "Return the diagonal border side, if specified."
        ]
      ]
    }
  },
  "Alignment": {
    "summary": "Text alignment and layout attributes of a cell.",
    "members": {
      "Alignment": [
        [
          "Alignment(*, horizontal: str | None | _Unset=..., vertical: str | None | _Unset=..., wrap: bool | None | _Unset=..., shrink: bool | None | _Unset=..., indent: int | None | _Unset=..., rotation: int | None | _Unset=...)",
          "Set text alignment, wrapping, indentation, and rotation."
        ]
      ],
      "horizontal": [
        [
          "horizontal : str | None",
          "Return the horizontal alignment, if specified."
        ]
      ],
      "vertical": [
        [
          "vertical : str | None",
          "Return the vertical alignment, if specified."
        ]
      ],
      "wrap": [
        [
          "wrap : bool | None",
          "Return the wrap-text setting, if specified."
        ]
      ],
      "shrink": [
        [
          "shrink : bool | None",
          "Return the shrink-to-fit setting, if specified."
        ]
      ],
      "indent": [
        [
          "indent : int | None",
          "Return the indentation, if specified."
        ]
      ],
      "rotation": [
        [
          "rotation : int | None",
          "Return the text rotation, if specified."
        ]
      ]
    }
  },
  "Style": {
    "summary": "A cell style or a patch applied to an existing style.",
    "members": {
      "Style": [
        [
          "Style(*, number_format: str | None | _Unset=..., font: Font | None | _Unset=..., fill: Fill | None | _Unset=..., border: Border | None | _Unset=..., alignment: Alignment | None | _Unset=...)",
          "Set a number format and nested cell style components."
        ]
      ],
      "number_format": [
        [
          "number_format : str | None",
          "Return the number format, if specified."
        ]
      ],
      "font": [
        [
          "font : Font | None",
          "Return the font, if specified."
        ]
      ],
      "fill": [
        [
          "fill : Fill | None",
          "Return the fill, if specified."
        ]
      ],
      "border": [
        [
          "border : Border | None",
          "Return the border, if specified."
        ]
      ],
      "alignment": [
        [
          "alignment : Alignment | None",
          "Return the alignment, if specified."
        ]
      ],
      "apply": [
        [
          "apply(patch: Style) → Style",
          "Return a new style with the supplied patch applied."
        ]
      ],
      "default": [
        [
          "default() → Style",
          "Return the default cell style."
        ]
      ]
    }
  },
  "TableSpec": {
    "summary": "Column, header, totals, formatting, and sort settings for a table.",
    "members": {
      "TableSpec": [
        [
          "TableSpec(headers: list[str] | None=None, header_first_row: bool=False, name: str | None=None, style: str | None=None, totals: Mapping[str, str] | None=None, range: str | None=None, column_formats: Mapping[str, str] | None=None, sort_by: Iterable[SortKey] | None=None)",
          "Configure a table's headers, range, style, totals, formats, and sorting.\n\nRaises:\n    ValueError: Headers, name, range, or totals are invalid."
        ]
      ],
      "headers": [
        [
          "headers : list[str] | None",
          "Return explicit table headers, if supplied."
        ],
        [
          "headers(value: list[str] | None) → None",
          "Set explicit headers; they must match the table width."
        ]
      ],
      "header_first_row": [
        [
          "header_first_row : bool",
          "Report whether the first data row provides headers."
        ]
      ],
      "name": [
        [
          "name : str | None",
          "Return the table name, if supplied."
        ],
        [
          "name(value: str | None) → None",
          "Set a non-empty table name, or let Ruxcel generate one."
        ]
      ],
      "style": [
        [
          "style : str | None",
          "Return the table style name, if supplied."
        ],
        [
          "style(value: str | None) → None",
          "Set the built-in Excel table style name."
        ]
      ],
      "totals": [
        [
          "totals : Mapping[str, str] | None",
          "Return per-column totals definitions, if supplied."
        ],
        [
          "totals(value: Mapping[str, str] | None) → None",
          "Set totals functions by column header."
        ]
      ],
      "range": [
        [
          "range : str | None",
          "Return the explicit table range, if supplied."
        ],
        [
          "range(value: str | None) → None",
          "Set the table's explicit A1 range."
        ]
      ],
      "column_formats": [
        [
          "column_formats : Mapping[str, str]",
          "Return per-column number formats."
        ],
        [
          "column_formats(value: Mapping[str, str]) → None",
          "Set number formats by column header."
        ]
      ],
      "sort_by": [
        [
          "sort_by : list[SortKey]",
          "Return the table's sort keys in priority order."
        ],
        [
          "sort_by(value: Iterable[SortKey]) → None",
          "Set the ordered columns used to sort table rows."
        ]
      ]
    }
  },
  "SortKey": {
    "summary": "A column used to sort table rows.",
    "members": {
      "SortKey": [
        [
          "SortKey(column: str | int, descending: bool=False)",
          "Select a table column by header or 1-based index.\n\nRaises:\n    TypeError: The column is neither a header nor an index.\n    ValueError: The column is empty or its index is not positive."
        ]
      ],
      "column": [
        [
          "column : str | int",
          "Return the selected header or 1-based index."
        ]
      ],
      "descending": [
        [
          "descending : bool",
          "Report whether rows sort in descending order."
        ]
      ]
    }
  },
  "ExcelTable": {
    "summary": "A table attached to a worksheet.\n\nReferences follow renames and survive deletion of other tables. After\ndeletion or worksheet clearing, all table operations raise ValueError,\neven if a new table reuses the name.",
    "members": {
      "name": [
        [
          "name : str",
          "Return the table name."
        ]
      ],
      "spec": [
        [
          "spec : TableSpec",
          "Return the current table configuration."
        ]
      ],
      "top_left": [
        [
          "top_left : Cell",
          "Return the cell at the table's upper-left corner."
        ]
      ],
      "apply_spec": [
        [
          "apply_spec(spec: TableSpec) → None",
          "Update the table, including its headers and totals, atomically.\n\nResizing does not move cells. A new header can reuse matching text,\na blank cell or a former total of this table. Other occupied cells\ncannot become headers. Existing table headers can be renamed.\n\nIf an opened table has no header row, its first row contains data.\nRenaming columns updates their metadata without creating a header row.\n\nRaises:\n    ValueError: The new specification conflicts with table bounds or data."
        ]
      ],
      "delete": [
        [
          "delete() → None",
          "Remove the table from its worksheet.\n\nRaises:\n    ValueError: The table no longer exists or is a Pivot source."
        ]
      ]
    }
  },
  "Workbook": {
    "summary": "A mutable workbook that can be saved or serialized as XLSX.",
    "members": {
      "new": [
        [
          "new(named_styles: Mapping[str, Style] | None=None, *, defaults: WorkbookDefaults | None=None) → Workbook",
          "Create an empty mutable workbook with optional named styles and defaults."
        ]
      ],
      "open_read_bytes": [
        [
          "open_read_bytes(bytes: bytes, options: OpenOptions | None=None) → ReadWorkbook",
          "Open XLSX bytes for read-only worksheet access.\n\nRaises:\n    OSError: The package is invalid or exceeds load limits."
        ]
      ],
      "open_read": [
        [
          "open_read(path: _Path, options: OpenOptions | None=None) → ReadWorkbook",
          "Open an XLSX path for read-only worksheet access.\n\nRaises:\n    OSError: The file cannot be read, is invalid, or exceeds load limits."
        ]
      ],
      "open_edit_bytes": [
        [
          "open_edit_bytes(bytes: bytes, options: OpenOptions | None=None, *, named_styles: Mapping[str, Style] | None=None) → Workbook",
          "Open XLSX bytes for editing, preserving supported package content.\n\nRaises:\n    OSError: The package is invalid or exceeds load limits."
        ]
      ],
      "open_edit": [
        [
          "open_edit(path: _Path, options: OpenOptions | None=None, *, named_styles: Mapping[str, Style] | None=None) → Workbook",
          "Open an XLSX path for editing, preserving supported package content.\n\nRaises:\n    OSError: The file cannot be read, is invalid, or exceeds load limits."
        ]
      ],
      "open_template_bytes": [
        [
          "open_template_bytes(bytes: bytes, options: OpenOptions | None=None, *, render_formulas: bool=False) → Template",
          "Open XLSX bytes as a reusable template.\n\nArgs:\n    render_formulas: Replace placeholders inside formulas when rendering.\n\nRaises:\n    OSError: The package is invalid or exceeds load limits."
        ]
      ],
      "open_template": [
        [
          "open_template(path: _Path, options: OpenOptions | None=None, *, render_formulas: bool=False) → Template",
          "Open an XLSX path as a reusable template.\n\nArgs:\n    render_formulas: Replace placeholders inside formulas when rendering.\n\nRaises:\n    OSError: The file cannot be read, is invalid, or exceeds load limits."
        ]
      ],
      "add_worksheet": [
        [
          "add_worksheet(name: str) → Worksheet",
          "Add a worksheet with a unique valid name.\n\nRaises:\n    ValueError: The name is invalid or already exists."
        ]
      ],
      "worksheet": [
        [
          "worksheet(name: str) → Worksheet",
          "Return a worksheet by name.\n\nRaises:\n    ValueError: No worksheet has that name."
        ]
      ],
      "to_bytes": [
        [
          "to_bytes() → bytes",
          "Serialize the current workbook to XLSX bytes.\n\nRaises:\n    ValueError: Workbook data is invalid.\n    OSError: The XLSX package cannot be read or written."
        ]
      ],
      "save": [
        [
          "save(path: _Path) → None",
          "Save the current workbook to an XLSX path, replacing the target only on success.\n\nRaises:\n    TypeError: The path is not a string or a string-valued path-like object.\n    ValueError: The path or workbook data is invalid.\n    OSError: XLSX processing, file writing, or replacement fails."
        ]
      ],
      "commit": [
        [
          "commit() → None",
          "Materialize pending writes before structural edits such as row insertion."
        ]
      ]
    }
  },
  "Template": {
    "summary": "A compiled workbook template rendered with a context.",
    "members": {
      "compile": [
        [
          "compile(workbook: Workbook, *, render_formulas: bool=False) → Template",
          "Compile a mutable workbook for repeated rendering.\n\nArgs:\n    render_formulas: Replace placeholders inside formulas when rendering."
        ]
      ],
      "render": [
        [
          "render(context: Mapping[str, object]) → Workbook",
          "Render placeholders using context values and return a workbook.\n\nRaises:\n    ValueError: A placeholder is malformed or a required value is missing."
        ]
      ]
    }
  },
  "ReadWorkbook": {
    "summary": "A read-only workbook opened from an XLSX package.",
    "members": {
      "worksheet": [
        [
          "worksheet(name: str) → Worksheet",
          "Return a read-only worksheet by name.\n\nRaises:\n    ValueError: No worksheet has that name."
        ]
      ]
    }
  },
  "Worksheet": {
    "summary": "A worksheet view for reading and editing cells and layout.",
    "members": {
      "name": [
        [
          "name : str",
          "Return the worksheet name."
        ]
      ],
      "set_named_style": [
        [
          "set_named_style(address: str, name: str) → None",
          "Apply a registered named style to one cell.\n\nRaises:\n    KeyError: The style name is not registered."
        ]
      ],
      "set_column_width": [
        [
          "set_column_width(column: str, width: float) → None",
          "Set the width of an uppercase column from A through XFD in Excel units.\n\nRaises:\n    TypeError: The column name is not a string.\n    ValueError: The width is not positive or the column is invalid."
        ]
      ],
      "set_row_height": [
        [
          "set_row_height(row: int, height: float) → None",
          "Set a positive, finite height in points for a 1-based row.\n\nRaises:\n    TypeError: The row is not an integer or is a bool.\n    ValueError: The row is outside worksheet bounds or the height is invalid."
        ]
      ],
      "freeze_panes": [
        [
          "freeze_panes(rows: int, columns: int) → None",
          "Freeze top rows and left columns. Use (0, 0) to unfreeze the sheet.\n\nRaises:\n    TypeError: A count is not an integer or is a bool.\n    ValueError: A count is negative or leaves no unfrozen row or column."
        ]
      ],
      "column_width": [
        [
          "column_width(column: str) → float | None",
          "Return an explicit column width, or None if unset.\n\nRaises:\n    TypeError: The column name is not a string.\n    ValueError: The column is not an uppercase name from A through XFD."
        ]
      ],
      "row_height": [
        [
          "row_height(row: int) → float | None",
          "Return an explicit row height, or None if unset.\n\nRaises:\n    TypeError: The row is not an integer or is a bool.\n    ValueError: The row is outside worksheet bounds."
        ]
      ],
      "frozen_panes": [
        [
          "frozen_panes() → tuple[int, int] | None",
          "Return frozen row and column counts, or None if unset."
        ]
      ],
      "insert_rows": [
        [
          "insert_rows(row: int, count: int=1, format_from: Literal['above', 'below']='above') → None",
          "Insert rows and adjust supported references and layout.\n\nArgs:\n    row: The 1-based row before which to insert.\n    count: A positive number of rows that fit within the worksheet.\n    format_from: Copy formatting from the row above or below.\n\nRaises:\n    TypeError: The row or count is not an integer or is a bool.\n    ValueError: Bounds or format are invalid, or pending writes need commit()."
        ]
      ],
      "add_table": [
        [
          "add_table(range: str, spec: TableSpec) → ExcelTable",
          "Create a table over an A1 range using the supplied specification.\n\nRaises:\n    ValueError: The range or table configuration is invalid."
        ]
      ],
      "tables": [
        [
          "tables() → list[ExcelTable]",
          "Return the tables attached to this worksheet."
        ]
      ],
      "table": [
        [
          "table(name: str) → ExcelTable",
          "Find a table by name, ignoring case.\n\nRaises:\n    ValueError: No table has that name."
        ]
      ],
      "merge": [
        [
          "merge(range: str) → None",
          "Merge an A1 range, keeping the upper-left cell's value.\n\nRaises:\n    ValueError: The range is invalid or conflicts with existing content."
        ]
      ],
      "unmerge": [
        [
          "unmerge(range: str) → None",
          "Remove a merge from an A1 range."
        ]
      ],
      "clear": [
        [
          "clear() → None",
          "Clear worksheet cells, layout, tables, and Pivot output.\n\nRaises:\n    ValueError: A table is used by a Pivot on another sheet."
        ]
      ],
      "range": [
        [
          "range(address: str) → Range",
          "Return a rectangular range selected by A1 notation.\n\nRaises:\n    ValueError: The address is invalid."
        ]
      ],
      "fill_range": [
        [
          "fill_range(address: str, value: _Scalar) → None",
          "Fill every cell in an A1 range with the same value.\n\nRaises:\n    ValueError: The number or range is invalid, the fill limit is exceeded,\n        or the range intersects a table header or totals row."
        ]
      ],
      "cell": [
        [
          "cell(address: str) → Cell",
          "Return a cell view at an A1 address; empty cells remain addressable.\n\nRaises:\n    ValueError: The address is invalid."
        ]
      ],
      "write": [
        [
          "write(address: str, *, text: str | _Missing, style: Style=...) → None",
          "Write one semantic value to a cell.\n\nUse exactly one of text, number, money, percent, boolean, blank=True,\ndate, datetime, time, formula, link, or error. All aliases except blank\naccept None, pandas.NA and pandas.NaT as blank values. These preserve\nthe direct style unless a replacement style is supplied and never apply\nthe alias's format. For other values, style.number_format takes precedence.\n\nThe number, money and percent aliases accept int, float and Decimal.\nNumbers must be finite and have at most 15 significant digits.\nA nonzero Decimal that would round to zero or lose significant digits\nas a subnormal float raises ValueError. The same limits apply to batch\nwrites and fills, where strings remain text and bool values remain booleans.\n\nUse ExcelTable.apply_spec to change table headers or totals. Direct\nstyles can still be set on those rows through Cell or Range.\n\nRaises:\n    TypeError: The alias is missing, ambiguous or unknown, or a numeric\n        alias receives an unsupported type such as str or bool.\n    ValueError: The address or value is invalid, or the cell belongs\n        to a table header or totals row."
        ],
        [
          "write(address: str, *, number: _Number | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, money: _Number | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, percent: _Number | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, boolean: bool | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, blank: Literal[True], style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, date: _date | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, datetime: _datetime | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, time: _time | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, formula: str | Formula | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, link: str | Link | _Missing, style: Style=...) → None",
          ""
        ],
        [
          "write(address: str, *, error: ExcelError | _Missing, style: Style=...) → None",
          ""
        ]
      ],
      "write_row": [
        [
          "write_row(address: str, values: Iterable[_Scalar]) → None",
          "Write consecutive values starting at an A1 cell.\n\nNone, pandas.NA and pandas.NaT write blanks and preserve direct styles.\n\nRaises:\n    ValueError: A number is invalid, the write exceeds worksheet bounds,\n        or it intersects a table header or totals row."
        ]
      ],
      "write_column": [
        [
          "write_column(address: str, values: Iterable[_Scalar]) → None",
          "Write values downward starting at an A1 cell.\n\nRaises:\n    ValueError: A number is invalid, the write exceeds worksheet bounds,\n        or it intersects a table header or totals row."
        ]
      ],
      "write_matrix": [
        [
          "write_matrix(address: str, values: Iterable[Iterable[_Scalar]] | Buffer, table: TableSpec) → ExcelTable",
          "Write a rectangular matrix, optionally creating an Excel table.\n\nReturns:\n    The created table when a table specification is supplied; otherwise None.\n\nRaises:\n    ValueError: A number is invalid, rows are ragged, bounds are exceeded,\n        or table data is invalid."
        ],
        [
          "write_matrix(address: str, values: Iterable[Iterable[_Scalar]] | Buffer, table: None=None) → None",
          "Write matrix data without creating an Excel table.\n\nRaises:\n    ValueError: The matrix intersects a table header or totals row."
        ]
      ],
      "write_dataframe": [
        [
          "write_dataframe(address: str, values: _DataFrame, table: TableSpec) → ExcelTable",
          "Write an Arrow, pandas, or Polars frame, optionally as a table.\n\nReturns:\n    The created table when a table specification is supplied; otherwise None.\n\nRaises:\n    ImportError: The required dataframe adapter is unavailable.\n    ValueError: Input or table data is unsupported."
        ],
        [
          "write_dataframe(address: str, values: _DataFrame, table: None=None) → None",
          "Write dataframe data without creating an Excel table.\n\nRaises:\n    ValueError: The frame intersects a table header or totals row."
        ]
      ]
    }
  },
  "Range": {
    "summary": "A rectangular worksheet region selected by A1 notation.",
    "members": {
      "merge": [
        [
          "merge() → None",
          "Merge this range, keeping the upper-left cell's value."
        ]
      ],
      "unmerge": [
        [
          "unmerge() → None",
          "Remove a merge from this range."
        ]
      ],
      "fill": [
        [
          "fill(value: _Scalar) → None",
          "Fill each cell with one value, subject to the public fill limit.\n\nRaises:\n    ValueError: A number is invalid, the range exceeds the fill limit,\n        or it intersects a table header or totals row."
        ]
      ],
      "clear": [
        [
          "clear() → None",
          "Clear values and styles in this range.\n\nRaises:\n    ValueError: The range includes a table header or totals row,\n        or crosses a table boundary."
        ]
      ],
      "set_style": [
        [
          "set_style(style: Style) → None",
          "Replace the style of every cell in this range."
        ]
      ],
      "set_named_style": [
        [
          "set_named_style(name: str) → None",
          "Apply a registered named style to every cell in this range.\n\nRaises:\n    KeyError: The style name is not registered."
        ]
      ],
      "patch_style": [
        [
          "patch_style(style: Style) → None",
          "Apply a partial style without replacing unspecified attributes."
        ]
      ]
    }
  },
  "Cell": {
    "summary": "A cell view with typed accessors and style operations.",
    "members": {
      "value": [
        [
          "value : str",
          "Return the cell's text representation; empty cells return an empty string."
        ]
      ],
      "style": [
        [
          "style : Style",
          "Return the resolved cell style."
        ]
      ],
      "type": [
        [
          "type : CellType",
          "Return the stored value kind."
        ]
      ],
      "number": [
        [
          "number : float",
          "Return the numeric value.\n\nRaises:\n    TypeError: The cell is not numeric."
        ]
      ],
      "boolean": [
        [
          "boolean : bool",
          "Return the Boolean value.\n\nRaises:\n    TypeError: The cell is not Boolean."
        ]
      ],
      "date": [
        [
          "date : _date",
          "Return the calendar date.\n\nRaises:\n    TypeError: The cell is not a date."
        ]
      ],
      "datetime": [
        [
          "datetime : _datetime",
          "Return the date and time.\n\nRaises:\n    TypeError: The cell is not a datetime."
        ]
      ],
      "formula": [
        [
          "formula : Formula",
          "Return the formula and its optional cached result.\n\nRaises:\n    TypeError: The cell is not a formula."
        ]
      ],
      "link": [
        [
          "link : Link",
          "Return the hyperlink.\n\nRaises:\n    TypeError: The cell is not a hyperlink."
        ]
      ],
      "error": [
        [
          "error : ExcelError",
          "Return the Excel error.\n\nRaises:\n    TypeError: The cell is not an error."
        ]
      ],
      "set_style": [
        [
          "set_style(style: Style) → None",
          "Replace this cell's style."
        ]
      ],
      "patch_style": [
        [
          "patch_style(style: Style) → None",
          "Apply a partial style without replacing unspecified attributes."
        ]
      ],
      "set_named_style": [
        [
          "set_named_style(name: str) → None",
          "Apply a registered named style to this cell.\n\nRaises:\n    KeyError: The style name is not registered."
        ]
      ],
      "clear": [
        [
          "clear() → None",
          "Clear this cell's value and style, removing any merge containing it.\n\nRaises:\n    ValueError: The cell belongs to a table header or totals row."
        ]
      ]
    }
  }
};
