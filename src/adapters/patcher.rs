use quick_xml::events::{BytesStart, Event};
use quick_xml::name::{PrefixDeclaration, ResolveResult};
use quick_xml::{NsReader, Reader};
use std::borrow::Cow;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::io::{Cursor, Read};
use std::ops::{Deref, Range};
use zip::{ZipArchive, ZipWriter};

use ruxcel_domain::limits::{cell_position, cell_range_or_cell, MAX_COLUMNS, MAX_ROWS};
use ruxcel_domain::operations::Position;
use ruxcel_domain::styles::{
    AlignmentData, BorderData, BorderSideData, ColorValue, FillData, FontData, SourceColor,
};
use ruxcel_domain::values::{CachedValue, CellValue, LinkData};
use ruxcel_domain::workbook::{FormulaGroup, FormulaGroupKind, TableData, WorkbookState};

use crate::classic_zip::{self, ZipBuffer};
use crate::ooxml::*;

type LinkRelationshipIds = HashMap<(usize, usize, usize), String>;
type LinkRelationshipParts = HashMap<usize, String>;
const UTF8_BOM: &[u8] = b"\xef\xbb\xbf";
const RELS_MIME: &str = "application/vnd.openxmlformats-package.relationships+xml";
const EMPTY_RELATIONSHIPS: &str = concat!(
    r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>"#,
    r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>"#,
);

struct PatchState<'a> {
    workbook: &'a WorkbookState,
    ooxml: &'a OoxmlMetadata,
    relationships: RelationshipParts,
}

impl Deref for PatchState<'_> {
    type Target = WorkbookState;

    fn deref(&self) -> &Self::Target {
        self.workbook
    }
}

fn table_key(table: &TableData) -> (usize, String) {
    (table.sheet, table.name.clone())
}

fn zip_text<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    name: &str,
) -> Result<String, String> {
    let mut file = archive.by_name(name).map_err(|error| error.to_string())?;
    let mut bytes = Vec::new();
    file.read_to_end(&mut bytes)
        .map_err(|error| error.to_string())?;
    String::from_utf8(bytes).map_err(|error| error.to_string())
}

// quick_xml offsets start after the BOM. Restore it when writing the source part.
fn xml_for_patch(mut bytes: Vec<u8>) -> Result<String, String> {
    if bytes.starts_with(UTF8_BOM) {
        bytes.drain(..UTF8_BOM.len());
    }
    String::from_utf8(bytes).map_err(|error| error.to_string())
}

pub(crate) fn patch_xlsx(
    origin: &[u8],
    workbook: &WorkbookState,
    metadata: &OoxmlMetadata,
) -> Result<Vec<u8>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let state = PatchState {
        workbook,
        ooxml: metadata,
        relationships: RelationshipParts::new(&archive),
    };
    fn set_or_insert_cell_style(
        xml: &mut String,
        reference: &str,
        style_id: usize,
        date_1904: bool,
    ) -> Result<(), String> {
        if let Some(cell) = find_cell(xml, reference)? {
            let start = cell.range.start + 1;
            let end = start + cell.tag.len();
            let replacement = tag_with_attributes(&cell.tag, &[("s", &style_id.to_string())])?;
            xml.replace_range(start..end, &replacement);
        } else {
            patch_cell(
                xml,
                reference,
                &CellValue::Blank,
                Some(style_id),
                date_1904,
                None,
            )?;
        }
        Ok(())
    }

    let origin_names = (0..archive.len())
        .map(|index| {
            archive
                .by_index(index)
                .map(|file| (file.name().to_owned(), index))
                .map_err(|error| error.to_string())
        })
        .collect::<Result<HashMap<_, _>, _>>()?;
    let added = new_worksheet_parts(&mut archive, &state, &origin_names)?;
    let (main_ns, relationship_ns) = if metadata.strict {
        (
            STRICT_MAIN_NS,
            "http://purl.oclc.org/ooxml/officeDocument/relationships",
        )
    } else {
        (
            MAIN_NS,
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        )
    };
    let mut sheet_parts = metadata.source_sheet_parts.clone();
    sheet_parts.extend(added.iter().map(|sheet| sheet.part.clone()));
    let sheet_indexes = sheet_parts
        .iter()
        .enumerate()
        .map(|(index, part)| (part.as_str(), index))
        .collect::<HashMap<_, _>>();
    let relationship_indexes = sheet_parts
        .iter()
        .enumerate()
        .map(|(index, part)| Ok((state.relationships.for_owner(part)?, index)))
        .collect::<Result<HashMap<_, _>, String>>()?;
    let source_style_count = metadata.source_xfs.records.len();
    let mut source_style_ids = metadata.source_style_ids.clone();
    source_style_ids.retain(|_, id| *id < source_style_count);
    let unbound_styles =
        source_style_count == 0 || source_style_ids.len() != metadata.source_style_ids.len();
    let (style_ids, styles_xml, dxfs) =
        patch_xlsx_styles(origin, workbook, source_style_ids, Some(metadata), &[])?;
    let (link_ids, mut link_relationships) =
        patch_xlsx_links(origin, &state, &sheet_parts, relationship_ns)?;
    let mut deleted_parts = cleared_table_parts(origin, &state, &metadata.source_sheet_parts)?;
    deleted_parts.extend(
        state
            .ooxml
            .deleted_tables
            .iter()
            .map(|table| table.part.clone()),
    );
    let deleted_table_relationships = deleted_table_relationships(origin, &state, &sheet_parts)?;
    let mut cleared_pivot_cache_parts = HashSet::new();
    let mut deleted_pivot_parts = HashSet::new();
    for pivot in cleared_pivots(origin, &state, &metadata.source_sheet_parts)? {
        deleted_pivot_parts.insert(state.relationships.for_owner(&pivot.table_part)?);
        deleted_pivot_parts.insert(pivot.table_part);
        if metadata
            .pivots
            .iter()
            .any(|current| current.cache_part == pivot.cache_part)
        {
            continue;
        }
        deleted_pivot_parts.insert(state.relationships.for_owner(&pivot.cache_part)?);
        deleted_pivot_parts.insert(pivot.cache_part.clone());
        deleted_pivot_parts.extend(pivot.cache_records.into_iter().filter(|records| {
            !metadata
                .pivots
                .iter()
                .any(|current| current.cache_records.contains(records))
        }));
        cleared_pivot_cache_parts.insert(pivot.cache_part);
    }
    deleted_parts.extend(deleted_pivot_parts.iter().cloned());
    let cleared_pivot_cache_ids = pivot_cache_ids(origin, &cleared_pivot_cache_parts)?;
    let table_parts = new_table_parts(origin, &state, &sheet_parts, &link_relationships)?;
    // Workbook.commit() drains pending writes, but their patches survive every save.
    let recalculate = metadata.recalculate_on_open
        || !metadata.patches.is_empty()
        || !metadata.clears.is_empty()
        || !metadata.clear_sheets.is_empty()
        || !metadata.row_insertions.is_empty()
        || !metadata.changed_panes.is_empty()
        || !workbook.styles.is_empty()
        || !added.is_empty()
        || !table_parts.is_empty()
        || !deleted_parts.is_empty()
        || metadata.tables.values().any(|table| table.dirty);
    let mut new_relationships = BTreeMap::new();
    // The final sheet determines which source hyperlink IDs are still in use.
    let mut order = (0..archive.len()).collect::<Vec<_>>();
    for (part, &worksheet) in &relationship_indexes {
        if let (Some(&rels), Some(&sheet)) = (
            origin_names.get(part),
            origin_names.get(&sheet_parts[worksheet]),
        ) {
            if rels < sheet {
                order.swap(rels, sheet);
            }
        } else if link_relationships.contains_key(&worksheet)
            || table_parts
                .iter()
                .any(|table| table.table.sheet == worksheet)
        {
            new_relationships.insert(part.as_str(), worksheet);
        }
    }
    let mut new_parts = Vec::new();
    let new_styles_part = if styles_xml.is_some() && metadata.styles_part.is_none() {
        let path = std::iter::once(STYLES_PART.to_owned())
            .chain((1..=usize::MAX).map(|id| format!("xl/styles{id}.xml")))
            .find(|path| {
                !origin_names
                    .keys()
                    .any(|name| name.eq_ignore_ascii_case(path))
            })
            .ok_or("no available styles part")?;
        Some(path)
    } else {
        None
    };
    if let Some(path) = &new_styles_part {
        new_parts.push(NewPart {
            path,
            worksheet: None,
            mime: STYLES_MIME,
        });
    }
    for sheet in &added {
        new_parts.push(NewPart {
            path: &sheet.part,
            worksheet: Some(sheet.name),
            mime: "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
        });
    }
    for table in &table_parts {
        new_parts.push(NewPart {
            path: &table.part,
            worksheet: Some(&state.worksheets[table.table.sheet]),
            mime: "application/vnd.openxmlformats-officedocument.spreadsheetml.table+xml",
        });
    }
    for (&path, &sheet) in &new_relationships {
        new_parts.push(NewPart {
            path,
            worksheet: Some(&state.worksheets[sheet]),
            mime: RELS_MIME,
        });
    }
    let removed = deleted_parts
        .iter()
        .filter(|part| origin_names.contains_key(*part))
        .count();
    classic_zip::check_entry_count(archive.len() - removed + new_parts.len())?;
    let mut removed_links = HashMap::<usize, HashSet<String>>::new();
    let mut output = ZipWriter::new(ZipBuffer::default());
    // Independent cursor on the same immutable bytes and parsed ZIP directory.
    let mut source = archive.clone();
    let originals = order.into_iter().map(|index| {
        let mut file = archive.by_index(index).map_err(|error| error.to_string())?;
        let mut contents = Vec::new();
        file.read_to_end(&mut contents)
            .map_err(|error| error.to_string())?;
        let candidate = (file.compression() == zip::CompressionMethod::Deflated
            && file.is_file()
            && file.size() == contents.len() as u64)
            .then_some(index);
        Ok::<_, String>((file.name().to_owned(), contents, candidate))
    });
    let new_sheets = added.iter().map(|sheet| {
        let xml = format!(
            r#"<worksheet xmlns="{main_ns}" xmlns:r="{relationship_ns}"><sheetData/></worksheet>"#
        );
        Ok((sheet.part.clone(), xml.into_bytes(), None))
    });
    for entry in originals.chain(new_sheets) {
        let (name, mut contents, candidate) = entry?;
        if !new_parts.is_empty() && name.ends_with(".rels") {
            check_relationship_targets(&name, &contents, |part| {
                check_part_reference(&new_parts, &name, part)
            })?;
        }
        if deleted_parts.contains(&name) {
            continue;
        }
        let had_bom = contents.starts_with(UTF8_BOM);
        let mut original_links = None;
        if let Some(&worksheet) = sheet_indexes.get(name.as_str()) {
            let mut xml = xml_for_patch(contents)?;
            // Row and column styles are not in the cell style map. Check them
            // against the old cellXfs before assigning any new indices.
            if unbound_styles || styles_xml.is_some() {
                remove_unbound_style_indices(&mut xml, source_style_count)?;
            }
            let links = worksheet_hyperlink_ids(&xml)?;
            if !links.is_empty() {
                original_links = Some((worksheet, links));
            }
            let repeated = state.ooxml.repeated_sheets.contains(&worksheet);
            let insertions = state
                .ooxml
                .row_insertions
                .iter()
                .filter(|(sheet, ..)| *sheet == worksheet);
            let first_shifted = if repeated {
                0
            } else {
                insertions
                    .clone()
                    .map(|(_, row, _)| *row)
                    .min()
                    .unwrap_or(MAX_ROWS)
            };
            anchor_implicit_blanks(&mut xml, worksheet, &state, first_shifted)?;
            let mut repeated_cells = Vec::new();
            if repeated {
                for (&(sheet, row, column), source) in &state.ooxml.unmapped_cells {
                    if sheet != worksheet {
                        continue;
                    }
                    // Copy raw cells before insertions and template clears change the source rows.
                    let raw = copy_template_cell(&xml, source.source_row, row, column)?;
                    repeated_cells.push((row, column, raw));
                }
            }
            let row_attributes = if repeated && !state.ooxml.clear_sheets.contains(&worksheet) {
                take_template_row_attributes(&mut xml)?
            } else {
                HashMap::new()
            };
            let mut cells_changed = repeated;
            for &(_, row, count) in insertions {
                cells_changed = true;
                insert_xml_rows(&mut xml, row, count)?;
            }
            if state.ooxml.clear_sheets.contains(&worksheet) {
                cells_changed = true;
                clear_sheet_data(&mut xml)?;
            } else {
                // Move source links before writing replacements at their old coordinates.
                patch_source_hyperlinks(&mut xml, worksheet, state.ooxml)?;
            }
            for &(_, row, column) in state
                .ooxml
                .template_clears
                .iter()
                .filter(|(index, ..)| *index == worksheet)
            {
                remove_cell(&mut xml, &cell_reference(row, column))?;
            }
            for (row, column, cell) in repeated_cells {
                patch_row(&mut xml, row + 1, RowEdit::SourceCell(column, &cell))?;
            }
            let batched = batch_patch_cells(&mut xml, worksheet, workbook, metadata, &style_ids);
            for (&(_, row, column), value) in state
                .ooxml
                .patches
                .iter()
                .filter(|((index, ..), _)| *index == worksheet)
            {
                cells_changed = true;
                if let CellValue::Formula(expression) = value {
                    if let Some(group) = state.formula_groups.iter().find(|group| {
                        group.sheet == worksheet
                            && group.anchor == (row, column)
                            && !matches!(group.kind, FormulaGroupKind::Shared(_))
                    }) {
                        patch_array_formula(&mut xml, group, expression)?;
                        continue;
                    }
                }
                if !batched {
                    patch_cell(
                        &mut xml,
                        &cell_reference(row, column),
                        value,
                        style_ids.get(&(worksheet, row, column)).copied(),
                        state.date_1904,
                        state.formula_caches.get(&(worksheet, row, column)),
                    )?;
                }
                if let CellValue::Link(target) = value {
                    let link = if target.internal {
                        format!("location=\"{}\"", xml_escape_attribute(&target.url))
                    } else {
                        let id = link_ids
                            .get(&(worksheet, row, column))
                            .ok_or_else(|| "missing hyperlink relationship".to_owned())?;
                        format!(r#"xmlns:r="{relationship_ns}" r:id="{id}""#)
                    };
                    patch_hyperlink(&mut xml, &cell_reference(row, column), &link)?;
                }
            }
            // A clear removes the old value even if a later style creates a blank.
            for &(_, row, column) in state
                .ooxml
                .clears
                .iter()
                .filter(|(index, ..)| *index == worksheet)
            {
                cells_changed = true;
                remove_cell(&mut xml, &cell_reference(row, column))?;
            }
            for (&(_, row, column), _) in state
                .styles
                .iter()
                .filter(|((index, ..), _)| styles_xml.is_some() && *index == worksheet)
            {
                cells_changed = true;
                // Batched replacements already contain the final style id.
                // A subsequent clear can still require a styled blank.
                let pos = (worksheet, row, column);
                if batched
                    && state.ooxml.patches.contains_key(&pos)
                    && !state.ooxml.clears.contains(&pos)
                {
                    continue;
                }
                set_or_insert_cell_style(
                    &mut xml,
                    &cell_reference(row, column),
                    *style_ids
                        .get(&(worksheet, row, column))
                        .ok_or("missing id for changed cell style")?,
                    state.date_1904,
                )?;
            }
            for (&(sheet, row), source) in &state.ooxml.row_attribute_sources {
                if sheet != worksheet || !repeated {
                    continue;
                }
                let attributes = row_attributes
                    .get(source)
                    .ok_or("missing source row formatting")?;
                let values = attributes
                    .iter()
                    .map(|(key, value)| (*key, value.as_str()))
                    .collect::<Vec<_>>();
                patch_row(&mut xml, row + 1, RowEdit::Attributes(&values))?;
            }
            if cells_changed {
                patch_sheet_dimension(&mut xml)?;
            }
            patch_layout(&mut xml, worksheet, &state)?;
            patch_merges(&mut xml, worksheet, &state.merges)?;
            patch_table_parts(
                &mut xml,
                main_ns,
                relationship_ns,
                deleted_table_relationships.get(&worksheet),
                table_parts
                    .iter()
                    .filter(|part| part.table.sheet == worksheet),
            )?;
            contents = xml.into_bytes();
        } else if name == "[Content_Types].xml"
            && (!deleted_parts.is_empty() || !new_parts.is_empty())
        {
            let mut xml = xml_for_patch(contents)?;
            patch_content_types(&mut xml, &new_parts, &deleted_parts)?;
            contents = xml.into_bytes();
        } else if metadata.styles_part.as_deref() == Some(&name) {
            if let Some(styles_xml) = &styles_xml {
                contents = styles_xml.as_bytes().to_vec();
            }
        } else if let Some(&worksheet) = relationship_indexes.get(&name) {
            let clear = state.ooxml.clear_sheets.contains(&worksheet);
            let links = removed_links.remove(&worksheet).unwrap_or_default();
            if clear
                || !links.is_empty()
                || link_relationships.contains_key(&worksheet)
                || table_parts.iter().any(|part| part.table.sheet == worksheet)
                || deleted_table_relationships.contains_key(&worksheet)
            {
                let mut relationships = match link_relationships.remove(&worksheet) {
                    Some(relationships) => relationships,
                    None => xml_for_patch(contents)?,
                };
                if clear || !links.is_empty() {
                    remove_relationships(&mut relationships, &links, clear)?;
                }
                if let Some(ids) = deleted_table_relationships.get(&worksheet) {
                    remove_relationships(&mut relationships, ids, false)?;
                }
                add_table_relationships(
                    &mut relationships,
                    relationship_ns,
                    table_parts
                        .iter()
                        .filter(|part| part.table.sheet == worksheet),
                )?;
                contents = relationships.into_bytes();
            }
        } else if name == "xl/_rels/workbook.xml.rels"
            && (!cleared_pivot_cache_ids.is_empty()
                || !added.is_empty()
                || new_styles_part.is_some())
        {
            let mut xml = xml_for_patch(contents)?;
            if !cleared_pivot_cache_ids.is_empty() {
                remove_relationships(&mut xml, &cleared_pivot_cache_ids, false)?;
            }
            for sheet in &added {
                append_relationship(
                    &mut xml,
                    &format!(
                        r#"Id="{}" Type="{relationship_ns}/worksheet" Target="{}""#,
                        sheet.relationship_id,
                        relative_part("xl/workbook.xml", &sheet.part)?
                    ),
                )?;
            }
            if let Some(path) = &new_styles_part {
                let id = available_relationship_ids(&xml)?
                    .next()
                    .ok_or("no available relationship ID")?;
                append_relationship(
                    &mut xml,
                    &format!(
                        r#"Id="{id}" Type="{relationship_ns}/styles" Target="{}""#,
                        relative_part("xl/workbook.xml", path)?
                    ),
                )?;
            }
            contents = xml.into_bytes();
        } else if name == "xl/workbook.xml" && recalculate {
            let mut xml = xml_for_patch(contents)?;
            if !cleared_pivot_cache_ids.is_empty() {
                remove_pivot_cache_entries(&mut xml, &cleared_pivot_cache_ids)?;
            }
            if !added.is_empty() {
                add_workbook_sheets(&mut xml, &added, relationship_ns)?;
            }
            request_recalculation(&mut xml)?;
            contents = xml.into_bytes();
        } else if let Some(pivot) = metadata
            .pivots
            .iter()
            .find(|pivot| pivot.cache_part == name)
        {
            let mut xml = xml_for_patch(contents)?;
            let renamed = pivot
                .source_table
                .as_deref()
                .filter(|_| pivot.source_renamed);
            patch_pivot_cache(&mut xml, renamed)?;
            contents = xml.into_bytes();
        } else if let Some(pivot) = metadata
            .pivots
            .iter()
            .find(|pivot| pivot.table_part == name)
        {
            let mut xml = xml_for_patch(contents)?;
            let range = pivot.output_range;
            let original = pivot_definition(&xml, range.sheet)?;
            if original.output_range != range {
                let reference = format!(
                    "{}:{}",
                    cell_reference(range.first_row, range.first_column),
                    cell_reference(range.last_row, range.last_column)
                );
                let updated = tag_with_attributes(&original.location, &[("ref", &reference)])?;
                let start = original.location_start;
                xml.replace_range(start..start + original.location.len(), &updated);
            }
            contents = xml.into_bytes();
        } else if let Some((table, original)) = state.tables.iter().find_map(|table| {
            let original = metadata.tables.get(&table_key(table))?;
            (original.part.as_deref() == Some(&name)
                && (original.dirty || metadata.repeated_sheets.contains(&table.sheet)))
            .then_some((table, original))
        }) {
            let xml = xml_for_patch(contents)?;
            let tags = TableXml::parse(&xml)?;
            contents = if original.dirty {
                tags.patch(&xml, table, dxfs.columns(table), original.resize_row_delta)?
            } else {
                tags.patch_range(&xml, table)?
            }
            .into_bytes();
        }
        // Check surviving links after removing the Pivot and Table relationships.
        // A vendor relationship may still need a part scheduled for deletion.
        if !deleted_parts.is_empty()
            && name
                .rsplit_once('.')
                .is_some_and(|(_, ext)| ext.eq_ignore_ascii_case("rels"))
        {
            check_relationship_targets(&name, &contents, |part| {
                if let Some(path) = deleted_parts
                    .iter()
                    .find(|path| path.eq_ignore_ascii_case(part))
                {
                    let kind = if deleted_pivot_parts.contains(path) {
                        "Pivot"
                    } else {
                        "Table"
                    };
                    return Err(format!("{name} references deleted {kind} part {part}"));
                }
                Ok(())
            })?;
        }
        let prefix = if had_bom && !contents.starts_with(UTF8_BOM) {
            UTF8_BOM
        } else {
            &[]
        };
        // Compare only after all direct and indirect edits, including BOM restoration.
        let chunks: [&[u8]; 2] = [prefix, &contents];
        if let Some(index) = candidate {
            if classic_zip::copy_unchanged_deflate(&mut output, &mut source, index, &chunks)? {
                continue;
            }
        }
        // A raw copy above proved byte-for-byte equality, so it cannot
        // remove any relationship. Re-scan only sheets we must write.
        if let Some((worksheet, mut links)) = original_links {
            let xml = std::str::from_utf8(&contents).map_err(|error| error.to_string())?;
            let current = worksheet_hyperlink_ids(xml)?;
            links.retain(|id| !current.contains(id));
            if !links.is_empty() {
                removed_links.insert(worksheet, links);
            }
        }
        classic_zip::write_part(&mut output, &name, &chunks)?;
    }
    if let (Some(path), Some(xml)) = (new_styles_part, styles_xml) {
        classic_zip::write_part(&mut output, &path, &[xml.as_bytes()])?;
    }
    for (relationship, sheet) in new_relationships {
        let mut relationships = link_relationships
            .remove(&sheet)
            .unwrap_or_else(|| EMPTY_RELATIONSHIPS.to_owned());
        add_table_relationships(
            &mut relationships,
            relationship_ns,
            table_parts.iter().filter(|part| part.table.sheet == sheet),
        )?;
        classic_zip::write_part(&mut output, relationship, &[relationships.as_bytes()])?;
    }
    for part in &table_parts {
        let xml = table_xml_in_namespace(&part.table, part.id, main_ns, dxfs.columns(&part.table));
        classic_zip::write_part(&mut output, &part.part, &[xml.as_bytes()])?;
    }
    classic_zip::finish(output)
}

struct NewWorksheet<'a> {
    name: &'a str,
    id: u32,
    relationship_id: String,
    part: String,
}

fn new_worksheet_parts<'a>(
    archive: &mut ZipArchive<Cursor<&[u8]>>,
    state: &'a PatchState<'_>,
    origin_names: &HashMap<String, usize>,
) -> Result<Vec<NewWorksheet<'a>>, String> {
    let names = &state.worksheets[state.ooxml.source_sheet_parts.len()..];
    if names.is_empty() {
        return Ok(Vec::new());
    }
    let relationships = zip_text(archive, "xl/_rels/workbook.xml.rels")?;
    let mut relationship_ids = available_relationship_ids(&relationships)?;
    let reserved = origin_names
        .keys()
        .map(|name| name.to_ascii_lowercase())
        .collect::<HashSet<_>>();
    let mut ids = (1..=u32::MAX).filter(|id| {
        !state.ooxml.source_sheet_ids.contains(id)
            && !reserved.contains(&format!("xl/worksheets/sheet{id}.xml"))
            && !reserved.contains(&format!("xl/worksheets/_rels/sheet{id}.xml.rels"))
    });
    let mut sheets = Vec::new();
    for name in names {
        let id = ids.next().ok_or("no available worksheet ID")?;
        sheets.push(NewWorksheet {
            name,
            id,
            relationship_id: relationship_ids
                .next()
                .ok_or("no available relationship ID")?,
            part: format!("xl/worksheets/sheet{id}.xml"),
        });
    }
    Ok(sheets)
}

struct NewPart<'a> {
    path: &'a str,
    worksheet: Option<&'a str>,
    mime: &'static str,
}

fn next_internal_relationship<'a>(
    reader: &mut NsReader<&'a [u8]>,
) -> Result<Option<BytesStart<'a>>, String> {
    loop {
        match next_relationship_tag(reader)?.1 {
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"Relationship"
                    && event_attribute(&tag, b"TargetMode").as_deref() != Some("External") =>
            {
                return Ok(Some(tag));
            }
            Event::Eof => return Ok(None),
            _ => {}
        }
    }
}

// Decode for validation only. Unmodified .rels keep their original bytes.
pub(crate) fn relationship_xml_for_check(contents: &[u8]) -> Result<Cow<'_, str>, String> {
    let from_bytes: fn([u8; 2]) -> u16 = match contents {
        [0xff, 0xfe, ..] => u16::from_le_bytes,
        [0xfe, 0xff, ..] => u16::from_be_bytes,
        _ => {
            return std::str::from_utf8(contents)
                .map(Cow::Borrowed)
                .map_err(|error| error.to_string())
        }
    };
    let pairs = contents[2..].chunks_exact(2);
    if !pairs.remainder().is_empty() {
        return Err("truncated UTF-16 code unit".to_owned());
    }
    char::decode_utf16(pairs.map(|pair| from_bytes([pair[0], pair[1]])))
        .collect::<Result<String, _>>()
        .map(Cow::Owned)
        .map_err(|error| error.to_string())
}

fn check_relationship_targets(
    source: &str,
    contents: &[u8],
    check: impl Fn(&str) -> Result<(), String>,
) -> Result<(), String> {
    let directory = part_directory(source);
    if !directory
        .rsplit('/')
        .next()
        .is_some_and(|name| name.eq_ignore_ascii_case("_rels"))
    {
        return Ok(());
    }
    // Targets are relative to the owning part, not its _rels directory.
    let base = part_directory(directory);
    let xml = relationship_xml_for_check(contents).map_err(|error| format!("{source}: {error}"))?;
    let mut reader = NsReader::from_str(&xml);
    while let Some(tag) = next_internal_relationship(&mut reader)? {
        if let Some(target) = event_attribute(&tag, b"Target") {
            check(&normalize_part(base, &target))?;
        }
    }
    Ok(())
}

// A reference without a ZIP entry must not silently acquire a new target.
fn check_part_reference(parts: &[NewPart<'_>], source: &str, part: &str) -> Result<(), String> {
    if let Some(item) = parts
        .iter()
        .find(|item| item.path.eq_ignore_ascii_case(part))
    {
        let mut error = format!("{source} references missing part {}", item.path);
        if let Some(name) = item.worksheet {
            error.push_str(&format!(" for worksheet {name}"));
        }
        return Err(error);
    }
    Ok(())
}

fn request_recalculation(xml: &mut String) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let (prefix, start, event) = spreadsheet_section(&mut reader, "workbook", b"calcPr", |name| {
        matches!(
            name,
            b"oleSize"
                | b"customWorkbookViews"
                | b"pivotCaches"
                | b"smartTagPr"
                | b"smartTagTypes"
                | b"webPublishing"
                | b"fileRecoveryPr"
                | b"webPublishObjects"
                | b"extLst"
        )
    })?;
    if let Event::Start(tag) | Event::Empty(tag) = event {
        let updated = tag_with_attributes(&tag, &[("fullCalcOnLoad", "1")])?;
        xml.replace_range(start + 1..start + 1 + tag.len(), &updated);
    } else {
        xml.insert_str(start, &format!(r#"<{prefix}calcPr fullCalcOnLoad="1"/>"#));
    }
    Ok(())
}

fn add_workbook_sheets(
    xml: &mut String,
    sheets: &[NewWorksheet<'_>],
    relationship_ns: &str,
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    loop {
        let (_, event) =
            next_spreadsheet_tag(&mut reader, |name| matches!(name, b"workbook" | b"sheets"))?;
        match event {
            Event::Start(tag) if tag.local_name().as_ref() == b"sheets" => {
                let namespace = namespace_attribute(&reader, &tag)?;
                let content = reader
                    .read_to_end(tag.name())
                    .map_err(|error| error.to_string())?;
                let mut entries = String::new();
                for sheet in sheets {
                    entries.push_str(&format!(
                        r#"<sheet{namespace} xmlns:r="{relationship_ns}" name="{}" sheetId="{}" r:id="{}"/>"#,
                        xml_escape_attribute(sheet.name), sheet.id, sheet.relationship_id
                    ));
                }
                xml.insert_str(xml_offset(content.end), &entries);
                return Ok(());
            }
            Event::Eof => return Err("missing workbook sheets".to_owned()),
            _ => {}
        }
    }
}

fn cleared_table_parts(
    origin: &[u8],
    state: &PatchState<'_>,
    sheet_parts: &[String],
) -> Result<HashSet<String>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut parts = HashSet::new();
    for sheet in &state.ooxml.clear_sheets {
        let Some(sheet_part) = sheet_parts.get(*sheet) else {
            continue;
        };
        let worksheet = zip_text(&mut archive, sheet_part).map_err(|error| error.to_string())?;
        let relationships =
            zip_text(&mut archive, &state.relationships.for_owner(sheet_part)?).unwrap_or_default();
        for id in worksheet_part_ids(&worksheet, b"tableParts", b"tablePart")? {
            let Some(target) = relationship_target(&relationships, &id) else {
                continue;
            };
            let directory = part_directory(sheet_part);
            parts.insert(normalize_part(directory, &target));
        }
    }
    Ok(parts)
}

fn deleted_table_relationships(
    origin: &[u8],
    state: &PatchState<'_>,
    sheet_parts: &[String],
) -> Result<HashMap<usize, HashSet<String>>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut deleted = HashMap::<usize, HashSet<String>>::new();
    for table in &state.ooxml.deleted_tables {
        let sheet_part = &sheet_parts[table.sheet];
        let relationships = zip_text(&mut archive, &state.relationships.for_owner(sheet_part)?)?;
        let directory = part_directory(sheet_part);
        let mut reader = NsReader::from_str(&relationships);
        while let Some(tag) = next_internal_relationship(&mut reader)? {
            if event_attribute(&tag, b"Target")
                .is_some_and(|target| normalize_part(directory, &target) == table.part)
            {
                deleted
                    .entry(table.sheet)
                    .or_default()
                    .extend(event_attribute(&tag, b"Id"));
            }
        }
    }
    Ok(deleted)
}

fn patch_pivot_cache(xml: &mut String, table: Option<&str>) -> Result<(), String> {
    let tags = pivot_cache_tags(xml)?;
    let definition = tag_with_attributes(&tags.definition, &[("refreshOnLoad", "1")])?;
    let definition_range = tags.definition_start..tags.definition_start + tags.definition.len();
    // Patch the child first so changing the root tag cannot shift its offset.
    if let Some(name) = table {
        if event_attribute(&tags.source, b"name").as_deref() != Some(name) {
            let source = tag_with_attributes(&tags.source, &[("name", name)])?;
            xml.replace_range(
                tags.source_start..tags.source_start + tags.source.len(),
                &source,
            );
        }
    }
    xml.replace_range(definition_range, &definition);
    Ok(())
}

fn cleared_pivots(
    origin: &[u8],
    state: &PatchState<'_>,
    sheet_parts: &[String],
) -> Result<Vec<PivotData>, String> {
    read_pivots(origin, &state.worksheets, sheet_parts)
        .map_err(|error| error.to_string())
        .map(|pivots| {
            pivots
                .into_iter()
                .filter(|pivot| {
                    !state
                        .ooxml
                        .pivots
                        .iter()
                        .any(|current| current.table_part == pivot.table_part)
                })
                .collect()
        })
}

fn pivot_cache_ids(
    origin: &[u8],
    cache_parts: &HashSet<String>,
) -> Result<HashSet<String>, String> {
    if cache_parts.is_empty() {
        return Ok(HashSet::new());
    }
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let relationships = zip_text(&mut archive, "xl/_rels/workbook.xml.rels")?;
    let mut reader = NsReader::from_str(&relationships);
    let mut ids = HashSet::new();
    while let Some(tag) = next_internal_relationship(&mut reader)? {
        if event_attribute(&tag, b"Type")
            .as_deref()
            .and_then(office_relationship_name)
            == Some("pivotCacheDefinition")
            && event_attribute(&tag, b"Target")
                .is_some_and(|target| cache_parts.contains(&normalize_part("xl", &target)))
        {
            ids.extend(event_attribute(&tag, b"Id"));
        }
    }
    Ok(ids)
}

fn new_table_parts(
    origin: &[u8],
    state: &PatchState<'_>,
    sheet_parts: &[String],
    link_relationships: &LinkRelationshipParts,
) -> Result<Vec<TablePart>, String> {
    let mut tables = state
        .tables
        .iter()
        .filter(|table| {
            state
                .ooxml
                .tables
                .get(&table_key(table))
                .is_none_or(|metadata| metadata.part.is_none())
        })
        .peekable();
    if tables.peek().is_none() {
        return Ok(Vec::new());
    }
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut names = archive
        .file_names()
        .map(str::to_ascii_lowercase)
        .collect::<HashSet<_>>();
    let mut table_ids = HashSet::new();
    let mut relationship_ids = HashMap::new();
    for (sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let relationships = match link_relationships.get(&sheet) {
            Some(relationships) => relationships.clone(),
            None => zip_text(&mut archive, &state.relationships.for_owner(sheet_part)?)
                .unwrap_or_default(),
        };
        relationship_ids.insert(sheet, available_relationship_ids(&relationships)?);
        let mut reader = NsReader::from_str(&relationships);
        while let Some(tag) = next_internal_relationship(&mut reader)? {
            let Some(target) = table_relationship_target(&tag) else {
                continue;
            };
            let part = normalize_part(part_directory(sheet_part), &target);
            if !names.contains(&part.to_ascii_lowercase()) {
                continue;
            }
            let xml = zip_text(&mut archive, &part)?;
            let mut reader = NsReader::from_str(&xml);
            let (_, event) = next_spreadsheet_tag(&mut reader, |name| name == b"table")?;
            if let Event::Start(table) | Event::Empty(table) = event {
                let id = event_attribute(&table, b"id")
                    .and_then(|id| id.trim().parse::<usize>().ok())
                    .ok_or_else(|| format!("{part}: invalid table id"))?;
                table_ids.insert(id);
            }
        }
    }
    let mut number = 1;
    let mut id = 1;
    let mut parts = Vec::new();
    for table in tables {
        while names.contains(&format!("xl/tables/table{number}.xml")) {
            number += 1;
        }
        let part = format!("xl/tables/table{number}.xml");
        names.insert(part.clone());
        while table_ids.contains(&id) {
            id += 1;
        }
        table_ids.insert(id);
        let relationship_id = relationship_ids
            .get_mut(&table.sheet)
            .and_then(Iterator::next)
            .ok_or_else(|| "invalid table worksheet".to_owned())?;
        parts.push(TablePart {
            table: table.clone(),
            target: relative_part(&sheet_parts[table.sheet], &part)?,
            part,
            relationship_id,
            id,
        });
        number += 1;
        id += 1;
    }
    Ok(parts)
}

fn patch_table_parts<'a>(
    xml: &mut String,
    main_ns: &str,
    relationship_ns: &str,
    deleted: Option<&HashSet<String>>,
    parts: impl Iterator<Item = &'a TablePart>,
) -> Result<(), String> {
    let mut parts = parts.peekable();
    if parts.peek().is_none() && deleted.is_none() {
        return Ok(());
    }
    let mut reader = NsReader::from_str(xml);
    let (prefix, start, event) =
        worksheet_section(&mut reader, b"tableParts", |name| name == b"extLst")?;
    let mut contents = String::new();
    let mut count = 0;
    if let Event::Start(parent) = &event {
        let mut copied = xml_offset(reader.buffer_position());
        let close = visit_worksheet_parts(&mut reader, parent, b"tablePart", |range, _, id| {
            if deleted.zip(id).is_some_and(|(ids, id)| ids.contains(&id)) {
                contents.push_str(&xml[copied..range.start]);
                copied = range.end;
            } else {
                count += 1;
            }
            Ok(())
        })?;
        contents.push_str(&xml[copied..close]);
    }
    for part in parts {
        contents.push_str(&format!(
            r#"<tablePart xmlns="{main_ns}" xmlns:r="{relationship_ns}" r:id="{}"/>"#,
            part.relationship_id
        ));
        count += 1;
    }
    let end = match &event {
        Event::Start(_) | Event::Empty(_) => xml_offset(reader.buffer_position()),
        _ => start,
    };
    if count == 0 {
        xml.replace_range(start..end, "");
        return Ok(());
    }
    let (opening, name) = match event {
        Event::Start(tag) | Event::Empty(tag) => (
            tag_with_attributes(&tag, &[("count", &count.to_string())])?,
            String::from_utf8_lossy(tag.name().as_ref()).into_owned(),
        ),
        _ => (
            format!(r#"{prefix}tableParts count="{count}""#),
            format!("{prefix}tableParts"),
        ),
    };
    xml.replace_range(start..end, &format!("<{opening}>{contents}</{name}>"));
    Ok(())
}

fn patch_content_types(
    xml: &mut String,
    parts: &[NewPart<'_>],
    deleted_parts: &HashSet<String>,
) -> Result<(), String> {
    if parts.is_empty() && deleted_parts.is_empty() {
        return Ok(());
    }
    let mut reader = NsReader::from_str(xml);
    let root = match next_content_type_tag(&mut reader)?.1 {
        Event::Start(tag) if tag.local_name().as_ref() == b"Types" => tag,
        _ => return Err("invalid content types".to_owned()),
    };
    let namespace = namespace_attribute(&reader, &root)?;
    let mut rels_default = false;
    let mut removed = Vec::new();
    let end = loop {
        let (start, event) = next_content_type_tag(&mut reader)?;
        match &event {
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"Default" => {
                rels_default |= event_attribute(tag, b"Extension")
                    .is_some_and(|ext| ext.eq_ignore_ascii_case("rels"))
                    && event_attribute(tag, b"ContentType").as_deref() == Some(RELS_MIME);
            }
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"Override" => {
                let Some(part) = event_attribute(tag, b"PartName") else {
                    continue;
                };
                let part = normalize_part("", &part);
                if deleted_parts
                    .iter()
                    .any(|deleted| deleted.eq_ignore_ascii_case(&part))
                {
                    if matches!(event, Event::Start(_)) {
                        reader
                            .read_to_end(tag.name())
                            .map_err(|error| error.to_string())?;
                    }
                    removed.push(start..xml_offset(reader.buffer_position()));
                } else {
                    check_part_reference(parts, "[Content_Types].xml", &part)?;
                }
            }
            Event::End(tag) if tag.name() == root.name() => break start,
            Event::Eof => return Err("invalid content types".to_owned()),
            _ => {}
        }
    };
    let mut overrides = String::new();
    for part in parts {
        if part.mime == RELS_MIME && rels_default {
            continue;
        }
        overrides.push_str(&format!(
            r#"<Override PartName="/{}" ContentType="{}"{namespace}/>"#,
            xml_escape_attribute(part.path),
            part.mime
        ));
    }
    xml.insert_str(end, &overrides);
    for range in removed.into_iter().rev() {
        xml.replace_range(range, "");
    }
    Ok(())
}

fn add_table_relationships<'a>(
    xml: &mut String,
    relationship_ns: &str,
    parts: impl Iterator<Item = &'a TablePart>,
) -> Result<(), String> {
    for part in parts {
        append_relationship(
            xml,
            &format!(
                r#"Id="{}" Type="{relationship_ns}/table" Target="{}""#,
                part.relationship_id, part.target
            ),
        )?;
    }
    Ok(())
}

fn available_relationship_ids(xml: &str) -> Result<impl Iterator<Item = String>, String> {
    let mut reader = NsReader::from_str(xml);
    let mut used = HashSet::new();
    loop {
        match next_relationship_tag(&mut reader)?.1 {
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"Relationship" =>
            {
                used.extend(event_attribute(&tag, b"Id"));
            }
            Event::Eof => break,
            _ => {}
        }
    }
    Ok((1..=usize::MAX)
        .map(|id| format!("rId{id}"))
        .filter(move |id| !used.contains(id)))
}

fn remove_relationships(
    xml: &mut String,
    ids: &HashSet<String>,
    clear_worksheet: bool,
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let mut removed = Vec::new();
    loop {
        let (start, event) = next_relationship_tag(&mut reader)?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"Relationship" =>
            {
                tag
            }
            Event::Eof => break,
            _ => continue,
        };
        let clear_part = clear_worksheet
            && (table_relationship_target(tag).is_some()
                || event_attribute(tag, b"Type")
                    .as_deref()
                    .and_then(office_relationship_name)
                    == Some("pivotTable"));
        if matches!(event, Event::Start(_)) {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
        if clear_part || event_attribute(tag, b"Id").is_some_and(|id| ids.contains(&id)) {
            removed.push(start..xml_offset(reader.buffer_position()));
        }
    }
    for range in removed.into_iter().rev() {
        xml.replace_range(range, "");
    }
    Ok(())
}

fn remove_pivot_cache_entries(xml: &mut String, ids: &HashSet<String>) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let (_, Event::Start(_)) = next_spreadsheet_tag(&mut reader, |name| name == b"workbook")?
    else {
        return Err("invalid workbook".to_owned());
    };
    let (start, Event::Start(parent)) =
        next_spreadsheet_tag(&mut reader, |name| name == b"pivotCaches")?
    else {
        return Err("missing pivot caches".to_owned());
    };
    let mut removed = Vec::new();
    let mut keep_container = false;
    visit_worksheet_parts(&mut reader, &parent, b"pivotCache", |range, _, id| {
        if id.is_some_and(|id| ids.contains(&id)) {
            removed.push(range);
        } else {
            keep_container = true;
        }
        Ok(())
    })?;
    if keep_container {
        for range in removed.into_iter().rev() {
            xml.replace_range(range, "");
        }
    } else {
        xml.replace_range(start..xml_offset(reader.buffer_position()), "");
    }
    Ok(())
}

fn patch_xlsx_links(
    origin: &[u8],
    state: &PatchState<'_>,
    sheet_parts: &[String],
    relationship_ns: &str,
) -> Result<(LinkRelationshipIds, LinkRelationshipParts), String> {
    let mut links = state
        .ooxml
        .patches
        .iter()
        .filter_map(|(position, value)| match value {
            CellValue::Link(target) if !target.internal => Some((*position, target)),
            _ => None,
        })
        .collect::<Vec<_>>();
    links.sort_by_key(|(position, _)| *position);
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut ids = HashMap::new();
    let mut parts = HashMap::new();
    for (sheet, group) in &links.into_iter().fold(
        HashMap::<usize, Vec<((usize, usize, usize), &LinkData)>>::new(),
        |mut groups, (position, target)| {
            groups
                .entry(position.0)
                .or_default()
                .push((position, target));
            groups
        },
    ) {
        let path = state.relationships.for_owner(&sheet_parts[*sheet])?;
        let mut relationships = if let Ok(mut part) = archive.by_name(&path) {
            let mut bytes = Vec::new();
            part.read_to_end(&mut bytes)
                .map_err(|error| error.to_string())?;
            xml_for_patch(bytes)?
        } else {
            EMPTY_RELATIONSHIPS.to_owned()
        };
        let mut available = available_relationship_ids(&relationships)?;
        for (position, target) in group {
            let id = available
                .next()
                .ok_or_else(|| "no available relationship ID".to_owned())?;
            append_relationship(
                &mut relationships,
                &format!(
                    r#"Id="{id}" Type="{relationship_ns}/hyperlink" Target="{}" TargetMode="External""#,
                    xml_escape_attribute(&target.url)
                ),
            )?;
            ids.insert(*position, id);
        }
        parts.insert(*sheet, relationships);
    }
    Ok((ids, parts))
}

fn append_relationship(xml: &mut String, attributes: &str) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let (_, root) = next_relationship_tag(&mut reader)?;
    let tag = match &root {
        Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"Relationships" => {
            tag
        }
        _ => return Err("invalid worksheet relationships".to_owned()),
    };
    let namespace = namespace_attribute(&reader, tag)?;
    let child = format!("<Relationship {attributes}{namespace}/>");
    if matches!(root, Event::Empty(_)) {
        let end = xml_offset(reader.buffer_position());
        xml.replace_range(end - 2..end, &expand_empty(tag, &child));
    } else {
        let content = reader
            .read_to_end(tag.name())
            .map_err(|error| error.to_string())?;
        xml.insert_str(xml_offset(content.end), &child);
    }
    Ok(())
}

// A stale index must not bind to a newly appended Style.
fn remove_unbound_style_indices(xml: &mut String, source_count: usize) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet")?;
    let mut replacements = Vec::new();
    loop {
        let (start, event) = next_worksheet_child(&mut reader, namespace, |name| {
            matches!(name, b"sheetData" | b"row" | b"c" | b"cols" | b"col")
        })?;
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::Eof => break,
            _ => continue,
        };
        let remove: &[&str] = match tag.local_name().as_ref() {
            b"c" => &["s"],
            b"row" => &["s", "customFormat"],
            b"col" => &["style"],
            _ => continue,
        };
        if event_attribute(&tag, remove[0].as_bytes()).is_some_and(|value| {
            !value
                .trim()
                .parse::<usize>()
                .is_ok_and(|id| id < source_count)
        }) {
            let updated = edit_tag_attributes(&tag, &[], remove)?;
            replacements.push((start + 1..start + 1 + tag.len(), updated));
        }
    }
    for (range, updated) in replacements.into_iter().rev() {
        xml.replace_range(range, &updated);
    }
    Ok(())
}

fn default_styles_xml(strict: bool) -> String {
    let namespace = if strict { STRICT_MAIN_NS } else { MAIN_NS };
    format!(
        r#"<styleSheet xmlns="{namespace}">
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>"#
    )
}

pub(crate) fn patch_xlsx_styles(
    origin: &[u8],
    workbook: &WorkbookState,
    mut style_ids: CellStyleIds,
    metadata: Option<&OoxmlMetadata>,
    samples: &[(
        ruxcel_domain::operations::Position,
        ruxcel_domain::styles::StyleData,
    )],
) -> Result<(CellStyleIds, Option<String>, TableDxfIds), String> {
    let direct_styles = &workbook.styles;
    let mut dxfs = TableDxfIds::default();
    let tables = workbook
        .tables
        .iter()
        .filter_map(|table| {
            let original = metadata.and_then(|m| m.tables.get(&table_key(table)));
            if original.is_some_and(|t| !t.dirty) {
                return None;
            }
            let source = original.map_or(&[][..], |t| t.columns.as_slice());
            (!table.column_formats.is_empty() || source.iter().any(|(_, id)| id.is_some()))
                .then_some((table, source))
        })
        .collect::<Vec<_>>();
    if direct_styles.is_empty() && samples.is_empty() && tables.is_empty() {
        return Ok((style_ids, None, dxfs));
    }
    // The writer always provides styles.xml. An opened Workbook may have no stylesheet.
    let (mut xml, source_xfs) = match metadata {
        None => (xml_for_patch(read_styles_xml(origin)?.into_bytes())?, None),
        Some(meta) => {
            if let Some(part) = &meta.styles_part {
                let mut archive =
                    ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
                let xml = read_styles_part(&mut archive, part)?;
                (xml_for_patch(xml.into_bytes())?, Some(&meta.source_xfs))
            } else {
                // Plain writes also carry the default direct Style in the IR.
                let default = default_style();
                if tables.is_empty() && direct_styles.values().all(|style| style == &default) {
                    return Ok((style_ids, None, dxfs));
                }
                (default_styles_xml(meta.strict), None)
            }
        }
    };
    let mut fonts = StylePartIds::new(
        "fonts",
        source_xfs.map(|x| &x.fonts),
        style_font_xml(&default_font()),
    );
    let mut fills = StylePartIds::new(
        "fills",
        source_xfs.map(|x| &x.fills),
        style_fill_xml(&default_fill()),
    );
    let mut borders = StylePartIds::new(
        "borders",
        source_xfs.map(|x| &x.borders),
        style_border_xml(&BorderData::default()),
    );
    if metadata.is_none() {
        // Only the writer guarantees a plain fill and border at index zero.
        // Its first font can carry a theme color.
        fills.values.insert(fills.default.clone(), 0);
        borders.values.insert(borders.default.clone(), 0);
    } else {
        if fonts.components.count == 0 {
            fonts.ensure_default(&mut xml)?;
        }
        if fills.components.count == 0 {
            fills.ensure_default(&mut xml)?;
            fills.id(
                &mut xml,
                r#"<fill><patternFill patternType="gray125"/></fill>"#.to_owned(),
            )?;
        }
        if borders.components.count == 0 {
            borders.ensure_default(&mut xml)?;
        }
        if source_xfs.is_some_and(|xfs| xfs.records.is_empty()) {
            let font = fonts.ensure_default(&mut xml)?;
            let fill = fills.ensure_default(&mut xml)?;
            let border = borders.ensure_default(&mut xml)?;
            xml_append_to_section(
                &mut xml,
                "cellXfs",
                format!(
                    r#"<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="{border}"/>"#
                ),
            )?;
        }
    }
    let mut formats = HashMap::new();
    let source_formats = read_number_formats(&xml)?;
    let mut available_formats = (164..=u32::MAX).filter(|id| {
        !source_formats.contains_key(id)
            && source_xfs.is_none_or(|xfs| !xfs.referenced_formats.contains(id))
    });
    let mut number_format_id = |xml: &mut String, code: &str| -> Result<u32, String> {
        if code == "General" {
            return Ok(0);
        }
        if let Some(id) = formats.get(code) {
            return Ok(*id);
        }
        let id = available_formats.next().ok_or("no available numFmtId")?;
        formats.insert(code.to_owned(), id);
        let attrs = number_format_attributes(id, code);
        xml_append_to_section(xml, "numFmts", format!("<numFmt {attrs}/>"))?;
        Ok(id)
    };
    // A differential format can be shared by multiple columns and conditional
    // formatting. Never edit it in place, even when removing just the number.
    let namespace = if metadata.is_some_and(|m| m.strict) {
        STRICT_MAIN_NS
    } else {
        MAIN_NS
    };
    let empty = DifferentialFormat::default();
    let mut generated = HashMap::new();
    for (table, source) in tables {
        let mut ids = Vec::new();
        let sources = table_column_sources(table, source.iter().map(|(name, _)| name.clone()));
        for (header, index) in table.headers.iter().zip(sources) {
            let code = table.column_formats.get(header);
            let original_id = index.and_then(|i| source[i].1);
            let original = original_id
                .and_then(|id| source_xfs?.dxf_formats.get(id))
                .unwrap_or(&empty);
            if original.code.as_ref() == code {
                ids.push(original_id);
                continue;
            }
            let number = code
                .map(|code| number_format_id(&mut xml, code).map(|id| (code.as_str(), id)))
                .transpose()?;
            let Some(record) = original.with_number(number, namespace) else {
                ids.push(None);
                continue;
            };
            let id = if let Some(id) = generated.get(&record) {
                *id
            } else {
                let id = xml_append_to_section(&mut xml, "dxfs", record.clone())?;
                generated.insert(record, id);
                id
            };
            ids.push(Some(id));
        }
        dxfs.0.insert(table.name.clone(), ids);
    }
    let mut styles = HashMap::new();
    let mut positions = direct_styles
        .iter()
        .chain(samples.iter().map(|(pos, style)| (pos, style)))
        .collect::<Vec<_>>();
    positions.sort_by_key(|(position, _)| **position);
    for (position, style) in positions {
        let source = style.source.as_ref();
        let mut xf = match source {
            Some(original) => source_xfs
                .and_then(|xfs| xfs.records.get(original.id))
                .ok_or("invalid styles.xml: missing source xf")?
                .clone(),
            None if source_xfs.is_some_and(|xfs| xfs.base_count.unwrap_or(0) == 0) => {
                SourceXf::default()
            }
            None => SourceXf {
                attributes: BTreeMap::from([("xfId".to_owned(), "0".to_owned())]),
                ..Default::default()
            },
        };
        if source.is_none_or(|s| s.number_format_changed) {
            let format = number_format_id(&mut xml, &style.number_format)?;
            xf.attributes
                .insert("numFmtId".to_owned(), format.to_string());
            xf.attributes
                .insert("applyNumberFormat".to_owned(), "1".to_owned());
        }
        if source.is_none_or(|s| s.font_changed) {
            let font = fonts.id(&mut xml, style_font_xml(&style.font))?;
            xf.attributes.insert("fontId".to_owned(), font.to_string());
            xf.attributes.insert("applyFont".to_owned(), "1".to_owned());
        }
        if source.is_none_or(|s| s.fill_changed) {
            let fill = fills.id(&mut xml, style_fill_xml(&style.fill))?;
            xf.attributes.insert("fillId".to_owned(), fill.to_string());
            if source.is_some() {
                xf.attributes.insert("applyFill".to_owned(), "1".to_owned());
            }
        }
        if source.is_none_or(|s| s.border_changed) {
            let border = borders.id(&mut xml, style_border_xml(&style.border))?;
            xf.attributes
                .insert("borderId".to_owned(), border.to_string());
            if source.is_some() {
                xf.attributes
                    .insert("applyBorder".to_owned(), "1".to_owned());
            }
        }
        if source.is_none_or(|s| s.alignment_changed) {
            let mut fields = xf.alignment.take().unwrap_or_default();
            if source.is_some_and(|s| s.alignment_reset) {
                fields.clear();
            }
            xf.alignment = style_alignment(&style.alignment, fields);
            if xf.alignment.is_some() || source.is_some() {
                xf.attributes
                    .insert("applyAlignment".to_owned(), "1".to_owned());
            }
        }
        let xf = style_xf_xml(&xf);
        let style = if let Some(id) = styles.get(&xf) {
            *id
        } else {
            let id = xml_append_to_section(&mut xml, "cellXfs", xf.clone())?;
            styles.insert(xf, id);
            id
        };
        style_ids.insert(*position, style);
    }
    Ok((style_ids, Some(xml), dxfs))
}

struct StylePartIds {
    section: &'static str,
    components: StyleComponents,
    default: String,
    values: HashMap<String, usize>,
}

impl StylePartIds {
    fn new(section: &'static str, source: Option<&StyleComponents>, default: String) -> Self {
        Self {
            section,
            components: source.cloned().unwrap_or_default(),
            default,
            values: HashMap::new(),
        }
    }

    fn ensure_default(&mut self, xml: &mut String) -> Result<usize, String> {
        self.id(xml, self.default.clone())
    }

    fn id(&mut self, xml: &mut String, value: String) -> Result<usize, String> {
        if let Some(id) = self.values.get(&value) {
            return Ok(*id);
        }
        // An existing xf with a missing component reads as the default. Preserve
        // that result only at slots we actually reach, even for very large IDs.
        while value != self.default && self.components.unbound.contains(&self.components.count) {
            let id = xml_append_to_section(xml, self.section, self.default.clone())?;
            self.values.entry(self.default.clone()).or_insert(id);
            self.components.count = id + 1;
        }
        let id = xml_append_to_section(xml, self.section, value.clone())?;
        self.components.count = id + 1;
        self.values.insert(value, id);
        Ok(id)
    }
}

fn style_color_xml(tag: &str, color: &Option<String>, source: &Option<SourceColor>) -> String {
    if let Some(source) = source {
        let value = match &source.value {
            ColorValue::Rgb(rgb) => format!(r#"rgb="{}""#, xml_escape_attribute(rgb)),
            ColorValue::Theme(index) => format!(r#"theme="{index}""#),
            ColorValue::Indexed(index) => format!(r#"indexed="{index}""#),
        };
        let tint = source
            .tint
            .map(|value| format!(r#" tint="{value}""#))
            .unwrap_or_default();
        return format!("<{tag} {value}{tint}/>");
    }
    color
        .as_ref()
        .map(|color| format!("<{tag} rgb=\"FF{}\"/>", &color[1..]))
        .unwrap_or_default()
}

fn style_font_xml(font: &FontData) -> String {
    let bold = if font.bold { "<b/>" } else { "" };
    let italic = if font.italic { "<i/>" } else { "" };
    let underline = font
        .underline
        .as_ref()
        .map(|value| format!("<u val=\"{value}\"/>"))
        .unwrap_or_default();
    let strike = if font.strike { "<strike/>" } else { "" };
    format!(
        "<font><name val=\"{}\"/><sz val=\"{}\"/>{bold}{italic}{underline}{strike}{}</font>",
        xml_escape_attribute(&font.name),
        font.size,
        style_color_xml("color", &font.color, &font.source_color)
    )
}

fn style_fill_xml(fill: &FillData) -> String {
    let pattern = fill.pattern.as_deref().unwrap_or("none");
    let color = style_color_xml("fgColor", &fill.color, &fill.source_color);
    format!("<fill><patternFill patternType=\"{pattern}\">{color}<bgColor indexed=\"64\"/></patternFill></fill>")
}

fn style_border_side_xml(name: &str, side: &BorderSideData) -> String {
    let style = side
        .style
        .as_ref()
        .map(|style| format!(" style=\"{style}\""))
        .unwrap_or_default();
    format!(
        "<{name}{style}>{}</{name}>",
        style_color_xml("color", &side.color, &side.source_color)
    )
}

fn style_border_xml(border: &BorderData) -> String {
    format!(
        "<border>{}{}{}{}{}{}</border>",
        style_border_side_xml("left", &border.left),
        style_border_side_xml("right", &border.right),
        style_border_side_xml("top", &border.top),
        style_border_side_xml("bottom", &border.bottom),
        style_border_side_xml("diagonal", &border.diagonal),
        ""
    )
}

fn style_xf_xml(xf: &SourceXf) -> String {
    let attributes = |values: &BTreeMap<String, String>| {
        values
            .iter()
            .map(|(name, value)| format!(r#" {name}="{}""#, xml_escape_attribute(value)))
            .collect::<String>()
    };
    let mut children = String::new();
    if let Some(alignment) = &xf.alignment {
        children.push_str(&format!("<alignment{}/>", attributes(alignment)));
    }
    if let Some(protection) = &xf.protection {
        children.push_str(&format!("<protection{}/>", attributes(protection)));
    }
    let properties = attributes(&xf.attributes);
    if children.is_empty() {
        format!("<xf{properties}/>")
    } else {
        format!("<xf{properties}>{children}</xf>")
    }
}

fn style_alignment(
    alignment: &AlignmentData,
    mut fields: BTreeMap<String, String>,
) -> Option<BTreeMap<String, String>> {
    for key in [
        "horizontal",
        "vertical",
        "wrapText",
        "shrinkToFit",
        "indent",
        "textRotation",
    ] {
        fields.remove(key);
    }
    if let Some(value) = &alignment.horizontal {
        fields.insert("horizontal".to_owned(), value.clone());
    }
    if let Some(value) = &alignment.vertical {
        fields.insert("vertical".to_owned(), value.clone());
    }
    if alignment.wrap {
        fields.insert("wrapText".to_owned(), "1".to_owned());
    }
    if alignment.shrink {
        fields.insert("shrinkToFit".to_owned(), "1".to_owned());
    }
    if alignment.indent != 0 {
        fields.insert("indent".to_owned(), alignment.indent.to_string());
    }
    if alignment.rotation != 0 {
        let rotation = match alignment.rotation {
            angle @ -90..=-1 => 90 - angle,
            angle => angle,
        };
        fields.insert("textRotation".to_owned(), rotation.to_string());
    }
    (!fields.is_empty()).then_some(fields)
}

// A record's index is the number of preceding records. The optional count may be stale.
fn xml_append_to_section(
    xml: &mut String,
    section: &str,
    mut child: String,
) -> Result<usize, String> {
    // CT_Stylesheet fixes the order of its optional child elements.
    const SECTIONS: &[(&str, &str)] = &[
        ("numFmts", "numFmt"),
        ("fonts", "font"),
        ("fills", "fill"),
        ("borders", "border"),
        ("cellStyleXfs", "xf"),
        ("cellXfs", "xf"),
        ("cellStyles", "cellStyle"),
        ("dxfs", "dxf"),
        ("tableStyles", "tableStyle"),
        ("colors", ""),
        ("extLst", "ext"),
    ];
    let index = SECTIONS
        .iter()
        .position(|(name, _)| *name == section)
        .ok_or_else(|| format!("unknown styles.xml section {section}"))?;
    let record = SECTIONS[index].1;
    let mut reader = NsReader::from_str(xml);
    let (_, root) = next_spreadsheet_tag(&mut reader, |name| name == b"styleSheet")?;
    let tag = match &root {
        Event::Start(tag) | Event::Empty(tag) => tag,
        _ => return Err("invalid styles.xml: missing styleSheet".to_owned()),
    };
    let namespace = namespace_attribute(&reader, tag)?;
    let new_section = || format!(r#"<{section}{namespace} count="1">{child}</{section}>"#);
    if matches!(root, Event::Empty(_)) {
        let end = xml_offset(reader.buffer_position());
        xml.replace_range(end - 2..end, &expand_empty(tag, &new_section()));
        return Ok(0);
    }
    let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
        SECTIONS[index..]
            .iter()
            .any(|(section, _)| section.as_bytes() == name)
    })?;
    let empty = matches!(event, Event::Empty(_));
    let tag = match event {
        Event::Start(tag) | Event::Empty(tag)
            if tag.local_name().as_ref() == section.as_bytes() =>
        {
            tag
        }
        Event::Eof => return Err("invalid styles.xml: missing styleSheet end".to_owned()),
        _ => {
            xml.insert_str(start, &new_section());
            return Ok(0);
        }
    };
    // DXFs are copied from this very section or carry their own namespace.
    if section != "dxfs" {
        let namespace = namespace_attribute(&reader, &tag)?;
        child.insert_str(1 + record.len(), &namespace);
    }
    let open = start..xml_offset(reader.buffer_position());
    if empty {
        let tag_text = tag_with_attributes(&tag, &[("count", "1")])?;
        let expanded = expand_empty(&tag, &child);
        xml.replace_range(open, &format!("<{tag_text}{expanded}"));
        return Ok(0);
    }
    let mut count = 0usize;
    let end = loop {
        let (pos, event) = next_spreadsheet_tag(&mut reader, |name| name == record.as_bytes())?;
        match event {
            Event::Start(entry) => {
                reader
                    .read_to_end(entry.name())
                    .map_err(|error| error.to_string())?;
                count += 1;
            }
            Event::Empty(_) => count += 1,
            Event::End(_) => break pos,
            Event::Eof => return Err(format!("invalid styles.xml: missing {section} end")),
            _ => {}
        }
    };
    let tag_text = tag_with_attributes(&tag, &[("count", &(count + 1).to_string())])?;
    xml.insert_str(end, &child);
    xml.replace_range(open, &format!("<{tag_text}>"));
    Ok(count)
}

pub(crate) fn tag_with_attributes(
    tag: &BytesStart<'_>,
    changes: &[(&str, &str)],
) -> Result<String, String> {
    edit_tag_attributes(tag, changes, &[])
}

pub(crate) fn edit_tag_attributes(
    tag: &BytesStart<'_>,
    changes: &[(&str, &str)],
    remove: &[&str],
) -> Result<String, String> {
    let mut updated = tag.clone();
    updated.clear_attributes();
    for attribute in tag.attributes() {
        let attribute = attribute.map_err(|error| error.to_string())?;
        if remove
            .iter()
            .any(|key| key.as_bytes() == attribute.key.as_ref())
        {
            continue;
        }
        if let Some(&(key, value)) = changes
            .iter()
            .find(|(key, _)| attribute.key.as_ref() == key.as_bytes())
        {
            updated.push_attribute((key, value));
        } else if attribute.value.contains(&b'"') {
            // Raw XML values retain their entities, but push_attribute uses double quotes.
            let escaped = std::str::from_utf8(&attribute.value)
                .map_err(|error| error.to_string())?
                .replace('"', "&quot;");
            updated.push_attribute((attribute.key.as_ref(), escaped.as_bytes()));
        } else {
            updated.push_attribute(attribute);
        }
    }
    for &(key, value) in changes {
        if event_attribute(tag, key.as_bytes()).is_none() {
            updated.push_attribute((key, value));
        }
    }
    Ok(String::from_utf8_lossy(&updated).into_owned())
}

fn patch_array_formula(
    xml: &mut String,
    group: &FormulaGroup,
    expression: &str,
) -> Result<(), String> {
    let first = cell_reference(group.first_row, group.first_column);
    let last = cell_reference(group.last_row, group.last_column);
    let invalid = || format!("invalid array formula at {first}");
    let cell = find_cell(xml, &first)?.ok_or_else(invalid)?;
    let start = cell.range.start;
    let mut reader = Reader::from_str(&xml[cell.range]);
    loop {
        let tag = start + xml_offset(reader.buffer_position());
        match reader.read_event().map_err(|error| error.to_string())? {
            Event::Start(event) if event.local_name().as_ref() == b"f" => {
                let range = if first == last {
                    first
                } else {
                    format!("{first}:{last}")
                };
                let text = reader
                    .read_to_end(event.name())
                    .map_err(|error| error.to_string())?;
                let replacement = format!(
                    "<{}>{}",
                    tag_with_attributes(&event, &[("ref", &range)])?,
                    formula_expression_xml(expression)
                );
                xml.replace_range(tag..start + xml_offset(text.end), &replacement);
                return Ok(());
            }
            Event::Eof => return Err(invalid()),
            _ => {}
        }
    }
}

// An implicit blank follows its left neighbour. Give it a stable address before
// editing that row, so removing or replacing cells cannot move or duplicate it.
fn anchor_implicit_blanks(
    xml: &mut String,
    worksheet: usize,
    state: &PatchState<'_>,
    first_shifted: usize,
) -> Result<(), String> {
    let rows = state
        .ooxml
        .patches
        .keys()
        .chain(&state.ooxml.clears)
        .chain(state.styles.keys())
        .filter_map(|&(sheet, row, _)| (sheet == worksheet).then_some(row))
        .collect::<HashSet<_>>();
    if first_shifted == MAX_ROWS && rows.is_empty() {
        return Ok(());
    }
    let mut output = String::new();
    let mut copied = 0;
    visit_worksheet_cells(xml, "worksheet", |(row, column), _, implicit| {
        if let Some(offset) = implicit.filter(|_| row >= first_shifted || rows.contains(&row)) {
            output.push_str(&xml[copied..offset]);
            output.push_str(&format!(r#" r="{}""#, cell_reference(row, column)));
            copied = offset;
        }
    })?;
    if copied != 0 {
        output.push_str(&xml[copied..]);
        *xml = output;
    }
    Ok(())
}

// Use the same namespace and row numbering as patch_row. A cell can name
// a different row from its parent, so check both before ruling out a replacement.
// On ambiguity leave the XML and diagnostics to the individual patcher.
fn append_position(xml: &str, first_row: usize) -> Option<(usize, String, Option<String>)> {
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet").ok()?;
    let mut previous = 0;
    let mut row_namespace = None;
    let mut offset = None;
    let mut expansion = None;
    loop {
        let (start, event) = next_worksheet_tag(&mut reader, namespace).ok()?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(tag) if tag.local_name().as_ref() == b"sheetData" => {
                offset = Some(start);
                continue;
            }
            Event::Eof => return Some((offset?, row_namespace?, expansion)),
            _ => continue,
        };
        match tag.local_name().as_ref() {
            b"sheetData" => {
                if row_namespace.is_some() {
                    return None;
                }
                row_namespace = Some(namespace_attribute(&reader, tag).ok()?);
                if matches!(event, Event::Empty(_)) {
                    offset = Some(xml_offset(reader.buffer_position()));
                    expansion = Some(expand_empty(tag, ""));
                }
            }
            b"row" if worksheet_row_number(tag, &mut previous)? > first_row => return None,
            b"c" => {
                let reference = event_attribute(tag, b"r")?;
                if cell_position(&reference).ok()?.0 >= first_row {
                    return None;
                }
            }
            _ => {}
        }
    }
}

fn batch_patch_cells(
    xml: &mut String,
    worksheet: usize,
    workbook: &WorkbookState,
    metadata: &OoxmlMetadata,
    style_ids: &CellStyleIds,
) -> bool {
    if metadata.patches.len() < 2
        || metadata.repeated_sheets.contains(&worksheet)
        || workbook
            .formula_groups
            .iter()
            .any(|group| group.sheet == worksheet)
    {
        return false;
    }
    let patches = metadata
        .patches
        .iter()
        .filter_map(|(&(sheet, row, column), value)| {
            (sheet == worksheet).then_some((row, column, value))
        });
    let (first, last) = patches
        .clone()
        .fold((MAX_ROWS, 0), |(first, last), (row, ..)| {
            (first.min(row), last.max(row))
        });
    if first >= last || last >= MAX_ROWS {
        return false;
    }
    let Some((mut offset, namespace, expansion)) = append_position(xml, first) else {
        let changes = patches
            .map(|(row, col, value)| (cell_reference(row, col), ((worksheet, row, col), value)))
            .collect();
        return replace_existing_cells(xml, changes, workbook, style_ids).is_ok();
    };
    let mut cells = patches
        .filter(|&(row, column, value)| {
            !matches!(value, CellValue::Blank) || style_ids.contains_key(&(worksheet, row, column))
        })
        .collect::<Vec<_>>();
    if cells.is_empty() {
        return true;
    }
    if cells.iter().any(|&(_, column, _)| column >= MAX_COLUMNS) {
        return false;
    }
    cells.sort_unstable_by_key(|&(row, column, _)| (row, column));
    if let Some(expanded) = expansion {
        xml.replace_range(offset - 2..offset, &expanded);
        offset -= 1;
    }
    // Keep only the suffix aside while growing the original worksheet buffer.
    let suffix = xml.split_off(offset);
    for entries in cells.chunk_by(|a, b| a.0 == b.0) {
        let number = entries[0].0 + 1;
        xml.push_str(&format!(r#"<row r="{number}"{namespace}>"#));
        for &(row, column, value) in entries {
            let position = (worksheet, row, column);
            let attributes = cell_attributes(
                &cell_reference(row, column),
                style_ids.get(&position).copied(),
            );
            xml.push_str(&cell_xml(
                &attributes,
                value,
                workbook.date_1904,
                workbook.formula_caches.get(&position),
            ));
        }
        xml.push_str("</row>");
    }
    xml.push_str(&suffix);
    true
}

// Keep the original intact until every reference has been found. Missing
// positions, ambiguous XML and errors fall back to the individual edits.
fn replace_existing_cells(
    xml: &mut String,
    mut changes: HashMap<String, (Position, &CellValue)>,
    workbook: &WorkbookState,
    style_ids: &CellStyleIds,
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet")?;
    let mut output = String::with_capacity(xml.len());
    let mut copied = 0;
    while !changes.is_empty() {
        let (reference, cell) =
            next_matching_cell(&mut reader, namespace, |r| changes.contains_key(r))?
                .ok_or("missing source XML cell")?;
        let (pos, value) = changes
            .remove(&reference)
            .ok_or("missing source XML cell")?;
        let attributes =
            replacement_attributes(&reference, style_ids.get(&pos).copied(), Some(&cell))?;
        output.push_str(&xml[copied..cell.range.start]);
        output.push_str(&cell_xml(
            &attributes,
            value,
            workbook.date_1904,
            workbook.formula_caches.get(&pos),
        ));
        copied = cell.range.end;
    }
    output.push_str(&xml[copied..]);
    *xml = output;
    Ok(())
}

fn cell_attributes(reference: &str, style_id: Option<usize>) -> String {
    let mut attributes = format!("r=\"{reference}\"");
    if let Some(style) = style_id {
        attributes.push_str(&format!(" s=\"{style}\""));
    }
    attributes
}

fn replacement_attributes(
    reference: &str,
    style_id: Option<usize>,
    existing: Option<&XmlCell<'_>>,
) -> Result<String, String> {
    let mut attributes = cell_attributes(reference, style_id);
    if let Some(cell) = existing {
        attributes.push_str(&cell.namespace);
        // Keep extension attributes and their local xmlns:prefix declarations.
        // The raw values already contain XML entities, but may be single-quoted.
        for attribute in cell.tag.attributes() {
            let attribute = attribute.map_err(|error| error.to_string())?;
            if attribute.key.prefix().is_some() {
                let name = String::from_utf8_lossy(attribute.key.as_ref());
                let value = String::from_utf8_lossy(&attribute.value).replace('"', "&quot;");
                attributes.push_str(&format!(r#" {name}="{value}""#));
            }
        }
    }
    Ok(attributes)
}

fn patch_cell(
    xml: &mut String,
    reference: &str,
    value: &CellValue,
    style_id: Option<usize>,
    date_1904: bool,
    formula_cache: Option<&CachedValue>,
) -> Result<(), String> {
    let existing = find_cell(xml, reference)?;
    let attributes = replacement_attributes(reference, style_id, existing.as_ref())?;
    let replacement = cell_xml(&attributes, value, date_1904, formula_cache);
    if let Some(cell) = existing {
        xml.replace_range(cell.range, &replacement);
    } else if !matches!(value, CellValue::Blank) || style_id.is_some() {
        let (row, column) = cell_position(reference).map_err(|error| error.to_string())?;
        patch_row(xml, row + 1, RowEdit::Cell(column, &replacement))?;
    }
    Ok(())
}

fn cell_xml(
    attributes: &str,
    value: &CellValue,
    date_1904: bool,
    formula_cache: Option<&CachedValue>,
) -> String {
    match value {
        CellValue::Text(value) => format!(
            "<c {attributes} t=\"inlineStr\"><is>{}</is></c>",
            inline_text(value)
        ),
        CellValue::Number(value) => format!("<c {attributes}><v>{value}</v></c>"),
        CellValue::Boolean(value) => {
            format!("<c {attributes} t=\"b\"><v>{}</v></c>", usize::from(*value))
        }
        CellValue::Blank => format!("<c {attributes}/>"),
        CellValue::Date(value) => format!(
            "<c {attributes}><v>{}</v></c>",
            date_to_serial(value, date_1904)
        ),
        CellValue::DateTime(value) => format!(
            "<c {attributes}><v>{}</v></c>",
            datetime_to_serial(value, date_1904)
        ),
        CellValue::Formula(value) => {
            let (kind, cache) = formula_cache_xml(formula_cache);
            format!(
                "<c {attributes}{kind}><f>{}</f>{cache}</c>",
                formula_expression_xml(value)
            )
        }
        CellValue::Link(value) => format!(
            "<c {attributes} t=\"inlineStr\"><is>{}</is></c>",
            inline_text(value.display_text.as_deref().unwrap_or(&value.url))
        ),
        CellValue::Error(value) => {
            format!("<c {attributes} t=\"e\"><v>{value}</v></c>")
        }
    }
}

struct XmlCell<'a> {
    range: Range<usize>,
    tag: BytesStart<'a>,
    namespace: String,
}

fn find_cell<'a>(xml: &'a str, reference: &str) -> Result<Option<XmlCell<'a>>, String> {
    find_cell_in(&mut NsReader::from_str(xml), reference)
}

fn find_cell_in<'a>(
    reader: &mut NsReader<&'a [u8]>,
    reference: &str,
) -> Result<Option<XmlCell<'a>>, String> {
    let namespace = worksheet_namespace(reader, "worksheet")?;
    Ok(next_matching_cell(reader, namespace, |name| name == reference)?.map(|(_, cell)| cell))
}

fn next_matching_cell<'a>(
    reader: &mut NsReader<&'a [u8]>,
    namespace: Option<&[u8]>,
    matches: impl Fn(&str) -> bool,
) -> Result<Option<(String, XmlCell<'a>)>, String> {
    loop {
        let (start, event) = next_worksheet_tag(reader, namespace)?;
        let (tag, empty) = match event {
            Event::Start(tag) => (tag, false),
            Event::Empty(tag) => (tag, true),
            Event::Eof => return Ok(None),
            _ => continue,
        };
        if tag.local_name().as_ref() != b"c" {
            continue;
        }
        let Some(reference) = event_attribute(&tag, b"r").filter(|name| matches(name)) else {
            continue;
        };
        let namespace = namespace_attribute(reader, &tag)?;
        if !empty {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
        return Ok(Some((
            reference,
            XmlCell {
                range: start..xml_offset(reader.buffer_position()),
                tag,
                namespace,
            },
        )));
    }
}

fn copy_template_cell(
    xml: &str,
    source_row: usize,
    row: usize,
    column: usize,
) -> Result<String, String> {
    let mut reader = NsReader::from_str(xml);
    let cell = find_cell_in(&mut reader, &cell_reference(source_row, column))?
        .ok_or("missing source XML cell")?;
    let mut raw = xml[cell.range].to_owned();
    let mut tag = tag_with_attributes(&cell.tag, &[("r", &cell_reference(row, column))])?;
    // The destination row may bind different prefixes, including ones used only by children.
    for (prefix, namespace) in reader.prefixes() {
        let key = match prefix {
            PrefixDeclaration::Default => "xmlns".to_owned(),
            PrefixDeclaration::Named(name) => format!("xmlns:{}", String::from_utf8_lossy(name)),
        };
        if event_attribute(&cell.tag, key.as_bytes()).is_none() {
            let uri = String::from_utf8_lossy(namespace.as_ref()).replace('"', "&quot;");
            tag.push_str(&format!(r#" {key}="{uri}""#));
        }
    }
    raw.replace_range(1..1 + cell.tag.len(), &tag);
    Ok(raw)
}

enum RowEdit<'a> {
    Cell(usize, &'a str),
    SourceCell(usize, &'a str),
    Attributes(&'a [(&'a str, &'a str)]),
    Height(f64),
}

fn patch_row(xml: &mut String, row: usize, edit: RowEdit<'_>) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet")?;
    let mut row_xml = String::new();
    let mut previous = 0;
    loop {
        let (start, event) = next_worksheet_tag(&mut reader, namespace)?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(tag) if tag.local_name().as_ref() == b"sheetData" => {
                xml.insert_str(start, &row_xml);
                return Ok(());
            }
            Event::Eof => return Err("missing sheet data".to_owned()),
            _ => continue,
        };
        let empty = matches!(event, Event::Empty(_));
        let end = xml_offset(reader.buffer_position());
        if tag.local_name().as_ref() == b"sheetData" {
            let namespace = namespace_attribute(&reader, tag)?;
            row_xml = match edit {
                RowEdit::Cell(_, cell) | RowEdit::SourceCell(_, cell) => {
                    format!(r#"<row r="{row}"{namespace}>{cell}</row>"#)
                }
                RowEdit::Attributes(attributes) => {
                    let updated = tag_with_attributes(&BytesStart::new("row"), attributes)?;
                    format!(r#"<{updated} r="{row}"{namespace}/>"#)
                }
                RowEdit::Height(height) => {
                    format!(r#"<row r="{row}"{namespace} ht="{height}" customHeight="1"></row>"#)
                }
            };
            if empty {
                let expanded = expand_empty(tag, &row_xml);
                xml.replace_range(end - 2..end, &expanded);
                return Ok(());
            }
            continue;
        }
        if tag.local_name().as_ref() != b"row" {
            continue;
        }
        let Some(existing) = worksheet_row_number(tag, &mut previous) else {
            continue;
        };
        if existing < row {
            continue;
        }
        if existing > row {
            xml.insert_str(start, &row_xml);
            return Ok(());
        }
        match edit {
            RowEdit::Attributes(attributes) => {
                let updated = tag_with_attributes(tag, attributes)?;
                xml.replace_range(start + 1..start + 1 + tag.len(), &updated);
            }
            RowEdit::Height(height) => {
                if row_height(tag) == Some(height) {
                    return Ok(());
                }
                let updated = tag_with_attributes(
                    tag,
                    &[("ht", &height.to_string()), ("customHeight", "1")],
                )?;
                xml.replace_range(start + 1..start + 1 + tag.len(), &updated);
            }
            RowEdit::Cell(column, cell) | RowEdit::SourceCell(column, cell) => {
                let mut cell = cell.to_owned();
                if matches!(edit, RowEdit::Cell(..)) {
                    cell.insert_str(2, &namespace_attribute(&reader, tag)?);
                }
                if empty {
                    let expanded = expand_empty(tag, &cell);
                    xml.replace_range(end - 2..end, &expanded);
                } else {
                    let offset = cell_insert_position(&mut reader, namespace, column)?;
                    xml.insert_str(offset, &cell);
                }
            }
        }
        return Ok(());
    }
}

fn cell_insert_position(
    reader: &mut NsReader<&[u8]>,
    namespace: Option<&[u8]>,
    column: usize,
) -> Result<usize, String> {
    loop {
        let (start, event) =
            next_worksheet_child(reader, namespace, |name| matches!(name, b"c" | b"extLst"))?;
        match &event {
            Event::End(tag) if tag.local_name().as_ref() == b"row" => return Ok(start),
            Event::Start(tag) | Event::Empty(tag) => {
                if tag.local_name().as_ref() == b"extLst"
                    || event_attribute(tag, b"r")
                        .and_then(|value| cell_position(&value).ok())
                        .is_some_and(|(_, existing)| existing > column)
                {
                    return Ok(start);
                }
                if matches!(event, Event::Start(_)) {
                    skip_xml_element(reader)?;
                }
            }
            Event::Eof => return Err("invalid row".to_owned()),
            _ => {}
        }
    }
}

// Only the trailing "/>" is replaced, keeping the opening QName and attributes.
fn expand_empty(tag: &BytesStart<'_>, child: &str) -> String {
    let name = tag.name();
    format!(">{child}</{}>", String::from_utf8_lossy(name.as_ref()))
}

// Generated tags are unprefixed. Carry the original namespace into their subtree.
fn namespace_attribute(reader: &NsReader<&[u8]>, tag: &BytesStart<'_>) -> Result<String, String> {
    if tag.name().prefix().is_none() && event_attribute(tag, b"xmlns").is_none() {
        return Ok(String::new());
    }
    let ResolveResult::Bound(uri) = reader.resolve_element(tag.name()).0 else {
        return Err("unbound worksheet namespace".to_owned());
    };
    let namespace = xml_escape_attribute(&String::from_utf8_lossy(&namespace_uri(uri.as_ref())));
    Ok(format!(r#" xmlns="{namespace}""#))
}

fn insert_xml_rows(xml: &mut String, row: usize, count: usize) -> Result<(), String> {
    let mut replacements = Vec::new();
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet")?;
    let mut previous = 0;
    loop {
        let (start, event) = next_worksheet_tag(&mut reader, namespace)?;
        let (tag, empty) = match event {
            Event::Start(tag) => (tag, false),
            Event::Empty(tag) => (tag, true),
            Event::Eof => break,
            _ => continue,
        };
        let update = match tag.local_name().as_ref() {
            b"row" => {
                let Some(value) =
                    worksheet_row_number(&tag, &mut previous).filter(|value| *value > row)
                else {
                    continue;
                };
                // Live cells and row attributes already passed bounds checks.
                // A clear or shortened template can free the last source row.
                (value <= MAX_ROWS - count).then(|| (value + count).to_string())
            }
            b"c" => {
                let Some((value_row, column)) = event_attribute(&tag, b"r")
                    .and_then(|value| cell_position(&value).ok())
                    .filter(|(value_row, _)| *value_row >= row)
                else {
                    continue;
                };
                Some(cell_reference(value_row + count, column))
            }
            _ => continue,
        };
        if let Some(reference) = update {
            let end = xml_offset(reader.buffer_position());
            let updated = tag_with_attributes(&tag, &[("r", &reference)])?;
            let close = if empty { "/>" } else { ">" };
            replacements.push((start, end, format!("<{updated}{close}")));
        } else {
            if !empty {
                skip_xml_element(&mut reader)?;
            }
            replacements.push((start, xml_offset(reader.buffer_position()), String::new()));
        }
    }
    for (start, end, replacement) in replacements.into_iter().rev() {
        xml.replace_range(start..end, &replacement);
    }
    Ok(())
}

// CT_Worksheet places hyperlinks before print settings and the remaining optional parts.
pub(crate) fn follows_hyperlinks(name: &[u8]) -> bool {
    matches!(
        name,
        b"printOptions"
            | b"pageMargins"
            | b"pageSetup"
            | b"headerFooter"
            | b"rowBreaks"
            | b"colBreaks"
            | b"customProperties"
            | b"cellWatches"
            | b"ignoredErrors"
            | b"smartTags"
            | b"drawing"
            | b"legacyDrawing"
            | b"legacyDrawingHF"
            | b"picture"
            | b"oleObjects"
            | b"controls"
            | b"webPublishItems"
            | b"tableParts"
            | b"extLst"
    )
}

fn is_cell_hyperlink(tag: &BytesStart<'_>, reference: &str) -> bool {
    event_attribute(tag, b"ref")
        .and_then(|value| cell_range_or_cell(&value).ok())
        .is_some_and(|bounds| Some(bounds) == cell_range_or_cell(reference).ok())
}

fn patch_source_hyperlinks(
    xml: &mut String,
    sheet: usize,
    metadata: &OoxmlMetadata,
) -> Result<(), String> {
    edit_hyperlinks(xml, |tag| {
        let Some(original) = hyperlink_bounds(tag, sheet) else {
            return Ok(None);
        };
        // A linked formula can move away from a discarded row. Its surviving
        // areas already account for both sorting and subsequent insertions.
        let anchor = (sheet, original.first_row, original.first_column);
        let mut shifted = original;
        let areas = if let Some(group) = metadata.grouped_links.get(&anchor) {
            group.areas.as_slice()
        } else {
            if original.first_row != original.last_row
                || original.first_column != original.last_column
            {
                return Ok(None);
            }
            for &(index, row, count) in &metadata.row_insertions {
                if index == sheet && shifted.first_row >= row {
                    shifted.first_row += count;
                }
            }
            shifted.last_row = shifted.first_row;
            let position = (sheet, shifted.first_row, shifted.first_column);
            if metadata.patches.contains_key(&position)
                || metadata.clears.contains(&position)
                || metadata.template_clears.contains(&position)
            {
                return Ok(Some(String::new()));
            }
            std::slice::from_ref(&shifted)
        };
        if areas == [original] {
            return Ok(None);
        }
        let mut replacement = String::new();
        for area in areas {
            let first = cell_reference(area.first_row, area.first_column);
            let last = cell_reference(area.last_row, area.last_column);
            let reference = if first == last {
                first
            } else {
                format!("{first}:{last}")
            };
            let updated = tag_with_attributes(tag, &[("ref", &reference)])?;
            replacement.push_str(&format!("<{updated}/>"));
        }
        Ok(Some(replacement))
    })
}

fn patch_hyperlink(xml: &mut String, reference: &str, link: &str) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let mut namespace = String::new();
    let hyperlink =
        |namespace: &str| format!(r#"<hyperlink ref="{reference}"{namespace} {link}/>"#);
    let insert_at = loop {
        let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
            matches!(name, b"worksheet" | b"hyperlinks" | b"hyperlink") || follows_hyperlinks(name)
        })?;
        let empty = matches!(event, Event::Empty(_));
        match event {
            Event::Start(tag)
                if matches!(tag.local_name().as_ref(), b"worksheet" | b"hyperlinks") =>
            {
                namespace = namespace_attribute(&reader, &tag)?;
            }
            Event::Empty(tag) if tag.local_name().as_ref() == b"hyperlinks" => {
                let child = hyperlink(&namespace_attribute(&reader, &tag)?);
                let end = xml_offset(reader.buffer_position());
                xml.replace_range(end - 2..end, &expand_empty(&tag, &child));
                return Ok(());
            }
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"hyperlink"
                    && is_cell_hyperlink(&tag, reference) =>
            {
                if !empty {
                    reader
                        .read_to_end(tag.name())
                        .map_err(|error| error.to_string())?;
                }
                let end = xml_offset(reader.buffer_position());
                xml.replace_range(start..end, &hyperlink(&namespace));
                return Ok(());
            }
            Event::End(tag) if tag.local_name().as_ref() == b"hyperlinks" => {
                xml.insert_str(start, &hyperlink(&namespace));
                return Ok(());
            }
            Event::End(tag) if tag.local_name().as_ref() == b"worksheet" => break start,
            Event::Start(tag) | Event::Empty(tag)
                if follows_hyperlinks(tag.local_name().as_ref()) =>
            {
                break start
            }
            Event::Eof => return Err("invalid worksheet".to_owned()),
            _ => {}
        }
    };
    let links = format!("<hyperlinks{namespace}>{}</hyperlinks>", hyperlink(""));
    xml.insert_str(insert_at, &links);
    Ok(())
}

fn worksheet_hyperlink_ids(xml: &str) -> Result<HashSet<String>, String> {
    let mut reader = NsReader::from_str(xml);
    let mut links = HashSet::new();
    while let Some((_, id)) = next_worksheet_hyperlink(&mut reader)? {
        links.extend(id);
    }
    Ok(links)
}

fn edit_hyperlinks(
    xml: &mut String,
    mut edit: impl FnMut(&BytesStart<'_>) -> Result<Option<String>, String>,
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let mut container = None;
    let mut changes = Vec::new();
    let mut kept = false;
    loop {
        let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
            matches!(name, b"worksheet" | b"hyperlinks" | b"hyperlink")
        })?;
        let tag = match &event {
            Event::Start(tag) if tag.local_name().as_ref() == b"hyperlinks" => {
                container = Some(start);
                continue;
            }
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"hyperlink" => {
                tag
            }
            Event::End(tag) if tag.local_name().as_ref() == b"hyperlinks" => {
                if let Some(start) = container.filter(|_| !kept) {
                    xml.replace_range(start..xml_offset(reader.buffer_position()), "");
                    return Ok(());
                }
                break;
            }
            Event::Eof => break,
            _ => continue,
        };
        let Some(replacement) = edit(tag)? else {
            kept = true;
            continue;
        };
        kept |= !replacement.is_empty();
        if matches!(event, Event::Start(_)) {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
        changes.push((start..xml_offset(reader.buffer_position()), replacement));
    }
    for (range, replacement) in changes.into_iter().rev() {
        xml.replace_range(range, &replacement);
    }
    Ok(())
}

fn xml_escape_attribute(value: &str) -> String {
    crate::ooxml::xml_escape_attribute(value)
}

type RowAttributes = Vec<(&'static str, String)>;

// Save the source row formatting before any insertion can discard the source
// row. Coordinates, spans and namespace declarations belong to the XML tags.
fn take_template_row_attributes(xml: &mut String) -> Result<HashMap<usize, RowAttributes>, String> {
    let mut source = HashMap::new();
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet")?;
    let mut previous = 0;
    let mut replacements = Vec::new();
    loop {
        let (start, event) = next_worksheet_tag(&mut reader, namespace)?;
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"row" => tag,
            Event::Eof => break,
            _ => continue,
        };
        let Some(row) = worksheet_row_number(&tag, &mut previous) else {
            continue;
        };
        if !has_row_attributes(&tag) {
            continue;
        }
        let attributes = ROW_ATTRIBUTES
            .iter()
            .filter_map(|&name| event_attribute(&tag, name.as_bytes()).map(|value| (name, value)))
            .collect::<RowAttributes>();
        source.insert(row - 1, attributes);
        let updated = edit_tag_attributes(&tag, &[], ROW_ATTRIBUTES)?;
        replacements.push((start + 1..start + 1 + tag.len(), updated));
    }
    for (range, updated) in replacements.into_iter().rev() {
        xml.replace_range(range, &updated);
    }
    Ok(source)
}

fn patch_layout(xml: &mut String, worksheet: usize, state: &PatchState<'_>) -> Result<(), String> {
    let clear = state.ooxml.clear_sheets.contains(&worksheet);
    let mut columns = state
        .column_widths
        .iter()
        .filter(|((sheet, _), _)| *sheet == worksheet)
        .map(|((_, column), width)| (*column, *width))
        .collect::<BTreeMap<_, _>>();
    if !clear && !columns.is_empty() {
        for (index, width) in parse_column_widths(xml) {
            if columns.get(&index) == Some(&width) {
                columns.remove(&index);
            }
        }
    }
    for (index, width) in columns {
        patch_column(xml, index + 1, width)?;
    }
    for ((_, row), height) in state
        .row_heights
        .iter()
        .filter(|((sheet, _), _)| *sheet == worksheet)
    {
        patch_row(xml, row + 1, RowEdit::Height(*height))?;
    }
    // Explicit edits replace even a split window with identical coordinates.
    let replace_pane = clear || state.ooxml.changed_panes.contains(&worksheet);
    patch_freeze_panes(
        xml,
        state.freeze_panes.get(&worksheet).copied(),
        replace_pane,
    )
}

fn patch_column(xml: &mut String, column: usize, width: f64) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let new_column = |namespace: &str| {
        format!(
            r#"<col{namespace} min="{column}" max="{column}" width="{width}" customWidth="1"/>"#
        )
    };
    let mut namespace = String::new();
    loop {
        let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
            matches!(name, b"worksheet" | b"cols" | b"col" | b"sheetData")
        })?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(tag) if tag.local_name().as_ref() == b"cols" => {
                xml.insert_str(start, &new_column(&namespace));
                return Ok(());
            }
            Event::Eof => return Err("missing sheet data".to_owned()),
            _ => continue,
        };
        let empty = matches!(event, Event::Empty(_));
        match tag.local_name().as_ref() {
            b"cols" => {
                namespace = namespace_attribute(&reader, tag)?;
                if empty {
                    let end = xml_offset(reader.buffer_position());
                    xml.replace_range(end - 2..end, &expand_empty(tag, &new_column(&namespace)));
                    return Ok(());
                }
            }
            b"sheetData" => {
                let namespace = namespace_attribute(&reader, tag)?;
                let replacement = format!("<cols{namespace}>{}</cols>", new_column(""));
                xml.insert_str(start, &replacement);
                return Ok(());
            }
            b"col" => {
                let Some((min, max)) = column_span(tag) else {
                    continue;
                };
                if column < min {
                    xml.insert_str(start, &new_column(&namespace));
                    return Ok(());
                }
                if column <= max {
                    let replacement = column_width_xml(tag, min, max, column, width)?;
                    if !empty {
                        reader
                            .read_to_end(tag.name())
                            .map_err(|error| error.to_string())?;
                    }
                    xml.replace_range(start..xml_offset(reader.buffer_position()), &replacement);
                    return Ok(());
                }
            }
            _ => {}
        }
    }
}

fn column_width_xml(
    tag: &BytesStart<'_>,
    min: usize,
    max: usize,
    column: usize,
    width: f64,
) -> Result<String, String> {
    let mut xml = String::new();
    if min < column {
        let left = tag_with_attributes(tag, &[("max", &(column - 1).to_string())])?;
        xml.push_str(&format!("<{left}/>"));
    }
    let index = column.to_string();
    let changed = tag_with_attributes(
        tag,
        &[
            ("min", &index),
            ("max", &index),
            ("width", &width.to_string()),
            ("customWidth", "1"),
        ],
    )?;
    xml.push_str(&format!("<{changed}/>"));
    if column < max {
        let right = tag_with_attributes(tag, &[("min", &(column + 1).to_string())])?;
        xml.push_str(&format!("<{right}/>"));
    }
    Ok(xml)
}

fn frozen_pane_xml(panes: Option<(usize, usize)>, prefix: &str) -> String {
    let Some((rows, columns)) = panes else {
        return String::new();
    };
    let active = match (rows, columns) {
        (0, 0) => return String::new(),
        (0, _) => "topRight",
        (_, 0) => "bottomLeft",
        _ => "bottomRight",
    };
    let mut pane = format!("<{prefix}pane");
    if columns > 0 {
        pane.push_str(&format!(r#" xSplit="{columns}""#));
    }
    if rows > 0 {
        pane.push_str(&format!(r#" ySplit="{rows}""#));
    }
    if rows < MAX_ROWS && columns < MAX_COLUMNS {
        let top_left = cell_reference(rows, columns);
        pane.push_str(&format!(r#" topLeftCell="{top_left}""#));
    }
    format!(r#"{pane} activePane="{active}" state="frozen"/>"#)
}

fn patch_freeze_panes(
    xml: &mut String,
    panes: Option<(usize, usize)>,
    replace_pane: bool,
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let view = primary_sheet_view(&mut reader)?;
    // At a missing view's insertion point the reader may already be in a sibling's namespace.
    let prefix = view
        .tag
        .name()
        .prefix()
        .map(|name| format!("{}:", String::from_utf8_lossy(name.as_ref())))
        .unwrap_or_default();
    let mut replacement = frozen_pane_xml(panes, &prefix);
    let mut removed = Vec::new();
    if view.tag.local_name().as_ref() != b"sheetView" {
        if replacement.is_empty() {
            return Ok(());
        }
        replacement =
            format!(r#"<{prefix}sheetView workbookViewId="0">{replacement}</{prefix}sheetView>"#);
        if view.tag.local_name().as_ref() == b"worksheet" {
            replacement = format!("<{prefix}sheetViews>{replacement}</{prefix}sheetViews>");
        }
    } else if !view.empty {
        loop {
            let (start, child) =
                next_spreadsheet_tag(&mut reader, |name| matches!(name, b"pane" | b"selection"))?;
            let tag = match &child {
                Event::Start(tag) | Event::Empty(tag) => tag,
                Event::End(tag) if tag.local_name().as_ref() == b"sheetView" => break,
                Event::Eof => return Err("invalid sheet view".to_owned()),
                _ => continue,
            };
            let remove = if tag.local_name().as_ref() == b"pane" {
                if !replace_pane && frozen_pane_counts(tag)? == panes {
                    return Ok(());
                }
                true
            } else {
                !removed.is_empty()
                    && matches!(
                        event_attribute(tag, b"pane").as_deref(),
                        Some("topRight" | "bottomLeft" | "bottomRight")
                    )
            };
            if matches!(child, Event::Start(_)) {
                reader
                    .read_to_end(tag.name())
                    .map_err(|error| error.to_string())?;
            }
            if remove {
                removed.push(start..xml_offset(reader.buffer_position()));
            }
        }
    }
    if view.empty {
        if !replacement.is_empty() {
            xml.replace_range(
                view.offset - 2..view.offset,
                &expand_empty(&view.tag, &replacement),
            );
        }
    } else {
        let offset = view.offset;
        for range in removed.into_iter().rev() {
            xml.replace_range(range, "");
        }
        xml.insert_str(offset, &replacement);
    }
    Ok(())
}

fn clear_sheet_data(xml: &mut String) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, "worksheet")?;
    let mut removed = Vec::new();
    let mut has_data = false;
    loop {
        let (start, event) = next_worksheet_child(&mut reader, namespace, |name| {
            matches!(
                name,
                b"cols" | b"sheetData" | b"hyperlinks" | b"tableParts" | b"pivotTableParts"
            )
        })?;
        let (tag, contents) = match event {
            Event::Start(tag) => (tag, Some(skip_xml_element(&mut reader)?)),
            Event::Empty(tag) => (tag, None),
            Event::End(_) | Event::Eof => break,
            _ => continue,
        };
        if tag.local_name().as_ref() == b"sheetData" {
            has_data = true;
            if let Some(contents) = contents {
                removed.push(contents);
            }
        } else {
            removed.push(start..xml_offset(reader.buffer_position()));
        }
    }
    if !has_data {
        return Err("missing sheet data".to_owned());
    }
    for range in removed.into_iter().rev() {
        xml.replace_range(range, "");
    }
    Ok(())
}

fn remove_cell(xml: &mut String, reference: &str) -> Result<(), String> {
    if let Some(cell) = find_cell(xml, reference)? {
        xml.replace_range(cell.range, "");
    }
    Ok(())
}

fn relationship_target(xml: &str, id: &str) -> Option<String> {
    crate::ooxml::relationship_target(xml, id)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn appending_sparse_rows_matches_individual_patches() {
        let mut workbook = WorkbookState::empty(Default::default(), Default::default());
        workbook
            .formula_caches
            .insert((0, 5, 2), CachedValue::Number(12.0));
        let mut metadata = OoxmlMetadata::default();
        metadata.patches.extend([
            ((0, 5, 2), CellValue::Formula("=C3*2".into())),
            ((0, 2, 2), CellValue::Number(6.0)),
            ((0, 2, 0), CellValue::Text(" a & b ".into())),
            ((0, 6, 0), CellValue::Blank),
            ((0, 8, 3), CellValue::Blank),
            ((1, 0, 0), CellValue::Boolean(false)),
        ]);
        let styles = CellStyleIds::from([((0, 2, 2), 5), ((0, 8, 3), 9)]);
        for data in [
            "<sheetData/>",
            "<sheetData></sheetData>",
            r#"<sheetData><row r="2" hidden="1"><c r="B2" s="1"/></row></sheetData>"#,
        ] {
            let mut xml = format!("<worksheet>{data}<extLst/></worksheet>");
            let mut expected = xml.clone();
            for (&(sheet, row, column), value) in &metadata.patches {
                if sheet == 0 {
                    let pos = (sheet, row, column);
                    patch_cell(
                        &mut expected,
                        &cell_reference(row, column),
                        value,
                        styles.get(&pos).copied(),
                        workbook.date_1904,
                        workbook.formula_caches.get(&pos),
                    )
                    .unwrap();
                }
            }

            assert!(batch_patch_cells(
                &mut xml, 0, &workbook, &metadata, &styles
            ));
            assert_eq!(xml, expected);
        }
    }

    #[test]
    fn appended_links_styles_and_layout_survive_the_full_patch() {
        use crate::filesystem::FileSystemStorage;
        use ruxcel_application::workbook_service::WorkbookService;

        let mut source = rust_xlsxwriter::Workbook::new();
        source.add_worksheet().write_number(0, 0, 7.0).unwrap();
        let original = source.save_to_buffer().unwrap();
        let service = WorkbookService::new(OoxmlCodec, FileSystemStorage);
        let mut opened = service.open_bytes(&original).unwrap();
        let target = "https://example.com/report";
        opened.metadata.patches.extend([
            (
                (0, 2, 1),
                CellValue::Link(LinkData::from_url(target.into(), Some("Report".into()))),
            ),
            ((0, 5, 2), CellValue::Blank),
            ((0, 6, 3), CellValue::Blank),
        ]);
        opened.state.values.extend(opened.metadata.patches.clone());
        let mut style = default_style();
        style.font.bold = true;
        opened.state.styles.insert((0, 5, 2), style);
        opened.state.row_heights.insert((0, 5), 27.0);

        let saved = patch_xlsx(&original, &opened.state, &opened.metadata).unwrap();
        let state = service.open_bytes(&saved).unwrap().state;

        assert!(matches!(&state.values[&(0, 2, 1)], CellValue::Link(link)
            if link.url == target && link.display_text.as_deref() == Some("Report")));
        assert!(state.source_styles[&(0, 5, 2)].font.bold);
        assert_eq!(state.row_heights[&(0, 5)], 27.0);
        let mut archive = ZipArchive::new(Cursor::new(saved)).unwrap();
        let xml = zip_text(&mut archive, "xl/worksheets/sheet1.xml").unwrap();
        assert!(xml.contains(r#"<dimension ref="A1:C6""#));
        assert!(!xml.contains("D7"));
    }

    #[test]
    fn appended_rows_inherit_the_sheet_data_namespace() {
        let workbook = WorkbookState::empty(Default::default(), Default::default());
        let mut metadata = OoxmlMetadata::default();
        metadata.patches.insert((0, 1, 2), CellValue::Number(2.0));
        metadata.patches.insert((0, 1, 0), CellValue::Number(1.0));
        metadata.patches.insert((0, 4, 0), CellValue::Boolean(true));
        for namespace in [MAIN_NS, STRICT_MAIN_NS] {
            let mut xml = format!(
                r#"<m:worksheet xmlns:m="{namespace}" xmlns="urn:other"><m:sheetData custom="keep"/></m:worksheet>"#
            );

            assert!(batch_patch_cells(
                &mut xml,
                0,
                &workbook,
                &metadata,
                &CellStyleIds::new()
            ));

            assert!(xml.contains(r#"<m:sheetData custom="keep">"#));
            assert!(xml.ends_with("</m:sheetData></m:worksheet>"));
            let mut cells = Vec::new();
            visit_worksheet_cells(&xml, "sheet", |pos, _, _| cells.push(pos)).unwrap();
            assert_eq!(cells, [(1, 0), (1, 2), (4, 0)]);
        }
    }

    #[test]
    fn existing_or_ambiguous_rows_stay_on_the_individual_patch_path() {
        let workbook = WorkbookState::empty(Default::default(), Default::default());
        let mut metadata = OoxmlMetadata::default();
        metadata.patches.insert((0, 1, 0), CellValue::Blank);
        metadata.patches.insert((0, 4, 0), CellValue::Boolean(true));
        for data in [
            r#"<sheetData><row r="2" hidden="1"/></sheetData>"#,
            r#"<sheetData><row r="1"><c r="A2"/></row></sheetData>"#,
            "<sheetData/><sheetData/>",
            "<sheetViews/>",
        ] {
            let source = format!("<worksheet>{data}</worksheet>");
            let mut xml = source.clone();

            assert!(!batch_patch_cells(
                &mut xml,
                0,
                &workbook,
                &metadata,
                &CellStyleIds::new()
            ));
            assert_eq!(xml, source);
        }
    }
}
