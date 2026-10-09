use std::path::Path;

use ruxcel_application::workbook_service::WorkbookStorage;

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

    fn write_atomic(&self, path: &Path, bytes: &[u8]) -> Result<(), String> {
        let temporary_path = path.with_extension(format!(
            "{}.tmp",
            path.extension()
                .and_then(|extension| extension.to_str())
                .unwrap_or_default()
        ));
        if let Err(error) = std::fs::write(&temporary_path, bytes) {
            let _ = std::fs::remove_file(&temporary_path);
            return Err(error.to_string());
        }
        std::fs::rename(&temporary_path, path).map_err(|error| {
            let _ = std::fs::remove_file(&temporary_path);
            error.to_string()
        })
    }
}

#[cfg(test)]
mod tests {
    use std::path::PathBuf;

    use super::FileSystemStorage;

    fn temporary_path(name: &str) -> PathBuf {
        std::env::temp_dir().join(format!("ruxcel-{name}-{}", std::process::id()))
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
