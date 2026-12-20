use std::io::{self, BufRead, BufReader, Read, Seek};

use flate2::{Decompress, FlushDecompress, Status};
use quick_xml::{events::Event, NsReader};
use ruxcel_application::workbook_service::BatchScanError;
use zip::{read::ZipFile, CompressionMethod, ZipArchive};

const SIZE: &str = "XLSX exceeds uncompressed size limit";
const RATIO: &str = "XLSX exceeds compression ratio limit";
const MISMATCH: &str = "invalid XLSX: incorrect uncompressed size";

#[derive(Clone, Copy)]
pub(super) enum ZipSource<'a> {
    Bytes(&'a [u8]),
    Stream(u64),
}

// Reserve every part's declared size once. A second pass over the same sheet
// uses the same allowance. No part can finish with a different actual size.
pub(super) struct ZipBudget {
    spare: u64,
    ratio: u64,
}

impl ZipBudget {
    pub(crate) fn check<R: Read + Seek>(
        archive: &mut ZipArchive<R>,
        mut spare: u64,
        ratio: u64,
    ) -> Result<Self, String> {
        for index in 0..archive.len() {
            let file = archive
                .by_index_raw(index)
                .map_err(|error| format!("invalid XLSX: {error}"))?;
            spare = spare.checked_sub(file.size()).ok_or(SIZE)?;
            if file.size() > file.compressed_size().saturating_mul(ratio) {
                return Err(RATIO.to_owned());
            }
        }
        Ok(Self { spare, ratio })
    }

    pub(crate) fn reader<'a>(
        &self,
        file: ZipFile<'a>,
        source: ZipSource<'a>,
    ) -> Result<Box<dyn Read + 'a>, String> {
        let remaining = self.spare + file.size();
        if file.compression() == CompressionMethod::Stored {
            if file.compressed_size() > remaining {
                return Err(SIZE.to_owned());
            }
            if file.size() != file.compressed_size() {
                return Err(MISMATCH.to_owned());
            }
            return Ok(Box::new(file));
        }
        if file.compression() != CompressionMethod::Deflated {
            return Err("invalid XLSX: unsupported compression method".to_owned());
        }
        let expected_crc = file.crc32();
        let expected_size = file.size();
        let compressed_size = file.compressed_size();
        let compressed: Box<dyn BufRead + 'a> = match source {
            ZipSource::Bytes(bytes) => {
                let start =
                    usize::try_from(file.data_start()).map_err(|_| "invalid XLSX: data offset")?;
                let len =
                    usize::try_from(compressed_size).map_err(|_| "invalid XLSX: part size")?;
                Box::new(
                    bytes
                        .get(start..)
                        .and_then(|data| data.get(..len))
                        .ok_or("invalid XLSX: truncated ZIP entry")?,
                )
            }
            ZipSource::Stream(length) => {
                if file
                    .data_start()
                    .checked_add(compressed_size)
                    .is_none_or(|end| end > length)
                {
                    return Err("invalid XLSX: truncated ZIP entry".to_owned());
                }
                Box::new(BufReader::new(file))
            }
        };
        Ok(Box::new(DeflatePart {
            compressed,
            compressed_size,
            inflater: Decompress::new(false),
            crc: crc32fast::Hasher::new(),
            expected_crc,
            expected_size,
            remaining,
            ratio: self.ratio,
            finished: false,
            pending_ratio_error: false,
        }))
    }
}

// A ZIP decoder may read ahead past the final block. Only bytes actually
// consumed by DEFLATE can count towards the final compression ratio.
struct DeflatePart<'a> {
    compressed: Box<dyn BufRead + 'a>,
    compressed_size: u64,
    inflater: Decompress,
    crc: crc32fast::Hasher,
    expected_crc: u32,
    expected_size: u64,
    remaining: u64,
    ratio: u64,
    finished: bool,
    pending_ratio_error: bool,
}

impl Read for DeflatePart<'_> {
    fn read(&mut self, buffer: &mut [u8]) -> io::Result<usize> {
        if self.pending_ratio_error {
            return Err(io::Error::other(RATIO));
        }
        if self.finished || buffer.is_empty() {
            return Ok(0);
        }
        let output = self.inflater.total_out();
        // Return the valid prefix before reporting a late limit failure.
        let ratio_bound = self.compressed_size.saturating_mul(self.ratio);
        let available = (ratio_bound.min(self.remaining) - output).max(1);
        let len = usize::try_from(available)
            .unwrap_or(usize::MAX)
            .min(buffer.len());
        let byte_count = |n| usize::try_from(n).map_err(|_| io::Error::other(SIZE));
        loop {
            let input = self.inflater.total_in();
            let written = byte_count(self.inflater.total_out() - output)?;
            // Retrying the whole read would discard output already produced
            // from the previous compressed block and leave the CRC incomplete.
            let block = match self.compressed.fill_buf() {
                Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
                result => result?,
            };
            let block_len = block.len();
            let status = self
                .inflater
                .decompress(block, &mut buffer[written..len], FlushDecompress::None)
                .map_err(|error| io::Error::other(format!("invalid XLSX: {error}")))?;
            let consumed = byte_count(self.inflater.total_in() - input)?;
            self.compressed.consume(consumed);
            let produced = byte_count(self.inflater.total_out() - output)?;
            if self.inflater.total_out() > self.remaining {
                return Err(io::Error::other(SIZE));
            }
            self.finished = status == Status::StreamEnd;
            // A compressed input boundary must not change the last batch
            // delivered before a CRC or size error in this output buffer.
            if !self.finished
                && produced < len
                && consumed > 0
                && consumed == block_len
                && self.inflater.total_in() < self.compressed_size
            {
                continue;
            }
            let compressed = if self.finished {
                self.inflater.total_in()
            } else {
                self.compressed_size
            };
            let actual_bound = compressed.saturating_mul(self.ratio);
            if self.inflater.total_out() > actual_bound {
                // A padded compressed size can hide a violation until StreamEnd.
                // Return only the allowed bytes so read-ahead cannot erase an
                // earlier complete batch inside this buffer.
                if actual_bound > output {
                    self.pending_ratio_error = true;
                    return byte_count(actual_bound - output);
                }
                return Err(io::Error::other(RATIO));
            }
            self.crc.update(&buffer[..produced]);
            if self.finished {
                if compressed != self.compressed_size
                    || self.crc.clone().finalize() != self.expected_crc
                {
                    return Err(io::Error::other(
                        "invalid XLSX: incorrect DEFLATE size or CRC",
                    ));
                }
                if self.inflater.total_out() != self.expected_size {
                    return Err(io::Error::other(MISMATCH));
                }
            }
            if self.finished || produced > 0 {
                return Ok(produced);
            }
            if self.inflater.total_in() == input {
                return Err(io::Error::other("invalid XLSX: incomplete DEFLATE stream"));
            }
        }
    }
}

// Count raw XML events before any namespace, row or column filtering.
pub(super) struct XmlDepth {
    level: usize,
    limit: usize,
}

impl XmlDepth {
    pub(crate) fn new(limit: usize) -> Self {
        Self { level: 0, limit }
    }

    // The metadata pass consumes every event in sheetData just to check depth.
    #[inline(always)]
    pub(crate) fn next<'a, R: io::BufRead>(
        &mut self,
        reader: &mut NsReader<R>,
        buffer: &'a mut Vec<u8>,
    ) -> Result<Event<'a>, BatchScanError> {
        buffer.clear();
        let event = reader
            .read_event_into(buffer)
            .map_err(|error| match error {
                quick_xml::Error::Io(error) => BatchScanError::Io(error.to_string()),
                other => BatchScanError::Value(other.to_string()),
            })?;
        match &event {
            Event::Start(_) | Event::Empty(_) if self.level >= self.limit => {
                return Err(BatchScanError::Io(
                    "XML exceeds nesting depth limit".to_owned(),
                ));
            }
            Event::Start(_) => self.level += 1,
            Event::End(_) => self.level = self.level.saturating_sub(1),
            _ => {}
        }
        Ok(event)
    }

    pub(crate) fn skip<R: io::BufRead>(
        &mut self,
        reader: &mut NsReader<R>,
        buffer: &mut Vec<u8>,
    ) -> Result<(), BatchScanError> {
        let start = self.level;
        while self.level >= start {
            if matches!(self.next(reader, buffer)?, Event::Eof) {
                return Err("incomplete XML element".to_owned().into());
            }
        }
        Ok(())
    }
}

#[test]
fn retry_interrupted_input_after_partial_inflate() {
    struct TwoBlocks(u8);
    impl Read for TwoBlocks {
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            self.0 += 1;
            // Two uncompressed DEFLATE blocks with a transient failure between them.
            let block: &[u8] = match self.0 {
                1 => &[0, 3, 0, 252, 255, b'a', b'b', b'c'],
                2 => return Err(io::ErrorKind::Interrupted.into()),
                3 => &[1, 1, 0, 254, 255, b'd'],
                _ => return Ok(0),
            };
            buf[..block.len()].copy_from_slice(block);
            Ok(block.len())
        }
    }

    let mut part = DeflatePart {
        compressed: Box::new(BufReader::with_capacity(8, TwoBlocks(0))),
        compressed_size: 14,
        inflater: Decompress::new(false),
        crc: crc32fast::Hasher::new(),
        expected_crc: crc32fast::hash(b"abcd"),
        expected_size: 4,
        remaining: 4,
        ratio: 100,
        finished: false,
        pending_ratio_error: false,
    };
    let mut result = Vec::new();

    part.read_to_end(&mut result).unwrap();

    assert_eq!(result, b"abcd");
}
