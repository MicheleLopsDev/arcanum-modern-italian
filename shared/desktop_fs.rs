//! File creation policy for local desktop preferences, staging and backups.
use anyhow::{Context, Result};
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::Path;

pub fn private_dir_builder(recursive: bool) -> fs::DirBuilder {
    let mut builder = fs::DirBuilder::new();
    builder.recursive(recursive);
    #[cfg(unix)]
    {
        use std::os::unix::fs::DirBuilderExt;
        builder.mode(0o700);
    }
    builder
}

pub fn mkdir(path: &Path) -> Result<()> {
    private_dir_builder(true)
        .create(path)
        .with_context(|| path.display().to_string())
}

pub fn private_file(path: &Path, exclusive: bool) -> Result<File> {
    let mut options = OpenOptions::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    options
        .write(true)
        .create(true)
        .create_new(exclusive)
        .truncate(true)
        .open(path)
        .with_context(|| path.display().to_string())
}

pub fn write_private(path: &Path, bytes: impl AsRef<[u8]>) -> Result<()> {
    private_file(path, false)?.write_all(bytes.as_ref())?;
    Ok(())
}
