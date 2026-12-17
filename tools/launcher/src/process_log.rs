use std::{
    fs::{self, File, OpenOptions},
    io::{self, Write},
    path::{Path, PathBuf},
    sync::{Arc, Mutex},
};
use time::{format_description::well_known::Rfc3339, OffsetDateTime};

const LIMIT: u64 = 1024 * 1024;

// stderr, stdout and launcher events share one rotation cursor. Failures must
// never prevent launching or cause the reader of a child pipe to stop.
#[derive(Clone)]
pub struct ProcessLog(Arc<Mutex<Segment>>);

struct Segment {
    path: PathBuf,
    file: Option<File>,
    size: u64,
}

fn open(path: &Path) -> io::Result<File> {
    let mut options = OpenOptions::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    options.create(true).append(true).open(path)
}

impl Segment {
    fn append(&mut self, mut bytes: &[u8]) -> io::Result<()> {
        while !bytes.is_empty() {
            if self.file.is_none() {
                break;
            }
            if self.size >= LIMIT {
                self.file.take();
                fs::rename(&self.path, self.path.with_extension("previous.log"))?;
                self.file = Some(open(&self.path)?);
                self.size = 0;
            }
            let n = bytes.len().min((LIMIT - self.size) as usize);
            self.file.as_mut().unwrap().write_all(&bytes[..n])?;
            self.size += n as u64;
            bytes = &bytes[n..];
        }
        Ok(())
    }
}

impl ProcessLog {
    pub fn new(root: &Path, name: &str) -> Self {
        let dir = root.join("ArcanumModern");
        let path = dir.join(name);
        let mut builder = fs::DirBuilder::new();
        #[cfg(unix)]
        {
            use std::os::unix::fs::DirBuilderExt;
            builder.mode(0o700);
        }
        let file = builder
            .recursive(true)
            .create(dir)
            .and_then(|_| open(&path))
            .ok();
        let size = file
            .as_ref()
            .and_then(|f| f.metadata().ok())
            .map_or(0, |m| m.len());
        Self(Arc::new(Mutex::new(Segment { path, file, size })))
    }
    pub fn event(&mut self, event: &str, detail: &str) {
        let now = OffsetDateTime::now_utc()
            .format(&Rfc3339)
            .unwrap_or_default();
        let _ = self.write_all(format!("\n{now} process_{event} {detail}\n").as_bytes());
    }
}

impl Write for ProcessLog {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        if let Ok(mut log) = self.0.lock() {
            if log.append(bytes).is_err() {
                log.file = None;
            }
        }
        Ok(bytes.len())
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn bounded_logs_and_failure() -> io::Result<()> {
        let data = vec![b'x'; LIMIT as usize * 3 + 17];
        for name in ["launcher-ui.log", "game-process.log", "launcher.log"] {
            let root = tempfile::tempdir()?;
            let mut log = ProcessLog::new(root.path(), name);
            assert_eq!(log.write(&data)?, data.len());
            log.event("exit", "code=0xffffffff");
            drop(log);
            let path = root.path().join("ArcanumModern").join(name);
            let current = fs::read_to_string(&path)?;
            assert!(current.contains("process_exit code=0xffffffff"));
            assert!(current.starts_with(&"x".repeat(17)));
            assert_eq!(
                fs::metadata(path.with_extension("previous.log"))?.len(),
                LIMIT
            );
            let blocked = tempfile::tempdir()?;
            fs::write(blocked.path().join("ArcanumModern"), b"blocked")?;
            assert_eq!(
                ProcessLog::new(blocked.path(), name).write(&data)?,
                data.len()
            );
        }
        Ok(())
    }
}
