use std::io::{self, Cursor, Read, Seek, SeekFrom, Write};

use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, DateTime, ZipArchive, ZipWriter};

const DIRECTORY_OVERFLOW: &str = "classic ZIP directory limit exceeded, ZIP64 required";

// Both rust_xlsxwriter and our repackers use zip 2.x without large_file.
// It rejects oversized parts but silently upgrades the directory to ZIP64.
#[derive(Default)]
pub(crate) struct ZipBuffer<W = Cursor<Vec<u8>>>(pub(crate) W);

impl<W: Write> Write for ZipBuffer<W> {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        self.0.write(data)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.0.flush()
    }
}

impl<W: Seek> Seek for ZipBuffer<W> {
    fn seek(&mut self, position: SeekFrom) -> io::Result<u64> {
        // zip seeks back to patch each local header before writing the directory.
        // Reject an unrepresentable payload end *before* that seek. On compressed
        // size overflow zip 2.4.2 otherwise retries finish_file in Drop from the
        // middle of the header, which can underflow the size calculation.
        if let SeekFrom::Start(offset) = position {
            let end = self.0.stream_position()?;
            if offset < end && end > zip::ZIP64_BYTES_THR {
                return Err(io::Error::other(DIRECTORY_OVERFLOW));
            }
        }
        self.0.seek(position)
    }
}

impl ZipBuffer {
    pub(crate) fn into_bytes(self) -> Result<Vec<u8>, String> {
        let bytes = self.0.into_inner();
        let footer = bytes.last_chunk::<22>().ok_or("missing ZIP directory")?;
        check_directory(footer, bytes.len() as u64 - 22)?;
        Ok(bytes)
    }
}

// We write single-volume archives from offset zero without comments. In a
// classic archive the directory ends exactly at the 22-byte EOCD. An extra
// ZIP64 record/locator always leaves a gap, even if the entry count alone
// overflowed. The archive as a whole can legitimately exceed u32::MAX.
fn check_directory(footer: &[u8; 22], end: u64) -> Result<(), String> {
    if !footer.starts_with(b"PK\x05\x06") || footer[20..] != [0, 0] {
        return Err("invalid ZIP directory".into());
    }
    let size = u32::from_le_bytes(
        footer[12..16]
            .try_into()
            .map_err(|_| "invalid ZIP directory")?,
    );
    let start = u32::from_le_bytes(
        footer[16..20]
            .try_into()
            .map_err(|_| "invalid ZIP directory")?,
    );
    if u64::from(start) + u64::from(size) != end {
        return Err(DIRECTORY_OVERFLOW.into());
    }
    Ok(())
}

pub(crate) fn check_entry_count(count: usize) -> Result<(), String> {
    if count > zip::ZIP64_ENTRY_THR {
        return Err(format!("{DIRECTORY_OVERFLOW} ({count} entries)"));
    }
    Ok(())
}

fn check_part_size(name: &str, size: u64) -> Result<(), String> {
    // A name decoded from a legacy ZIP encoding can grow when emitted as UTF-8.
    if name.len() > usize::from(u16::MAX) {
        return Err("classic ZIP: encoded part name too long".to_owned());
    }
    if size > zip::ZIP64_BYTES_THR {
        return Err(format!("{name}: uncompressed size requires ZIP64"));
    }
    Ok(())
}

// The patcher already read this entry to EOF. Prove byte equality with the
// final chunks without retaining a second worksheet or relying on a checksum.
pub(crate) fn copy_unchanged_deflate(
    output: &mut ZipWriter<ZipBuffer>,
    source: &mut ZipArchive<Cursor<&[u8]>>,
    index: usize,
    chunks: &[&[u8]],
) -> Result<bool, String> {
    let directory = source.central_directory_start();
    let mut file = source.by_index(index).map_err(|error| error.to_string())?;
    if file.size() != chunks.iter().map(|chunk| chunk.len() as u64).sum::<u64>()
        || file.size() >= zip::ZIP64_BYTES_THR
        || file.compressed_size() >= file.size()
        || file
            .data_start()
            .checked_add(file.compressed_size())
            .is_none_or(|end| end > directory)
    {
        return Ok(false);
    }
    let mut buffer = [0; 8192];
    for chunk in chunks {
        for expected in chunk.chunks(buffer.len()) {
            let actual = &mut buffer[..expected.len()];
            file.read_exact(actual).map_err(|error| error.to_string())?;
            if actual != expected {
                return Ok(false);
            }
        }
    }
    // The final read also checks CRC. Raw copying itself does not verify it.
    if file
        .read(&mut buffer[..1])
        .map_err(|error| error.to_string())?
        != 0
    {
        return Err("invalid XLSX: incorrect uncompressed size".to_owned());
    }
    drop(file);
    let raw = source
        .by_index_raw(index)
        .map_err(|error| error.to_string())?;
    check_part_size(raw.name(), raw.size())?;
    output
        .raw_copy_file_touch(raw, DateTime::default_for_write(), Some(0o644))
        .map_err(|error| format!("classic ZIP: {error}"))?;
    Ok(true)
}

pub(crate) fn start_part<W: Write + Seek>(
    output: &mut ZipWriter<W>,
    name: &str,
) -> Result<(), String> {
    let options = SimpleFileOptions::default()
        .compression_method(CompressionMethod::Deflated)
        .compression_level(Some(6));
    output
        .start_file(name, options)
        .map_err(|error| format!("classic ZIP: {error}"))
}

pub(crate) fn write_part<W: Write + Seek>(
    output: &mut ZipWriter<W>,
    name: &str,
    chunks: &[&[u8]],
) -> Result<(), String> {
    check_part_size(name, chunks.iter().map(|chunk| chunk.len() as u64).sum())?;
    start_part(output, name)?;
    for chunk in chunks {
        output
            .write_all(chunk)
            .map_err(|error| format!("{name}: {error}"))?;
    }
    Ok(())
}

pub(crate) fn finish_to<W: Write + Read + Seek>(
    output: ZipWriter<ZipBuffer<W>>,
) -> Result<W, String> {
    let mut sink = output
        .finish()
        .map_err(|error| format!("classic ZIP: {error}"))?
        .0;
    let mut footer = [0; 22];
    let end = sink.seek(SeekFrom::End(-22)).map_err(|e| e.to_string())?;
    sink.read_exact(&mut footer).map_err(|e| e.to_string())?;
    check_directory(&footer, end)?;
    Ok(sink)
}

pub(crate) fn finish(output: ZipWriter<ZipBuffer>) -> Result<Vec<u8>, String> {
    output
        .finish()
        .map_err(|error| format!("classic ZIP: {error}"))?
        .into_bytes()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_the_full_width_of_each_classic_zip_field() {
        let mut name = "名".repeat(usize::from(u16::MAX) / 3);
        assert!(check_part_size(&name, 0).is_ok());
        name.push('x');
        assert!(check_part_size(&name, 0).is_err());

        let max = u64::from(u32::MAX);
        for size in [max - 1, max, max + 1] {
            assert_eq!(check_part_size("sheet.xml", size).is_ok(), size <= max);

            let mut buffer: ZipBuffer = ZipBuffer::default();
            buffer.0.set_position(size);
            assert_eq!(buffer.seek(SeekFrom::Start(14)).is_ok(), size <= max);

            for (offset, length) in [(size, 500u64), (500u64, size)] {
                let mut footer = [0; 22];
                footer[..4].copy_from_slice(b"PK\x05\x06");
                footer[12..16]
                    .copy_from_slice(&u32::try_from(length.min(max)).unwrap().to_le_bytes());
                footer[16..20]
                    .copy_from_slice(&u32::try_from(offset.min(max)).unwrap().to_le_bytes());
                assert_eq!(
                    check_directory(&footer, offset + length).is_ok(),
                    size <= max
                );
            }
        }
        for count in [65_534, 65_535, 65_536] {
            assert_eq!(check_entry_count(count).is_ok(), count <= 65_535);
        }
    }

    #[test]
    fn rejects_zip64_directory_emitted_by_finish_even_for_a_tiny_part() {
        let mut output = ZipWriter::new(ZipBuffer::default());
        output.set_zip64_comment(Some(""));
        write_part(&mut output, "sheet.xml", &[b"<sheet/>"]).unwrap();
        assert_eq!(finish(output).unwrap_err(), DIRECTORY_OVERFLOW);
    }
}
