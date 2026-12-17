use anyhow::{ensure, Context, Result};
use renaissance_desktop::desktop_fs::{mkdir, private_file};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use time::{format_description::well_known::Rfc3339, macros::format_description, OffsetDateTime};
use zip::{write::SimpleFileOptions, ZipArchive, ZipWriter};

#[derive(Debug, PartialEq, Eq, Deserialize, Serialize)]
pub struct Fingerprint {
    pub size: u64,
    pub sha256: String,
}

pub type Files = BTreeMap<String, Fingerprint>;

impl Fingerprint {
    pub fn from_reader(reader: impl Read) -> Result<Self> {
        Self::copy_hashed(reader, io::sink())
    }

    fn copy_hashed(mut reader: impl Read, mut output: impl Write) -> Result<Self> {
        // A probe hashes about a gigabyte of archives. Batch the reads on
        // slower mounts, and fingerprint the exact bytes copied into backups.
        let mut buffer = vec![0; 256 * 1024];
        let mut hash = Sha256::new();
        let mut size = 0;
        loop {
            let count = match reader.read(&mut buffer) {
                Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
                result => result?,
            };
            if count == 0 {
                break;
            }
            output.write_all(&buffer[..count])?;
            hash.update(&buffer[..count]);
            size += count as u64;
        }
        Ok(Self {
            size,
            sha256: hex::encode(hash.finalize()),
        })
    }

    pub fn of(path: &Path) -> Result<Self> {
        Self::from_reader(File::open(path).with_context(|| path.display().to_string())?)
    }

    pub fn verify(&self, path: &Path) -> Result<()> {
        let meta = fs::metadata(path).with_context(|| path.display().to_string())?;
        ensure!(
            meta.is_file() && meta.len() == self.size,
            "unexpected file size: {}",
            path.display()
        );
        ensure!(
            self == &Self::of(path)?,
            "unexpected checksum: {}",
            path.display()
        );
        Ok(())
    }

    pub fn copy_verified(&self, source: &Path, target: &Path) -> Result<()> {
        self.verify(source)?;
        mkdir(target.parent().context("missing target parent")?)?;
        let mut output = private_file(target, true)?;
        io::copy(&mut File::open(source)?, &mut output)?;
        output.sync_all()?;
        drop(output);
        self.verify(target)
    }
}

fn collect(root: &Path, path: &Path, files: &mut Vec<String>) -> Result<()> {
    let kind = fs::symlink_metadata(path)?.file_type();
    ensure!(
        !kind.is_symlink(),
        "cannot back up linked saves: {}",
        path.display()
    );
    if kind.is_dir() {
        for entry in fs::read_dir(path)? {
            collect(root, &entry?.path(), files)?;
        }
    } else {
        ensure!(kind.is_file(), "unsupported save entry: {}", path.display());
        let rel = path
            .strip_prefix(root)?
            .to_str()
            .context("invalid save filename")?;
        files.push(rel.replace(std::path::MAIN_SEPARATOR, "/"));
    }
    Ok(())
}

fn save_files(game: &Path) -> Result<Vec<String>> {
    let mut files = vec![];
    for entry in fs::read_dir(game)? {
        let entry = entry?;
        match entry.file_name().to_string_lossy().to_lowercase().as_str() {
            "save" | "saves" => collect(game, &entry.path(), &mut files)?,
            "modules" => {
                for module in fs::read_dir(entry.path())? {
                    let module = module?;
                    let kind = module.file_type()?;
                    ensure!(
                        !kind.is_symlink(),
                        "cannot verify saves in linked module: {}",
                        module.file_name().to_string_lossy()
                    );
                    if kind.is_dir() {
                        for child in fs::read_dir(module.path())? {
                            let child = child?;
                            if child.file_name().eq_ignore_ascii_case("save") {
                                collect(game, &child.path(), &mut files)?;
                            }
                        }
                    }
                }
            }
            _ => (),
        }
    }
    files.sort();
    Ok(files)
}

pub const RESTORE: &str =
    "Close Arcanum before restoring. Preserve any newer saves separately. Disable the UAP \
    overlay by renaming modern-ui/uap-fr/active (French) or modern-ui/uap-en/active \
    (English) to a different name, then copy the saved files back to their matching \
    paths under the game folder. Keep this ZIP intact.\n\nFermez Arcanum avant la \
    restauration. Conservez les nouvelles sauvegardes a part. Desactivez la couche UAP \
    en renommant modern-ui/uap-fr/active (francais) ou modern-ui/uap-en/active \
    (anglais), puis replacez les fichiers sauvegardes aux memes chemins dans le dossier \
    du jeu. Conservez ce ZIP intact.\n\nCierra Arcanum y conserva las partidas recientes \
    aparte. Cambia el nombre de modern-ui/uap-en/active para desactivar el UAP y la \
    traducción. Restaura los archivos en sus rutas originales sin modificar este ZIP.\n";

#[derive(Serialize)]
struct Manifest {
    created: String,
    files: Files,
}

fn write_backup(
    game: &Path,
    files: &[String],
    partial: &Path,
    instructions: &str,
) -> Result<Manifest> {
    let mut manifest = Manifest {
        created: OffsetDateTime::now_utc()
            .replace_nanosecond(0)?
            .format(&Rfc3339)?,
        files: Files::new(),
    };
    let mut zip = ZipWriter::new(private_file(partial, true)?);
    let options = SimpleFileOptions::default().compression_method(zip::CompressionMethod::Deflated);
    for name in files {
        let input = File::open(game.join(name))?;
        zip.start_file(
            name,
            options.large_file(input.metadata()?.len() >= u32::MAX as u64),
        )?;
        manifest
            .files
            .insert(name.clone(), Fingerprint::copy_hashed(input, &mut zip)?);
    }
    zip.start_file("backup-manifest.json", options)?;
    serde_json::to_writer_pretty(&mut zip, &manifest)?;
    zip.start_file("RESTORE.txt", options)?;
    zip.write_all(instructions.as_bytes())?;
    zip.finish()?.sync_all()?;
    Ok(manifest)
}

pub fn backup_saves(game: &Path, instructions: &str) -> Result<PathBuf> {
    let files = save_files(game)?;
    let base = game.join("save-backups");
    mkdir(&base)?;
    let prefix = OffsetDateTime::now_utc().format(format_description!(
        "before-uap-[year][month][day]T[hour][minute][second]Z-"
    ))?;
    let dir = tempfile::Builder::new().prefix(&prefix).tempdir_in(base)?;
    let partial = dir.path().join("saves.zip.partial");
    let manifest = write_backup(game, &files, &partial, instructions)
        .context("save backup failed; original saves are unchanged")?;
    let mut zip = ZipArchive::new(File::open(&partial)?)?;
    for (name, expected) in &manifest.files {
        ensure!(
            &Fingerprint::from_reader(zip.by_name(name)?)? == expected,
            "backup verification failed: {name}"
        );
        ensure!(
            &Fingerprint::of(&game.join(name))? == expected,
            "save changed during backup: {name}"
        );
    }
    drop(zip);
    ensure!(
        files == save_files(game)?,
        "save list changed during backup"
    );
    fs::rename(partial, dir.path().join("saves.zip"))?;
    Ok(dir.keep().join("saves.zip"))
}
