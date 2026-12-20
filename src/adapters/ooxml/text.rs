use std::fmt::Write;

pub(super) fn invalid_xml_character(ch: char) -> bool {
    matches!(ch, '\0'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}' | '\u{fffe}' | '\u{ffff}')
}

fn code_prefix(text: &str) -> Option<u16> {
    let digits = text.strip_prefix("_x")?.get(..4)?;
    if !digits.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        return None;
    }
    u16::from_str_radix(digits, 16).ok()
}

// SpreadsheetML escapes literal code prefixes by encoding only the underscore.
// The decoded underscore must never be scanned a second time.
pub(super) fn decode_xstring(mut text: &str) -> String {
    let mut result = String::with_capacity(text.len());
    while let Some(index) = text.find("_x") {
        result.push_str(&text[..index]);
        text = &text[index..];
        if let Some(ch) = code_prefix(text)
            .filter(|_| text.as_bytes().get(6) == Some(&b'_'))
            .and_then(|code| char::from_u32(code.into()))
        {
            result.push(ch);
            text = &text[7..];
        } else {
            result.push('_');
            text = &text[1..];
        }
    }
    result.push_str(text);
    result
}

// XML references preserve tab, LF and CR in attributes. Inline cell text
// uses the same CR escape as the shared string writer.
pub(super) fn encode_xstring(text: &str) -> String {
    let mut result = String::with_capacity(text.len());
    for (index, ch) in text.char_indices() {
        match ch {
            // An encoded control can supply the trailing underscore, e.g.
            // "_x0041" followed by CR. Protect the prefix before encoding it.
            '_' if index + 6 < text.len() && code_prefix(&text[index..]).is_some() => {
                result.push_str("_x005F_")
            }
            ch if invalid_xml_character(ch) => {
                write!(result, "_x{:04X}_", ch as u32).unwrap();
            }
            _ => result.push(ch),
        }
    }
    result
}

pub(crate) fn inline_text(value: &str) -> String {
    let preserve = (value.trim() != value).then_some(" xml:space=\"preserve\"");
    format!(
        "<t{}>{}</t>",
        preserve.unwrap_or_default(),
        super::xml_escape(&encode_xstring(value)).replace('\r', "_x000D_")
    )
}
