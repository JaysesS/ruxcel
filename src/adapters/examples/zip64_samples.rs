//! Repack the small E52 fixtures using the same zip crate as both XLSX writers.
//! The Python driver checks the output independently before handing it to Excel.
use std::io::{self, Cursor};
use std::path::Path;

use zip::write::SimpleFileOptions;
use zip::{ZipArchive, ZipWriter};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args_os()
        .nth(1)
        .ok_or("missing output directory")?;
    let directory = Path::new(&path);
    for branch in ["new", "edited"] {
        let control = std::fs::read(directory.join(format!("zip32-{branch}.xlsx")))?;
        let mut archive = ZipArchive::new(Cursor::new(control))?;
        for variant in ["part", "directory"] {
            let mut writer = ZipWriter::new(Cursor::new(Vec::new()));
            for index in 0..archive.len() {
                let mut part = archive.by_index(index)?;
                let worksheet = part.name() == "xl/worksheets/sheet1.xml";
                writer.start_file(
                    part.name(),
                    SimpleFileOptions::default().large_file(worksheet),
                )?;
                io::copy(&mut part, &mut writer)?;
            }
            if variant == "directory" {
                writer.set_zip64_comment(Some(""));
            }
            let mut bytes = writer.finish()?.into_inner();
            if variant == "directory" {
                // zip 2.4.2 writes the true (small) counts even for a forced
                // ZIP64 footer. Mark count overflow as in a real large directory.
                let footer = bytes.last_chunk_mut::<22>().ok_or("missing EOCD")?;
                footer[8..12].fill(0xff);
            }
            std::fs::write(
                directory.join(format!("zip64-{variant}-{branch}.xlsx")),
                bytes,
            )?;
        }
    }
    Ok(())
}
