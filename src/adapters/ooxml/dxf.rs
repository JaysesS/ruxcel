use super::xml_offset;
use std::collections::HashMap;

use quick_xml::events::{BytesStart, Event};
use quick_xml::NsReader;

use super::{
    builtin_number_format, decode_xstring, event_attribute, next_spreadsheet_tag,
    number_format_attributes, spreadsheet_namespace,
};
use crate::patcher::edit_tag_attributes;

#[derive(Clone, Default)]
pub(crate) struct DifferentialFormat {
    pub code: Option<String>,
    pub number_id: Option<u32>,
    source: Option<DxfXml>,
}

// A dxf can contain a font, fill, alignment, protection or extensions. When
// changing its number format, copy the remaining XML under the same parent.
#[derive(Clone)]
struct DxfXml {
    before: String,
    after: String,
    number_tag: String,
    keep_without_number: bool,
}

impl DifferentialFormat {
    pub(crate) fn with_number(
        &self,
        number: Option<(&str, u32)>,
        namespace: &str,
    ) -> Option<String> {
        let Some((code, id)) = number else {
            let source = self.source.as_ref().filter(|s| s.keep_without_number)?;
            return Some(format!("{}{}", source.before, source.after));
        };
        let attrs = number_format_attributes(id, code);
        Some(match &self.source {
            Some(s) => format!("{}<{} {attrs}/>{}", s.before, s.number_tag, s.after),
            None => format!(r#"<dxf xmlns="{namespace}"><numFmt {attrs}/></dxf>"#),
        })
    }
}

pub(super) fn read_dxf_formats(
    xml: &str,
    formats: &HashMap<u32, String>,
) -> Result<Vec<DifferentialFormat>, String> {
    let xml = xml.strip_prefix('\u{feff}').unwrap_or(xml);
    let mut reader = NsReader::from_str(xml);
    let (_, Event::Start(root)) = next_spreadsheet_tag(&mut reader, |name| name == b"styleSheet")?
    else {
        return Ok(Vec::new());
    };
    let namespace = spreadsheet_namespace(&reader, &root);
    let (_, Event::Start(section)) = next_spreadsheet_tag(&mut reader, |name| name == b"dxfs")?
    else {
        return Ok(Vec::new());
    };
    if spreadsheet_namespace(&reader, &section) != namespace {
        return Ok(Vec::new());
    }
    let mut dxfs = Vec::new();
    loop {
        let (start, event) = next_spreadsheet_tag(&mut reader, |name| name == b"dxf")?;
        let (tag, empty) = match event {
            Event::Start(tag) => (tag, false),
            Event::Empty(tag) => (tag, true),
            Event::End(_) => return Ok(dxfs),
            _ => return Err("invalid styles.xml: incomplete dxfs".to_owned()),
        };
        if spreadsheet_namespace(&reader, &tag) == namespace {
            dxfs.push(read_dxf(&mut reader, xml, start, &tag, empty, formats)?);
        } else if !empty {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
    }
}

fn read_dxf(
    reader: &mut NsReader<&[u8]>,
    xml: &str,
    start: usize,
    tag: &BytesStart<'_>,
    empty: bool,
    formats: &HashMap<u32, String>,
) -> Result<DifferentialFormat, String> {
    let namespace = spreadsheet_namespace(reader, tag);
    let mut dxf = DifferentialFormat::default();
    let mut number_tag = tag
        .name()
        .prefix()
        .map(|name| format!("{}:numFmt", String::from_utf8_lossy(name.as_ref())))
        .unwrap_or_else(|| "numFmt".to_owned());
    let has_attributes = tag.attributes().filter_map(Result::ok).any(|attr| {
        let key = attr.key.as_ref();
        key != b"xmlns" && !key.starts_with(b"xmlns:")
    });
    if empty {
        if has_attributes {
            dxf.source = Some(DxfXml {
                before: format!("<{}>", String::from_utf8_lossy(tag)),
                after: format!("</{}>", String::from_utf8_lossy(tag.name().as_ref())),
                number_tag,
                keep_without_number: true,
            });
        }
        return Ok(dxf);
    }
    let open = xml_offset(reader.buffer_position());
    let mut number = open..open;
    let close = loop {
        let (pos, child) =
            next_spreadsheet_tag(reader, |name| matches!(name, b"numFmt" | b"font"))?;
        let (child, empty) = match child {
            Event::Start(tag) => (tag, false),
            Event::Empty(tag) => (tag, true),
            Event::End(_) => break pos,
            _ => return Err("invalid styles.xml: incomplete dxf".to_owned()),
        };
        let direct = spreadsheet_namespace(reader, &child) == namespace;
        if !empty {
            reader
                .read_to_end(child.name())
                .map_err(|error| error.to_string())?;
        }
        let end = xml_offset(reader.buffer_position());
        if direct && child.local_name().as_ref() == b"numFmt" {
            number = pos..end;
            number_tag = edit_tag_attributes(&child, &[], &["numFmtId", "formatCode"])?;
            dxf.number_id =
                event_attribute(&child, b"numFmtId").and_then(|id| id.trim().parse().ok());
            dxf.code = event_attribute(&child, b"formatCode")
                .filter(|s| !s.is_empty())
                .map(|code| decode_xstring(&code))
                .or_else(|| {
                    let id = dxf.number_id?;
                    formats
                        .get(&id)
                        .cloned()
                        .or_else(|| builtin_number_format(id).map(str::to_owned))
                });
        } else if direct && number.is_empty() {
            // CT_Dxf places numFmt immediately after font.
            number = end..end;
        }
    };
    let keep_without_number = has_attributes
        || !xml[open..number.start].trim().is_empty()
        || !xml[number.end..close].trim().is_empty();
    if keep_without_number || number_tag != "numFmt" {
        dxf.source = Some(DxfXml {
            before: xml[start..number.start].to_owned(),
            after: xml[number.end..xml_offset(reader.buffer_position())].to_owned(),
            number_tag,
            keep_without_number,
        });
    }
    Ok(dxf)
}
