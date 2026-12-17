use std::ops::Range;

use quick_xml::events::{BytesStart, Event};
use quick_xml::NsReader;

use super::{
    cell_range_reference, event_attribute, next_spreadsheet_tag, prefixed_table_columns_xml,
    spreadsheet_namespace, table_column_attributes, table_filter_reference, table_style_xml,
    TableData,
};
use crate::patcher::{edit_tag_attributes, tag_with_attributes};

pub(super) struct TableElement<'a> {
    tag: BytesStart<'a>,
    span: Range<usize>,
}

impl TableElement<'_> {
    pub fn attr(&self, name: &[u8]) -> Option<String> {
        event_attribute(&self.tag, name)
    }

    // Replace only the opening tag's contents. Keep the closing delimiter
    // and all children, including sortState and extension data.
    fn opening(&self) -> Range<usize> {
        let start = self.span.start + 1;
        start..start + self.tag.len()
    }
}

pub(super) struct TableXml<'a> {
    pub root: TableElement<'a>,
    filter: Option<TableElement<'a>>,
    column_span: Range<usize>,
    pub columns: Vec<TableElement<'a>>,
    pub style: Option<TableElement<'a>>,
}

impl<'a> TableXml<'a> {
    pub fn parse(xml: &'a str) -> Result<Self, String> {
        let mut reader = NsReader::from_str(xml);
        let (start, Event::Start(tag)) =
            next_spreadsheet_tag(&mut reader, |name| name == b"table")?
        else {
            return Err("invalid table definition".into());
        };
        let namespace = spreadsheet_namespace(&reader, &tag);
        let root = TableElement {
            tag,
            span: start..reader.buffer_position() as usize,
        };
        let mut filter = None;
        let mut columns = Vec::new();
        let mut style = None;
        let mut column_span = None;
        let mut columns_start = None;
        loop {
            let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
                if columns_start.is_some() {
                    name == b"tableColumn"
                } else {
                    matches!(name, b"tableColumns" | b"tableStyleInfo" | b"autoFilter")
                }
            })?;
            let (tag, empty) = match event {
                Event::Start(tag) => (tag, false),
                Event::Empty(tag) => (tag, true),
                Event::End(_) => {
                    let Some(open) = columns_start.take() else {
                        break;
                    };
                    column_span = Some(open..reader.buffer_position() as usize);
                    continue;
                }
                _ => return Err("incomplete table definition".into()),
            };
            let direct = spreadsheet_namespace(&reader, &tag) == namespace;
            if direct && tag.local_name().as_ref() == b"tableColumns" && !empty {
                columns_start = Some(start);
                continue;
            }
            if !empty {
                reader
                    .read_to_end(tag.name())
                    .map_err(|error| error.to_string())?;
            }
            if direct {
                let element = TableElement {
                    tag,
                    span: start..reader.buffer_position() as usize,
                };
                match element.tag.local_name().as_ref() {
                    b"tableColumn" => columns.push(element),
                    b"autoFilter" => filter = Some(element),
                    b"tableStyleInfo" => style = Some(element),
                    _ => {}
                }
            }
        }
        Ok(Self {
            root,
            filter,
            column_span: column_span.ok_or("invalid table columns")?,
            columns,
            style,
        })
    }

    pub fn patch(&self, xml: &str, table: &TableData) -> Result<String, String> {
        let prefix = self
            .root
            .tag
            .name()
            .prefix()
            .map(|name| format!("{}:", String::from_utf8_lossy(name.as_ref())))
            .unwrap_or_default();
        let totals = if table.totals.is_some() { "1" } else { "0" };
        let root = tag_with_attributes(
            &self.root.tag,
            &[
                ("name", &table.name),
                ("displayName", &table.name),
                ("ref", &cell_range_reference(table)),
                ("totalsRowShown", totals),
                ("totalsRowCount", totals),
            ],
        )?;
        let mut edits = vec![(self.root.opening(), root)];
        let reference = table_filter_reference(table);
        if let Some(filter) = &self.filter {
            edits.push((
                filter.opening(),
                tag_with_attributes(&filter.tag, &[("ref", &reference)])?,
            ));
        } else if table.has_header_row {
            let end = self.root.span.end;
            edits.push((
                end..end,
                format!(r#"<{prefix}autoFilter ref="{reference}"/>"#),
            ));
        }

        if self.columns.len() == table.headers.len() {
            for (column, header) in self.columns.iter().zip(&table.headers) {
                let mut tag =
                    edit_tag_attributes(&column.tag, &[], &["name", "totalsRowFunction"])?;
                tag.push_str(&table_column_attributes(table, header));
                edits.push((column.opening(), tag));
            }
        } else {
            edits.push((
                self.column_span.clone(),
                prefixed_table_columns_xml(table, &prefix),
            ));
        }
        match (&self.style, &table.style) {
            (Some(style), Some(name)) => {
                edits.push((
                    style.opening(),
                    tag_with_attributes(&style.tag, &[("name", name)])?,
                ));
            }
            (Some(style), None) if style.attr(b"name").is_some() => {
                edits.push((style.span.clone(), String::new()));
            }
            (None, Some(name)) => {
                let end = self.column_span.end;
                edits.push((end..end, table_style_xml(name, &prefix)));
            }
            (_, None) => {}
        }

        edits.sort_by_key(|(span, _)| (span.start, span.end));
        let mut output = String::new();
        let mut copied = 0;
        for (span, value) in edits {
            output.push_str(xml.get(copied..span.start).ok_or("invalid table element")?);
            output.push_str(&value);
            copied = span.end;
        }
        output.push_str(xml.get(copied..).ok_or("invalid table element")?);
        Ok(output)
    }
}
