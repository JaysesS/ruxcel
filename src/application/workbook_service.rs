use std::borrow::Cow;
use std::path::{Path, PathBuf};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    mpsc::{sync_channel, Receiver, RecvError, SyncSender, TrySendError},
    Arc,
};
use std::thread::JoinHandle;
use std::time::Duration;

use ruxcel_domain::error::DomainError;
use ruxcel_domain::operations::{validate_worksheet_name, worksheet_index};
use ruxcel_domain::styles::StyleData;
use ruxcel_domain::workbook::{WorkbookDefaults, WorkbookState};

#[derive(Debug)]
pub enum ApplicationError {
    Domain(DomainError),
    External(String),
}

impl std::fmt::Display for ApplicationError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Domain(error) => error.fmt(formatter),
            Self::External(error) => error.fmt(formatter),
        }
    }
}

impl std::error::Error for ApplicationError {}

impl From<DomainError> for ApplicationError {
    fn from(error: DomainError) -> Self {
        Self::Domain(error)
    }
}

pub trait WorkbookCodec {
    type Metadata;

    fn read(&self, bytes: Cow<'_, [u8]>) -> Result<OpenedWorkbook<Self::Metadata>, String>;
    fn write(
        &self,
        state: &WorkbookState,
        metadata: &Self::Metadata,
    ) -> Result<Vec<u8>, ApplicationError>;

    fn validate_load_limits(
        &self,
        _bytes: &[u8],
        _limits: WorkbookLoadLimits,
    ) -> Result<(), String> {
        Ok(())
    }

    fn has_unsupported_artifacts(&self, _bytes: &[u8]) -> Result<bool, String> {
        Ok(false)
    }

    fn hydrate_formula_groups(
        &self,
        _state: &mut WorkbookState,
        _metadata: &mut Self::Metadata,
    ) -> Result<(), String> {
        Ok(())
    }
}

pub trait WorkbookStorage {
    fn read(&self, path: &Path) -> Result<Vec<u8>, String> {
        self.read_limited(path, u64::MAX)
    }

    fn read_limited(&self, path: &Path, max_bytes: u64) -> Result<Vec<u8>, String>;

    fn open_batch(&self, path: &Path, max_bytes: u64) -> Result<BatchInput, String> {
        self.read_limited(path, max_bytes).map(BatchInput::Bytes)
    }

    fn write_atomic(&self, path: &Path, bytes: &[u8]) -> Result<(), String>;
}

pub struct OpenedWorkbook<M> {
    pub state: WorkbookState,
    pub metadata: M,
}

pub struct WorkbookService<C, S> {
    codec: C,
    storage: S,
}

impl<C, S> WorkbookService<C, S> {
    pub fn new(codec: C, storage: S) -> Self {
        Self { codec, storage }
    }

    pub fn create(
        named_styles: std::collections::HashMap<String, StyleData>,
        defaults: WorkbookDefaults,
    ) -> WorkbookState {
        WorkbookState::empty(named_styles, defaults)
    }

    pub fn add_worksheet(
        workbook: &mut WorkbookState,
        name: String,
    ) -> Result<usize, ApplicationError> {
        validate_worksheet_name(&name, &workbook.worksheets)?;
        let index = workbook.worksheets.len();
        workbook.worksheets.push(name);
        Ok(index)
    }

    pub fn worksheet(workbook: &WorkbookState, name: &str) -> Result<usize, ApplicationError> {
        worksheet_index(&workbook.worksheets, name).map_err(ApplicationError::from)
    }
}

impl<C, S: WorkbookStorage> WorkbookService<C, S> {
    pub fn read_path(&self, path: &Path) -> Result<Vec<u8>, ApplicationError> {
        self.storage.read(path).map_err(ApplicationError::External)
    }
}

impl<C: WorkbookCodec, S: WorkbookStorage> WorkbookService<C, S> {
    pub fn open_bytes(
        &self,
        bytes: &[u8],
    ) -> Result<OpenedWorkbook<C::Metadata>, ApplicationError> {
        self.codec
            .read(Cow::Borrowed(bytes))
            .map_err(ApplicationError::External)
    }

    pub fn open_path(&self, path: &Path) -> Result<OpenedWorkbook<C::Metadata>, ApplicationError> {
        self.codec
            .read(Cow::Owned(self.read_path(path)?))
            .map_err(ApplicationError::External)
    }

    pub fn to_bytes(
        &self,
        state: &WorkbookState,
        metadata: &C::Metadata,
    ) -> Result<Vec<u8>, ApplicationError> {
        self.codec.write(state, metadata)
    }

    pub fn save_path(
        &self,
        path: &Path,
        state: &WorkbookState,
        metadata: &C::Metadata,
    ) -> Result<(), ApplicationError> {
        let bytes = self.to_bytes(state, metadata)?;
        self.storage
            .write_atomic(path, &bytes)
            .map_err(ApplicationError::External)
    }
}

#[cfg(test)]
mod tests {
    use std::borrow::Cow;
    use std::cell::RefCell;
    use std::collections::HashMap;
    use std::path::{Path, PathBuf};

    use super::{
        ApplicationError, OpenedWorkbook, WorkbookCodec, WorkbookLoadLimits, WorkbookService,
        WorkbookStorage,
    };
    use ruxcel_domain::workbook::{WorkbookDefaults, WorkbookState};

    struct FakeCodec;

    impl WorkbookCodec for FakeCodec {
        type Metadata = bool;

        fn read(&self, bytes: Cow<'_, [u8]>) -> Result<OpenedWorkbook<Self::Metadata>, String> {
            let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
            state.worksheets = std::str::from_utf8(&bytes)
                .map_err(|error| error.to_string())?
                .split(',')
                .map(ToOwned::to_owned)
                .collect();
            Ok(OpenedWorkbook {
                state,
                metadata: matches!(bytes, Cow::Owned(_)),
            })
        }

        fn write(
            &self,
            state: &WorkbookState,
            _metadata: &Self::Metadata,
        ) -> Result<Vec<u8>, ApplicationError> {
            Ok(state.worksheets.join(",").into_bytes())
        }
    }

    #[derive(Default)]
    struct FakeStorage(RefCell<HashMap<PathBuf, Vec<u8>>>);

    impl WorkbookStorage for FakeStorage {
        fn read_limited(&self, path: &Path, max_bytes: u64) -> Result<Vec<u8>, String> {
            let files = self.0.borrow();
            let bytes = files
                .get(path)
                .ok_or_else(|| "missing workbook".to_owned())?;
            if bytes.len() as u64 > max_bytes {
                return Err("XLSX exceeds compressed size limit".to_owned());
            }
            Ok(bytes.clone())
        }

        fn write_atomic(&self, path: &Path, bytes: &[u8]) -> Result<(), String> {
            self.0.borrow_mut().insert(path.to_owned(), bytes.to_vec());
            Ok(())
        }
    }

    #[test]
    fn checked_path_rejects_oversize_input_before_decoding() {
        let storage = FakeStorage::default();
        let path = Path::new("source.xlsx");
        storage.write_atomic(path, &[0xff; 8]).unwrap();
        let service = WorkbookService::new(FakeCodec, storage);
        let limits = WorkbookLoadLimits {
            max_compressed_bytes: 4,
            max_uncompressed_bytes: 100,
            max_compression_ratio: 10,
            max_xml_depth: 16,
        };

        let error = service.open_checked_path(path, limits).err().unwrap();

        assert_eq!(error.to_string(), "XLSX exceeds compressed size limit");
    }

    #[test]
    fn checked_input_transfers_file_ownership_and_borrows_caller_bytes() {
        let storage = FakeStorage::default();
        let path = Path::new("source.xlsx");
        storage.write_atomic(path, b"Report").unwrap();
        let service = WorkbookService::new(FakeCodec, storage);
        let limits = WorkbookLoadLimits {
            max_compressed_bytes: 6,
            max_uncompressed_bytes: 100,
            max_compression_ratio: 10,
            max_xml_depth: 16,
        };

        let file = service.open_checked_path(path, limits).unwrap();
        let bytes = service.open_checked_bytes(b"Report", limits).unwrap();

        assert!(file.workbook.metadata);
        assert!(!bytes.workbook.metadata);
    }

    #[test]
    fn create_edit_open_and_save_use_ports() {
        let storage = FakeStorage::default();
        storage
            .write_atomic(Path::new("source.xlsx"), b"Report")
            .unwrap();
        let service = WorkbookService::new(FakeCodec, storage);

        let mut created = WorkbookService::<FakeCodec, FakeStorage>::create(
            Default::default(),
            WorkbookDefaults::default(),
        );
        WorkbookService::<FakeCodec, FakeStorage>::add_worksheet(&mut created, "Data".to_owned())
            .unwrap();
        assert_eq!(created.worksheets, ["Data"]);
        assert_eq!(
            WorkbookService::<FakeCodec, FakeStorage>::worksheet(&created, "Data").unwrap(),
            0
        );
        assert!(WorkbookService::<FakeCodec, FakeStorage>::worksheet(&created, "Missing").is_err());

        let mut opened = service.open_path(Path::new("source.xlsx")).unwrap();
        WorkbookService::<FakeCodec, FakeStorage>::add_worksheet(
            &mut opened.state,
            "Data".to_owned(),
        )
        .unwrap();
        service
            .save_path(Path::new("saved.xlsx"), &opened.state, &opened.metadata)
            .unwrap();
        assert_eq!(
            service
                .open_path(Path::new("saved.xlsx"))
                .unwrap()
                .state
                .worksheets,
            ["Report", "Data"]
        );
    }
}

#[derive(Clone, Copy)]
pub struct BatchScanConfig {
    pub start_row: usize,
    pub start_column: usize,
    pub end_column: usize,
    pub batch_size: usize,
    pub metadata: bool,
    pub limits: WorkbookLoadLimits,
}

pub enum BatchScanSource {
    Bytes(Vec<u8>),
    Path(PathBuf),
}

pub trait ReadSeek: std::io::Read + std::io::Seek {}
impl<R: std::io::Read + std::io::Seek> ReadSeek for R {}

pub enum BatchInput {
    Bytes(Vec<u8>),
    Stream {
        reader: Box<dyn ReadSeek>,
        length: u64,
    },
}

impl BatchInput {
    fn length(&self) -> u64 {
        match self {
            Self::Bytes(bytes) => bytes.len() as u64,
            Self::Stream { length, .. } => *length,
        }
    }
}

#[derive(Debug, PartialEq)]
pub enum BatchScanError {
    Io(String),
    Value(String),
}

impl From<String> for BatchScanError {
    fn from(message: String) -> Self {
        Self::Value(message)
    }
}

pub trait BatchReader: Send + 'static {
    type Batch: Send + 'static;

    fn scan(
        &self,
        input: BatchInput,
        sheet: &str,
        config: BatchScanConfig,
        closed: &AtomicBool,
        sender: &SyncSender<Result<Self::Batch, BatchScanError>>,
    ) -> Result<(), BatchScanError>;
}

pub struct BatchScan<T> {
    receiver: Option<Receiver<Result<T, BatchScanError>>>,
    closed: Arc<AtomicBool>,
    worker: Option<JoinHandle<()>>,
}

impl<T> BatchScan<T> {
    pub fn recv(&self) -> Result<Result<T, BatchScanError>, RecvError> {
        self.receiver.as_ref().ok_or(RecvError)?.recv()
    }

    pub fn close(&mut self) {
        self.closed.store(true, Ordering::Relaxed);
        self.receiver = None;
        if let Some(worker) = self.worker.take() {
            #[expect(
                clippy::let_underscore_must_use,
                reason = "close also runs in Drop and must not propagate a second panic"
            )]
            let _ = worker.join();
        }
    }
}

impl<T> Drop for BatchScan<T> {
    fn drop(&mut self) {
        self.close();
    }
}

fn send_batch_error<T>(
    sender: &SyncSender<Result<T, BatchScanError>>,
    closed: &AtomicBool,
    error: BatchScanError,
) {
    let mut value = Err(error);
    loop {
        if closed.load(Ordering::Relaxed) {
            return;
        }
        match sender.try_send(value) {
            Ok(()) | Err(TrySendError::Disconnected(_)) => return,
            Err(TrySendError::Full(item)) => {
                value = item;
                std::thread::sleep(Duration::from_millis(1));
            }
        }
    }
}

impl<C, S: WorkbookStorage + Send + 'static> WorkbookService<C, S> {
    pub fn start_batch_scan<R: BatchReader>(
        self,
        reader: R,
        source: BatchScanSource,
        sheet: String,
        config: BatchScanConfig,
    ) -> BatchScan<R::Batch> {
        let closed = Arc::new(AtomicBool::new(false));
        let worker_closed = Arc::clone(&closed);
        let (sender, receiver) = sync_channel(1);
        let storage = self.storage;
        let worker = std::thread::spawn(move || {
            let result = match source {
                BatchScanSource::Bytes(bytes) => Ok(BatchInput::Bytes(bytes)),
                BatchScanSource::Path(path) => {
                    storage.open_batch(&path, config.limits.max_compressed_bytes)
                }
            }
            .map_err(BatchScanError::Io)
            .and_then(|input| {
                if input.length() > config.limits.max_compressed_bytes {
                    return Err(BatchScanError::Io(
                        "XLSX exceeds compressed size limit".to_owned(),
                    ));
                }
                reader.scan(input, &sheet, config, &worker_closed, &sender)
            });
            if let Err(error) = result {
                send_batch_error(&sender, &worker_closed, error);
            }
        });
        BatchScan {
            receiver: Some(receiver),
            closed,
            worker: Some(worker),
        }
    }
}

#[cfg(test)]
mod batch_tests {
    use std::path::Path;
    use std::sync::atomic::AtomicBool;
    use std::sync::mpsc::{channel, RecvError, Sender, SyncSender};
    use std::time::Duration;

    use super::{
        BatchInput, BatchReader, BatchScanConfig, BatchScanError, BatchScanSource,
        WorkbookLoadLimits, WorkbookService, WorkbookStorage,
    };

    struct FakeStorage;

    impl WorkbookStorage for FakeStorage {
        fn read_limited(&self, path: &Path, max_bytes: u64) -> Result<Vec<u8>, String> {
            assert_eq!(max_bytes, 10);
            (path == Path::new("source.xlsx"))
                .then(|| b"from-path".to_vec())
                .ok_or_else(|| "missing workbook".to_owned())
        }

        fn write_atomic(&self, _path: &Path, _bytes: &[u8]) -> Result<(), String> {
            Ok(())
        }
    }

    struct FakeBatchReader {
        queued: Option<Sender<()>>,
    }

    impl BatchReader for FakeBatchReader {
        type Batch = String;

        fn scan(
            &self,
            input: BatchInput,
            _sheet: &str,
            _config: BatchScanConfig,
            _closed: &AtomicBool,
            sender: &SyncSender<Result<Self::Batch, BatchScanError>>,
        ) -> Result<(), BatchScanError> {
            let BatchInput::Bytes(bytes) = input else {
                panic!("unexpected stream from fake storage");
            };
            sender
                .send(
                    String::from_utf8(bytes)
                        .map_err(|error| BatchScanError::Value(error.to_string())),
                )
                .map_err(|error| error.to_string())?;
            if let Some(queued) = &self.queued {
                queued.send(()).unwrap();
            }
            Ok(())
        }
    }

    fn config() -> BatchScanConfig {
        BatchScanConfig {
            start_row: 1,
            start_column: 0,
            end_column: 0,
            batch_size: 1,
            metadata: false,
            limits: WorkbookLoadLimits {
                max_compressed_bytes: 10,
                max_uncompressed_bytes: 100,
                max_compression_ratio: 10,
                max_xml_depth: 10,
            },
        }
    }

    #[test]
    fn batch_scan_reads_bytes_and_paths_through_ports() {
        let bytes = WorkbookService::new((), FakeStorage).start_batch_scan(
            FakeBatchReader { queued: None },
            BatchScanSource::Bytes(b"from-bytes".to_vec()),
            "Data".to_owned(),
            config(),
        );
        assert_eq!(bytes.recv().unwrap().unwrap(), "from-bytes");

        let path = WorkbookService::new((), FakeStorage).start_batch_scan(
            FakeBatchReader { queued: None },
            BatchScanSource::Path("source.xlsx".into()),
            "Data".to_owned(),
            config(),
        );
        assert_eq!(path.recv().unwrap().unwrap(), "from-path");
    }

    #[test]
    fn closed_batch_scan_discards_queued_data_and_errors() {
        for bytes in [b"queued".to_vec(), vec![0xff]] {
            let (queued, ready) = channel();
            let mut scan = WorkbookService::new((), FakeStorage).start_batch_scan(
                FakeBatchReader {
                    queued: Some(queued),
                },
                BatchScanSource::Bytes(bytes),
                "Data".to_owned(),
                config(),
            );
            ready.recv_timeout(Duration::from_secs(5)).unwrap();

            scan.close();

            assert_eq!(scan.recv(), Err(RecvError));
        }
    }
}

#[derive(Clone, Copy)]
pub struct WorkbookLoadLimits {
    pub max_compressed_bytes: u64,
    pub max_uncompressed_bytes: u64,
    pub max_compression_ratio: u64,
    pub max_xml_depth: usize,
}

pub struct CheckedOpenedWorkbook<M> {
    pub workbook: OpenedWorkbook<M>,
    pub has_unsupported_artifacts: bool,
}

impl<C: WorkbookCodec, S: WorkbookStorage> WorkbookService<C, S> {
    pub fn open_checked_bytes(
        &self,
        bytes: &[u8],
        limits: WorkbookLoadLimits,
    ) -> Result<CheckedOpenedWorkbook<C::Metadata>, ApplicationError> {
        self.open_checked(Cow::Borrowed(bytes), limits)
    }

    fn open_checked(
        &self,
        bytes: Cow<'_, [u8]>,
        limits: WorkbookLoadLimits,
    ) -> Result<CheckedOpenedWorkbook<C::Metadata>, ApplicationError> {
        self.codec
            .validate_load_limits(&bytes, limits)
            .map_err(ApplicationError::External)?;
        let has_unsupported_artifacts = self
            .codec
            .has_unsupported_artifacts(&bytes)
            .map_err(ApplicationError::External)?;
        let workbook = self.codec.read(bytes).map_err(ApplicationError::External)?;
        Ok(CheckedOpenedWorkbook {
            workbook,
            has_unsupported_artifacts,
        })
    }

    pub fn open_checked_path(
        &self,
        path: &Path,
        limits: WorkbookLoadLimits,
    ) -> Result<CheckedOpenedWorkbook<C::Metadata>, ApplicationError> {
        let bytes = self
            .storage
            .read_limited(path, limits.max_compressed_bytes)
            .map_err(ApplicationError::External)?;
        self.open_checked(Cow::Owned(bytes), limits)
    }

    pub fn hydrate_formula_groups(
        &self,
        state: &mut WorkbookState,
        metadata: &mut C::Metadata,
    ) -> Result<(), ApplicationError> {
        self.codec
            .hydrate_formula_groups(state, metadata)
            .map_err(ApplicationError::External)
    }
}

impl<C: WorkbookCodec, S> WorkbookService<C, S> {
    pub fn validate_load_limits(
        &self,
        bytes: &[u8],
        limits: WorkbookLoadLimits,
    ) -> Result<(), ApplicationError> {
        self.codec
            .validate_load_limits(bytes, limits)
            .map_err(ApplicationError::External)
    }

    pub fn has_unsupported_artifacts(&self, bytes: &[u8]) -> Result<bool, ApplicationError> {
        self.codec
            .has_unsupported_artifacts(bytes)
            .map_err(ApplicationError::External)
    }
}
