use super::{sheet_delta, xml_offset};
use std::collections::{HashMap, HashSet};
use std::ops::Range;

use quick_xml::events::{BytesStart, Event};
use quick_xml::NsReader;
use ruxcel_domain::limits::{cell_range_or_cell, column_index};

use super::{
    cell_range_reference, decode_xstring, event_attribute, next_spreadsheet_tag, skip_xml_element,
    spreadsheet_namespace, table_column_attributes, table_filter_reference, table_style_xml,
    TableData,
};
use crate::patcher::{edit_tag_attributes, tag_with_attributes};

// Reserve surviving columns by name before treating an unmatched header as a
// rename. Otherwise growing the left edge gives a new column its neighbour's DXF.
pub(crate) fn table_column_sources(
    table: &TableData,
    names: impl Iterator<Item = String>,
) -> Vec<Option<usize>> {
    let source = names
        .enumerate()
        .map(|(index, name)| (name, index))
        .collect::<HashMap<_, _>>();
    let mut matched = table
        .headers
        .iter()
        .map(|name| source.get(name).copied())
        .collect::<Vec<_>>();
    let claimed = matched.iter().flatten().copied().collect::<HashSet<_>>();
    for (index, original) in matched.iter_mut().enumerate() {
        if original.is_none() && index < source.len() && !claimed.contains(&index) {
            *original = Some(index);
        }
    }
    matched
}

pub(super) struct TableElement<'a> {
    tag: BytesStart<'a>,
    span: Range<usize>,
}

impl TableElement<'_> {
    pub(crate) fn attr(&self, name: &[u8]) -> Option<String> {
        event_attribute(&self.tag, name)
    }

    fn prefix(&self) -> String {
        self.tag
            .name()
            .prefix()
            .map(|name| format!("{}:", String::from_utf8_lossy(name.as_ref())))
            .unwrap_or_default()
    }

    // Replace only the opening tag's contents. Keep the closing delimiter
    // and all children, including sortState and extension data.
    fn opening(&self) -> Range<usize> {
        let start = self.span.start + 1;
        start..start + self.tag.len()
    }

    fn reference_edit(&self, reference: &str) -> Result<(Range<usize>, String), String> {
        Ok((
            self.opening(),
            tag_with_attributes(&self.tag, &[("ref", reference)])?,
        ))
    }
}

pub(crate) struct TableXml<'a> {
    pub(super) root: TableElement<'a>,
    filter: Option<TableElement<'a>>,
    sort_refs: Vec<TableElement<'a>>,
    container: TableElement<'a>,
    pub(super) columns: Vec<TableElement<'a>>,
    pub(super) style: Option<TableElement<'a>>,
}

impl<'a> TableXml<'a> {
    pub(crate) fn parse(xml: &'a str) -> Result<Self, String> {
        let mut reader = NsReader::from_str(xml);
        let (start, Event::Start(tag)) =
            next_spreadsheet_tag(&mut reader, |name| name == b"table")?
        else {
            return Err("invalid table definition".into());
        };
        let namespace = spreadsheet_namespace(&reader, &tag);
        let root = TableElement {
            tag,
            span: start..xml_offset(reader.buffer_position()),
        };
        let mut filter = None;
        let mut sort_refs = Vec::new();
        let mut in_filter = false;
        let mut in_sort = false;
        let mut columns = Vec::new();
        let mut style = None;
        let mut container = None;
        let mut columns_start = None;
        loop {
            let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
                if columns_start.is_some() {
                    name == b"tableColumn"
                } else if in_sort {
                    name == b"sortCondition"
                } else if in_filter {
                    name == b"sortState"
                } else {
                    matches!(
                        name,
                        b"tableColumns" | b"tableStyleInfo" | b"autoFilter" | b"sortState"
                    )
                }
            })?;
            let (tag, empty) = match event {
                Event::Start(tag) => (tag, false),
                Event::Empty(tag) => (tag, true),
                Event::End(_) if in_sort => {
                    in_sort = false;
                    continue;
                }
                Event::End(_) if in_filter => {
                    in_filter = false;
                    continue;
                }
                Event::End(_) => {
                    let Some((open, tag)) = columns_start.take() else {
                        break;
                    };
                    container = Some(TableElement {
                        tag,
                        span: open..xml_offset(reader.buffer_position()),
                    });
                    continue;
                }
                _ => return Err("incomplete table definition".into()),
            };
            let direct = spreadsheet_namespace(&reader, &tag) == namespace;
            if !empty {
                match tag.local_name().as_ref() {
                    b"tableColumns" if direct => {
                        columns_start = Some((start, tag));
                        continue;
                    }
                    b"autoFilter" if direct => in_filter = true,
                    b"sortState" if direct => in_sort = true,
                    _ => {
                        skip_xml_element(&mut reader)?;
                    }
                }
            }
            if direct {
                let element = TableElement {
                    tag,
                    span: start..xml_offset(reader.buffer_position()),
                };
                match element.tag.local_name().as_ref() {
                    b"tableColumn" => columns.push(element),
                    b"autoFilter" => filter = Some(element),
                    b"sortState" | b"sortCondition" => sort_refs.push(element),
                    b"tableStyleInfo" => style = Some(element),
                    _ => {}
                }
            }
        }
        Ok(Self {
            root,
            filter,
            sort_refs,
            container: container.ok_or("invalid table columns")?,
            columns,
            style,
        })
    }

    fn move_sort_refs(
        &self,
        table: &TableData,
        resize_row_delta: isize,
        edits: &mut Vec<(Range<usize>, String)>,
    ) -> Result<(), String> {
        let Some((top, left, bottom, right)) = self
            .root
            .attr(b"ref")
            .and_then(|value| cell_range_or_cell(&value).ok())
        else {
            return Ok(());
        };
        let shift = sheet_delta(table.first_row, top)? - resize_row_delta;
        if shift == 0 {
            return Ok(());
        }
        // The source XML stays immutable across saves. Map each address from
        // that original table to its final row, retaining any A1 anchors.
        let moved = |address: &str| {
            let digits = address.find(|c: char| c.is_ascii_digit())?;
            let (prefix, number) = address.split_at(digits);
            let column = column_index(&prefix.trim_matches('$').to_ascii_uppercase())?;
            let row = number.parse::<usize>().ok()?.checked_sub(1)?;
            if !(top..=bottom).contains(&row) || !(left..=right).contains(&column) {
                return None;
            }
            let target = row.checked_add_signed(shift)?;
            (table.first_row..=table.last_row)
                .contains(&target)
                .then(|| format!("{prefix}{}", target + 1))
        };
        for element in &self.sort_refs {
            let Some(reference) = element.attr(b"ref") else {
                continue;
            };
            let mut cells = reference.splitn(2, ':');
            let Some(mut updated) = cells.next().and_then(moved) else {
                continue;
            };
            if let Some(last) = cells.next() {
                let Some(last) = moved(last) else {
                    continue;
                };
                updated.push(':');
                updated.push_str(&last);
            }
            edits.push(element.reference_edit(&updated)?);
        }
        Ok(())
    }

    // Repeating rows can move a table without changing its specification.
    // Keep the original columns, styling and absence of an optional filter.
    pub(crate) fn patch_range(&self, xml: &str, table: &TableData) -> Result<String, String> {
        let reference = cell_range_reference(table);
        if self.root.attr(b"ref").as_deref() == Some(&reference) {
            return Ok(xml.to_owned());
        }
        let mut edits = vec![self.root.reference_edit(&reference)?];
        self.move_sort_refs(table, 0, &mut edits)?;
        if let Some(filter) = &self.filter {
            edits.push(filter.reference_edit(&table_filter_reference(table))?);
        }
        Self::apply_edits(xml, edits)
    }

    pub(crate) fn patch(
        &self,
        xml: &str,
        table: &TableData,
        dxfs: &[Option<usize>],
        resize_row_delta: isize,
    ) -> Result<String, String> {
        let prefix = self.root.prefix();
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
        self.move_sort_refs(table, resize_row_delta, &mut edits)?;
        let reference = table_filter_reference(table);
        if let Some(filter) = &self.filter {
            edits.push(filter.reference_edit(&reference)?);
        } else if table.has_header_row && !table.body_rows().is_empty() {
            let end = self.root.span.end;
            edits.push((
                end..end,
                format!(r#"<{prefix}autoFilter ref="{reference}"/>"#),
            ));
        }

        if self.columns.len() != table.headers.len() {
            edits.push((
                self.container.opening(),
                tag_with_attributes(
                    &self.container.tag,
                    &[("count", &table.headers.len().to_string())],
                )?,
            ));
        }
        let sources = table_column_sources(
            table,
            self.columns
                .iter()
                .map(|column| decode_xstring(&column.attr(b"name").unwrap_or_default())),
        );
        let used = self
            .columns
            .iter()
            .filter_map(|column| column.attr(b"id")?.trim().parse::<u32>().ok())
            .collect::<HashSet<_>>();
        let mut available = (1..=u32::MAX).filter(|id| !used.contains(id));
        let end = self
            .columns
            .last()
            .map_or(self.container.opening().end + 1, |column| column.span.end);
        let column_prefix = self.container.prefix();
        for (index, header) in table.headers.iter().enumerate() {
            let attrs = table_column_attributes(table, header, dxfs.get(index).copied().flatten());
            let replacement = if let Some(source) = sources[index] {
                let column = &self.columns[source];
                let tag = edit_tag_attributes(
                    &column.tag,
                    &[],
                    &["name", "totalsRowFunction", "dataDxfId"],
                )?;
                let rest = &xml[column.opening().end..column.span.end];
                format!("<{tag}{attrs}{rest}")
            } else {
                let id = available.next().ok_or("no available table column id")?;
                format!(r#"<{column_prefix}tableColumn id="{id}"{attrs}/>"#)
            };
            let span = self
                .columns
                .get(index)
                .map_or(end..end, |column| column.span.clone());
            edits.push((span, replacement));
        }
        for removed in self.columns.iter().skip(table.headers.len()) {
            edits.push((removed.span.clone(), String::new()));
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
                let end = self.container.span.end;
                edits.push((end..end, table_style_xml(name, &prefix)));
            }
            (_, None) => {}
        }

        Self::apply_edits(xml, edits)
    }

    fn apply_edits(xml: &str, mut edits: Vec<(Range<usize>, String)>) -> Result<String, String> {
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
