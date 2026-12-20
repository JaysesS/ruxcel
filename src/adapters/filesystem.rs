use std::fs::{File, OpenOptions};
use std::io::{self, BufReader, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use ruxcel_application::workbook_service::{BatchInput, WorkbookStorage};

pub struct FileSystemStorage;

impl FileSystemStorage {
    pub fn read(path: &Path) -> Result<Vec<u8>, String> {
        <Self as WorkbookStorage>::read(&Self, path)
    }

    pub fn write_atomic(path: &Path, bytes: &[u8]) -> Result<(), String> {
        <Self as WorkbookStorage>::write_atomic(&Self, path, bytes)
    }
}

impl WorkbookStorage for FileSystemStorage {
    fn read(&self, path: &Path) -> Result<Vec<u8>, String> {
        std::fs::read(path).map_err(|error| error.to_string())
    }

    fn read_limited(&self, path: &Path, max_bytes: u64) -> Result<Vec<u8>, String> {
        let file = File::open(path).map_err(|error| error.to_string())?;
        read_limited(file, max_bytes)
    }

    fn open_batch(&self, path: &Path, max_bytes: u64) -> Result<BatchInput, String> {
        let file = File::open(path).map_err(|error| error.to_string())?;
        let metadata = file.metadata().map_err(|error| error.to_string())?;
        if !metadata.is_file() || metadata.len() == 0 {
            return read_limited(file, max_bytes).map(BatchInput::Bytes);
        }
        let length = metadata.len();
        let source = BatchFile {
            file,
            length,
            position: 0,
        };
        Ok(BatchInput::Stream {
            reader: Box::new(BufReader::new(source)),
            length,
        })
    }

    fn write_atomic(&self, path: &Path, bytes: &[u8]) -> Result<(), String> {
        let (temporary_path, mut file) = create_temporary_file(path)?;
        let write_result = file.write_all(bytes);
        drop(file);
        if let Err(error) = write_result {
            #[expect(
                clippy::let_underscore_must_use,
                reason = "best-effort cleanup must preserve the original I/O error"
            )]
            let _ = std::fs::remove_file(&temporary_path);
            return Err(error.to_string());
        }
        std::fs::rename(&temporary_path, path).map_err(|error| {
            #[expect(
                clippy::let_underscore_must_use,
                reason = "best-effort cleanup must preserve the original I/O error"
            )]
            let _ = std::fs::remove_file(&temporary_path);
            error.to_string()
        })
    }
}

// Keep the initial EOF even if more bytes are appended during a scan.
struct BatchFile {
    file: File,
    length: u64,
    position: u64,
}

impl Read for BatchFile {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let remaining = self.length.saturating_sub(self.position);
        let len = usize::try_from(remaining)
            .unwrap_or(usize::MAX)
            .min(buf.len());
        let read = self.file.read(&mut buf[..len])?;
        self.position += read as u64;
        Ok(read)
    }
}

impl Seek for BatchFile {
    fn seek(&mut self, position: SeekFrom) -> io::Result<u64> {
        let position = match position {
            SeekFrom::End(delta) => SeekFrom::Start(
                self.length
                    .checked_add_signed(delta)
                    .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "invalid seek"))?,
            ),
            other => other,
        };
        self.position = self.file.seek(position)?;
        Ok(self.position)
    }
}

fn read_limited(source: impl Read, max_bytes: u64) -> Result<Vec<u8>, String> {
    let mut bytes = Vec::new();
    source
        .take(max_bytes.saturating_add(1))
        .read_to_end(&mut bytes)
        .map_err(|error| error.to_string())?;
    if bytes.len() as u64 > max_bytes {
        return Err("XLSX exceeds compressed size limit".to_owned());
    }
    Ok(bytes)
}

fn create_temporary_file(path: &Path) -> Result<(PathBuf, File), String> {
    static NEXT_TEMP_ID: AtomicU64 = AtomicU64::new(0);
    let name = path
        .file_name()
        .ok_or_else(|| "save: path has no file name".to_owned())?;
    loop {
        let mut temporary_name = name.to_os_string();
        temporary_name.push(format!(
            ".{}.{}.tmp",
            std::process::id(),
            NEXT_TEMP_ID.fetch_add(1, Ordering::Relaxed)
        ));
        let temporary_path = path.with_file_name(temporary_name);
        match OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&temporary_path)
        {
            Ok(file) => return Ok((temporary_path, file)),
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(error) => return Err(error.to_string()),
        }
    }
}

#[cfg(test)]
mod tests {
    use std::io::{Read, Seek, SeekFrom, Write};
    use std::path::PathBuf;
    use std::sync::{Arc, Barrier};
    use std::thread;

    use super::{
        create_temporary_file, read_limited, BatchInput, FileSystemStorage, WorkbookStorage,
    };

    fn temporary_path(name: &str) -> PathBuf {
        std::env::temp_dir().join(format!("ruxcel-{name}-{}", std::process::id()))
    }

    #[test]
    fn batch_source_uses_initial_length_even_after_append() {
        let path = temporary_path("batch-source.xlsx");
        std::fs::write(&path, b"abcd").unwrap();
        let BatchInput::Stream { mut reader, length } =
            FileSystemStorage.open_batch(&path, 4).unwrap()
        else {
            panic!("regular input must remain seekable");
        };
        std::fs::OpenOptions::new()
            .append(true)
            .open(&path)
            .unwrap()
            .write_all(b"efgh")
            .unwrap();

        assert_eq!(length, 4);
        assert_eq!(reader.seek(SeekFrom::End(-2)).unwrap(), 2);
        let mut bytes = Vec::new();
        reader.read_to_end(&mut bytes).unwrap();
        assert_eq!(bytes, b"cd");
        drop(reader);
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn limited_read_stops_after_first_excess_byte() {
        let mut source = &b"abcdefgh"[..];

        let error = read_limited(&mut source, 4).unwrap_err();

        assert_eq!(error, "XLSX exceeds compressed size limit");
        assert_eq!(source, b"fgh");
        assert_eq!(read_limited(source, 3).unwrap(), b"fgh");
        assert_eq!(read_limited(source, u64::MAX).unwrap(), b"fgh");
    }

    #[test]
    fn creates_distinct_temporary_files_for_one_target() {
        let path = temporary_path("unique-save.xlsx");
        let (first_path, first_file) = create_temporary_file(&path).unwrap();
        let (second_path, second_file) = create_temporary_file(&path).unwrap();
        assert_ne!(first_path, second_path);
        drop((first_file, second_file));
        std::fs::remove_file(first_path).unwrap();
        std::fs::remove_file(second_path).unwrap();
    }

    #[test]
    fn concurrent_saves_leave_one_complete_workbook() {
        let path = temporary_path("concurrent-save.xlsx");
        let barrier = Arc::new(Barrier::new(2));
        let payloads = [vec![b'A'; 1_000_000], vec![b'B'; 1_000_000]];
        let handles = payloads
            .iter()
            .map(|payload| {
                let path = path.clone();
                let barrier = Arc::clone(&barrier);
                let payload = payload.clone();
                thread::spawn(move || {
                    barrier.wait();
                    FileSystemStorage::write_atomic(&path, &payload)
                })
            })
            .collect::<Vec<_>>();
        for handle in handles {
            handle.join().unwrap().unwrap();
        }
        let saved = FileSystemStorage::read(&path).unwrap();
        assert!(saved == payloads[0] || saved == payloads[1]);
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn failed_replace_preserves_target_and_removes_temporary_file() {
        let directory = temporary_path("failed-save");
        let target = directory.join("report.xlsx");
        std::fs::create_dir(&directory).unwrap();
        std::fs::create_dir(&target).unwrap();
        assert!(FileSystemStorage::write_atomic(&target, b"new").is_err());
        assert!(target.is_dir());
        assert_eq!(std::fs::read_dir(&directory).unwrap().count(), 1);
        std::fs::remove_dir(target).unwrap();
        std::fs::remove_dir(directory).unwrap();
    }

    #[test]
    fn atomically_replaces_existing_file() {
        let path = temporary_path("filesystem-adapter.xlsx");
        std::fs::write(&path, b"old").unwrap();
        FileSystemStorage::write_atomic(&path, b"new").unwrap();
        assert_eq!(FileSystemStorage::read(&path).unwrap(), b"new");
        std::fs::remove_file(path).unwrap();
    }
}
