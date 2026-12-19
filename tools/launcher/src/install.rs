use crate::*;
use anyhow::Context;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashSet};
use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom};
use zip::ZipArchive;

pub const MANIFEST: &str = "ArcanumModern/manifest.json";
pub const TRANSACTION_DIR: &str = ".renaissance-update";
const PENDING: &str = ".renaissance-update-journal";
const MAX_FILES: usize = 25000;
const MARKER: &[u8] = b"Arcanum Renaissance download v1\n";

#[derive(Serialize, Deserialize, Default, Debug)]
#[serde(default)]
pub struct Manifest {
    pub version: String,
    launcher_format: u32,
    target: String,
    includes_game_data: bool,
    sha256: BTreeMap<String, String>,
}

// The release manifest supplies file names. Keep the same path boundaries for
// extraction, installation, cleanup and recovery of a local journal.
fn safe_install_path(name: &str) -> bool {
    if name.len() > 220
        || name.contains(['\\', ':', '$', '<', '>', '"', '|', '?', '*'])
        || name.chars().any(char::is_control)
    {
        return false;
    }
    for part in name.split('/') {
        if part.is_empty() || part.starts_with('.') || part.ends_with(['.', ' ']) {
            return false;
        }
        let upper = part.to_ascii_uppercase();
        let base = upper.split('.').next().unwrap().trim_end();
        if matches!(base, "CON" | "PRN" | "AUX" | "NUL")
            || (base.len() == 4 && (base.starts_with("COM") || base.starts_with("LPT")))
            || matches!(
                upper.as_str(),
                "SAVE"
                    | "PLAYERS"
                    | "SCREENSHOTS"
                    | "PORTRAITS"
                    | "BACKGROUNDS"
                    | "LOCAL-MAPS"
                    | "ACTIVE"
                    | "USER"
                    | "LANGUAGE-PACKS"
                    | "SAVE-BACKUPS"
                    | "LAUNCHER-RELEASE.JSON"
                    | "LAUNCHER-HISTORY.JSON"
            )
        {
            return false;
        }
    }
    let lower = name.to_ascii_lowercase();
    if matches!(
        lower.rsplit('.').next(),
        Some("ini" | "cfg" | "tfai" | "tfaf" | "gsi" | "sav" | "dat" | "log" | "tmp")
    ) {
        return false;
    }
    if name.starts_with("modern-ui/") {
        let path = &lower["modern-ui/".len()..];
        return !["uap-", "hd-", "tutorial/", "background-", "notebook-"]
            .iter()
            .any(|prefix| path.starts_with(prefix))
            && !matches!(path, "save-directory.txt" | "launcher.json");
    }
    if lower == "arcanummodern/world-updates/index.mes" {
        return false;
    }
    if name.contains('/') {
        return name.starts_with("ArcanumModern/")
            || name.starts_with("Arcanum Modern.app/Contents/");
    }
    // Shared game root. Only product entry points and versioned FFmpeg DLLs live here.
    matches!(name, GAME | LAUNCHER | PLAY)
        || (cfg!(windows)
            && lower
                .strip_suffix(".dll")
                .and_then(|s| s.rsplit_once('-'))
                .is_some_and(|(lib, version)| {
                    lib.starts_with("av")
                        && lib.bytes().all(|c| c.is_ascii_lowercase())
                        && !version.is_empty()
                        && version.bytes().all(|c| c.is_ascii_digit())
                }))
}

pub fn file_hash(path: &Path) -> Result<String> {
    let mut hash = Sha256::new();
    io::copy(&mut File::open(path)?, &mut hash)?;
    Ok(hex::encode(hash.finalize()))
}

fn metadata(path: &Path) -> Result<Option<fs::Metadata>> {
    match path.symlink_metadata() {
        Ok(meta) => {
            #[cfg(windows)]
            {
                use std::os::windows::fs::MetadataExt;
                ensure!(
                    meta.file_attributes() & 0x400 == 0,
                    "reparse point: {}",
                    path.display()
                );
            }
            ensure!(
                meta.is_file() || meta.is_dir(),
                "linked or special path: {}",
                path.display()
            );
            Ok(Some(meta))
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.into()),
    }
}

fn directory(path: &Path) -> Result<bool> {
    let Some(meta) = metadata(path)? else {
        return Ok(false);
    };
    ensure!(meta.is_dir(), "invalid directory: {}", path.display());
    Ok(true)
}

fn safe_path(root: &Path, name: &str) -> Result<PathBuf> {
    ensure!(safe_install_path(name), "protected path: {name}");
    directory(root)?;
    let mut current = root.to_owned();
    for part in name.split('/') {
        current.push(part);
        metadata(&current)?;
    }
    Ok(current)
}

pub fn read_manifest(root: &Path) -> Result<Manifest> {
    Ok(serde_json::from_slice(&fs::read(safe_path(
        root, MANIFEST,
    )?)?)?)
}

// zip stores entries by name. Check the original count before trusting that
// index, so two identical names cannot collapse into one validated file.
// Our packages fit the ordinary (non-ZIP64) size and file count fields.
pub fn open_zip<R: Read + Seek>(mut reader: R, max_files: usize) -> Result<ZipArchive<R>> {
    let size = reader.seek(SeekFrom::End(0))?;
    reader.seek(SeekFrom::Start(size.saturating_sub(65535 + 22)))?;
    let mut tail = Vec::new();
    reader.read_to_end(&mut tail)?;
    let pos = tail
        .windows(4)
        .rposition(|b| b == b"PK\x05\x06")
        .context("missing ZIP directory")?;
    let end = &tail[pos..];
    ensure!(
        end.len() >= 22 && end.len() == 22 + u16::from_le_bytes([end[20], end[21]]) as usize,
        "invalid ZIP trailer"
    );
    let count = u16::from_le_bytes([end[10], end[11]]) as usize;
    ensure!(
        end[4..8] == [0; 4] && end[8..10] == end[10..12] && count <= max_files,
        "invalid ZIP file count"
    );
    reader.rewind()?;
    let zip = ZipArchive::new(reader)?;
    ensure!(zip.len() == count, "duplicate ZIP entry");
    Ok(zip)
}

fn unpack(
    archive: &Path,
    destination: &Path,
    tag: &str,
    manifest_sha256: &str,
) -> Result<Manifest> {
    let mut zip = open_zip(File::open(archive)?, MAX_FILES)?;
    let mut names = HashSet::new();
    let mut total = 0;
    for i in 0..zip.len() {
        let f = zip.by_index_raw(i)?;
        let name = f.name();
        ensure!(
            safe_install_path(name)
                && names.insert(name.to_lowercase())
                && !f.is_dir()
                && matches!(f.unix_mode().unwrap_or(0) & 0o170000, 0 | 0o100000),
            "unsafe or duplicate ZIP entry: {name}"
        );
        ensure!(f.size() <= 2 << 30, "file too large");
        total += f.size();
        ensure!(total <= 8 << 30, "unpacked size limit");
    }
    let raw = {
        let f = zip.by_name(MANIFEST)?;
        ensure!(f.size() <= 4 << 20, "manifest too large");
        let mut buf = Vec::new();
        f.take((4 << 20) + 1).read_to_end(&mut buf)?;
        ensure!(buf.len() <= 4 << 20, "manifest too large");
        buf
    };
    ensure!(
        hex::encode(Sha256::digest(&raw)) == manifest_sha256,
        "manifest checksum mismatch"
    );
    let m: Manifest = serde_json::from_slice(&raw)?;
    ensure!(
        m.launcher_format == 1
            && m.target == TARGET
            && !m.includes_game_data
            && version(&m.version).is_some()
            && version(&m.version) == version(tag)
            && m.sha256.len() + 1 == zip.len(),
        "incompatible manifest"
    );
    for name in [GAME, LAUNCHER, PLAY] {
        ensure!(m.sha256.contains_key(name), "missing {name}");
    }
    for (name, digest) in &m.sha256 {
        ensure!(
            name != MANIFEST
                && zip.index_for_name(name).is_some()
                && digest.len() == 64
                && hex::decode(digest).is_ok(),
            "invalid manifest entry: {name}"
        );
    }
    for i in 0..zip.len() {
        let mut f = zip.by_index(i)?;
        let target = safe_path(destination, f.name())?;
        fs::create_dir_all(target.parent().unwrap())?;
        let mut out = File::create_new(target)?;
        let size = f.size();
        let mut hash = Sha256::new();
        let mut buf = [0; 65536];
        let mut written = 0;
        loop {
            let n = f.read(&mut buf)?;
            if n == 0 {
                break;
            }
            written += n as u64;
            ensure!(written <= size, "invalid expanded size");
            out.write_all(&buf[..n])?;
            hash.update(&buf[..n]);
        }
        ensure!(
            written == size
                && (f.name() == MANIFEST
                    || hex::encode(hash.finalize()).eq_ignore_ascii_case(&m.sha256[f.name()])),
            "file checksum mismatch: {}",
            f.name()
        );
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = if f.unix_mode().unwrap_or(0) & 0o111 != 0 {
                0o755
            } else {
                0o644
            };
            out.set_permissions(fs::Permissions::from_mode(mode))?;
        }
        out.sync_all()?;
    }
    Ok(m)
}

// These PascalCase keys and file names are also read by the Go launcher.
#[derive(Serialize, Deserialize)]
#[serde(rename_all = "PascalCase")]
struct Change {
    name: String,
    original: bool,
    remove: bool,
}
#[derive(Serialize, Deserialize)]
#[serde(rename_all = "PascalCase")]
struct Journal {
    format: u32,
    changes: Option<Vec<Change>>,
}

fn write_json(path: &Path, value: &impl Serialize) -> Result<()> {
    let mut file = private_file(path, true)?;
    file.write_all(&serde_json::to_vec(value)?)?;
    Ok(file.sync_all()?)
}

pub fn recover_install(root: &Path) -> Result<()> {
    let dir = root.join(TRANSACTION_DIR);
    if !directory(&dir)? {
        return Ok(());
    }
    let path = dir.join("journal.json");
    if metadata(&path)?.is_none() && metadata(&root.join(PENDING))?.is_some() {
        fs::rename(root.join(PENDING), &path)?;
    }
    let journal: Journal =
        serde_json::from_slice(&fs::read(path).context("update recovery requires journal")?)?;
    let changes = journal.changes.unwrap_or_default();
    ensure!(
        journal.format == 1 && changes.len() <= MAX_FILES,
        "invalid update journal"
    );
    let mut seen = HashSet::new();
    for c in &changes {
        ensure!(
            safe_install_path(&c.name) && seen.insert(c.name.to_lowercase()),
            "invalid journal path"
        );
    }
    let committed = metadata(&dir.join("committed"))?.is_some();
    if !committed {
        for c in changes.iter().rev() {
            let target = safe_path(root, &c.name)?;
            let backup = safe_path(&dir.join("backup"), &c.name)?;
            if backup.try_exists()? {
                if let (Ok(a), Ok(b)) = (file_hash(&backup), file_hash(&target)) {
                    if a == b {
                        continue;
                    }
                }
                fs::create_dir_all(target.parent().unwrap())?;
                fs::rename(backup, target)?;
            } else if !c.original && !c.remove && target.try_exists()? {
                fs::remove_file(target)?;
            }
        }
    }
    let result = fs::remove_dir_all(dir);
    if !committed {
        result?;
    }
    Ok(())
}

fn install(root: &Path, payload: &Path, next: &Manifest) -> Result<()> {
    install_with_step(root, payload, next, |_| Ok(()))
}
fn install_with_step(
    root: &Path,
    payload: &Path,
    next: &Manifest,
    step: impl Fn(usize) -> Result<()>,
) -> Result<()> {
    recover_install(root)?;
    let old = read_manifest(root).context("installed manifest")?;
    let mut changes = Vec::new();
    for name in next.sha256.keys().map(String::as_str).chain([MANIFEST]) {
        let target = safe_path(root, name)?;
        let original = target.try_exists()?;
        if original {
            ensure!(target.is_file(), "destination is not a file: {name}");
            if name != MANIFEST && !old.sha256.contains_key(name) {
                ensure!(
                    file_hash(&target)?.eq_ignore_ascii_case(&next.sha256[name]),
                    "unmanaged file would be replaced: {name}"
                );
                continue;
            }
        }
        changes.push(Change {
            name: name.into(),
            original,
            remove: false,
        });
    }
    for (name, digest) in &old.sha256 {
        if next.sha256.contains_key(name) || name == MANIFEST || !safe_install_path(name) {
            continue;
        }
        if file_hash(&safe_path(root, name)?).is_ok_and(|hash| hash.eq_ignore_ascii_case(digest)) {
            changes.push(Change {
                name: name.clone(),
                original: true,
                remove: true,
            });
        }
    }
    let mut seen = HashSet::new();
    ensure!(
        changes.len() <= MAX_FILES && changes.iter().all(|c| seen.insert(c.name.to_lowercase())),
        "unsafe update journal"
    );
    let dir = root.join(TRANSACTION_DIR);
    let pending = root.join(PENDING);
    if metadata(&pending)?.is_some() {
        fs::remove_file(&pending)?;
    }
    let journal = Journal {
        format: 1,
        changes: Some(changes),
    };
    write_json(&pending, &journal)?;
    desktop_fs::private_dir_builder(false).create(&dir)?;
    fs::rename(pending, dir.join("journal.json"))?;
    let apply = || -> Result<()> {
        for (i, c) in journal.changes.as_ref().unwrap().iter().enumerate() {
            step(i)?;
            let target = safe_path(root, &c.name)?;
            if c.original {
                let backup = safe_path(&dir.join("backup"), &c.name)?;
                let parent = backup.parent().unwrap();
                fs::create_dir_all(parent)?;
                // Publish only complete backups. Keep the launcher in place right
                // until rename, even when replacing the launcher itself.
                let mut tmp = tempfile::NamedTempFile::new_in(parent)?;
                let mut source = File::open(&target)?;
                io::copy(&mut source, &mut tmp)?;
                tmp.as_file()
                    .set_permissions(source.metadata()?.permissions())?;
                tmp.as_file().sync_all()?;
                tmp.persist(backup)?;
            }
            if c.remove {
                fs::remove_file(target)?;
            } else {
                fs::create_dir_all(target.parent().unwrap())?;
                fs::rename(safe_path(payload, &c.name)?, target)?;
            }
        }
        write_json(&dir.join("committed"), &true)
    };
    if let Err(e) = apply() {
        recover_install(root).with_context(|| format!("rollback after {e}"))?;
        return Err(e);
    }
    let _ = recover_install(root);
    Ok(())
}

fn workspace(root: &Path) -> Result<tempfile::TempDir> {
    let dir = root.join(".renaissance-download");
    if directory(&dir)? {
        ensure!(
            metadata(&dir.join("owner"))?.is_some() && fs::read(dir.join("owner"))? == MARKER,
            "unrecognized staging directory"
        );
        fs::remove_dir_all(&dir)?;
    }
    let mut builder = tempfile::Builder::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        builder.permissions(fs::Permissions::from_mode(0o700));
    }
    let work = builder
        .prefix(".renaissance-download")
        .rand_bytes(0)
        .tempdir_in(root)?;
    write_private(&work.path().join("owner"), MARKER)?;
    Ok(work)
}

impl App {
    pub fn install_release(&self, release: &Release) -> Result<()> {
        if game_running(&self.root) {
            self.set_phase(Phase::GameRunning);
            return Ok(());
        }
        let work = workspace(&self.root)?;
        self.set_phase(Phase::Downloading);
        let archive = work.path().join("update.zip");
        let started = Instant::now();
        let digest = self.download(release, &archive)?;
        self.log(format!(
            "verified download target={TARGET} elapsed_ms={}",
            started.elapsed().as_millis()
        ));
        ensure!(!self.cancelled(), "skipped");
        self.set_phase(Phase::Verifying);
        let payload = work.path().join("payload");
        let m = unpack(&archive, &payload, &release.tag_name, &digest)?;
        self.log(format!(
            "verified manifest version={} files={} elapsed_ms={}",
            m.version,
            m.sha256.len(),
            started.elapsed().as_millis()
        ));
        ensure!(!self.cancelled(), "skipped");
        if game_running(&self.root) {
            self.set_phase(Phase::GameRunning);
            return Ok(());
        }
        self.set_phase(Phase::Installing);
        let started = Instant::now();
        install(&self.root, &payload, &m)?;
        self.log(format!(
            "restart pending version={} install_ms={}",
            m.version,
            started.elapsed().as_millis()
        ));
        self.set(|v| {
            v.installed = m.version;
            v.percent = 100;
            v.phase = Phase::RestartPending;
        });
        Ok(())
    }
}

#[cfg(test)]
#[path = "install_tests.rs"]
mod tests;
