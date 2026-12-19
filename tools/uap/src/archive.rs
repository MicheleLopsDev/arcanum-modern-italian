//! Arcanum DAT archives use a trailing index and offsets relative to the
//! beginning of the data, which may follow an executable or another prefix.
use anyhow::{bail, ensure, Context, Result};
use flate2::{read::ZlibDecoder, write::ZlibEncoder, Compression};
use renaissance_desktop::desktop_fs::write_private;
use std::collections::{BTreeMap, HashMap};
use std::fs::{self, File};
use std::io::{self, BufReader, Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};

struct Entry {
    compressed: bool,
    size: u32,
    stored: u32,
    offset: u64,
}

pub struct Archive {
    path: PathBuf,
    entries: HashMap<String, Entry>,
}

pub fn canonical(name: &str) -> String {
    name.replace('\\', "/").to_lowercase()
}

fn word(input: &mut impl Read) -> io::Result<u32> {
    let mut buffer = [0; 4];
    input.read_exact(&mut buffer)?;
    Ok(u32::from_le_bytes(buffer))
}

impl Archive {
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let path = path.as_ref();
        let mut file = File::open(path).with_context(|| path.display().to_string())?;
        let length = file.metadata()?.len();
        ensure!(length >= 12, "invalid DAT: {}", path.display());
        file.seek(SeekFrom::End(-4))?;
        let offset = u64::from(word(&mut file)?);
        ensure!(
            (8..=length - 4).contains(&offset),
            "invalid DAT index: {}",
            path.display()
        );
        file.seek(SeekFrom::Start(length - 4 - offset))?;
        let mut index = BufReader::new(file.take(offset));
        let size = u64::from(word(&mut index)?);
        let count = word(&mut index)?;
        ensure!(
            size + offset <= length && count <= 1_000_000,
            "invalid DAT table: {}",
            path.display()
        );
        let base = length - size - offset;
        let mut entries = HashMap::new();
        let mut name = [0; 4096];
        for _ in 0..count {
            let n = word(&mut index)? as usize;
            ensure!(
                (1..=name.len()).contains(&n),
                "invalid DAT entry: {}",
                path.display()
            );
            index.read_exact(&mut name[..n])?;
            let _reserved = word(&mut index)?;
            let flags = word(&mut index)?;
            let size = word(&mut index)?;
            let packed = word(&mut index)?;
            let offset = base + u64::from(word(&mut index)?);
            if flags & (0x400 | 0x800) != 0 {
                continue;
            }
            let name = canonical(String::from_utf8_lossy(&name[..n]).trim_end_matches('\0'));
            let compressed = flags & 2 != 0;
            let stored = if compressed { packed } else { size };
            ensure!(
                offset + u64::from(stored) <= length
                    && size <= 256 * 1024 * 1024
                    && offset <= u32::MAX.into(),
                "invalid DAT extent: {name}"
            );
            entries.insert(
                name,
                Entry {
                    compressed,
                    size,
                    stored,
                    offset,
                },
            );
        }
        Ok(Self {
            path: path.to_owned(),
            entries,
        })
    }

    pub fn names(&self) -> impl Iterator<Item = &str> {
        self.entries.keys().map(String::as_str)
    }

    pub fn contains(&self, name: &str) -> bool {
        self.entries.contains_key(&canonical(name))
    }

    pub fn read(&self, name: &str) -> Result<Vec<u8>> {
        let e = self
            .entries
            .get(&canonical(name))
            .with_context(|| format!("missing DAT resource: {name}"))?;
        let mut file = File::open(&self.path)?;
        file.seek(SeekFrom::Start(e.offset))?;
        let mut stored = file.take(e.stored.into());
        let mut raw = Vec::new();
        if e.compressed {
            ZlibDecoder::new(stored)
                .take(u64::from(e.size) + 1)
                .read_to_end(&mut raw)?;
        } else {
            stored.read_to_end(&mut raw)?;
        }
        ensure!(raw.len() == e.size as usize, "DAT length mismatch: {name}");
        Ok(raw)
    }
}

pub fn write_dat(path: &Path, files: &BTreeMap<String, Vec<u8>>) -> Result<()> {
    let mut body = Vec::new();
    let mut index = Vec::new();
    let mut name_bytes = 0u32;
    for (name, data) in files {
        let offset = body.len();
        let mut z = ZlibEncoder::new(&mut body, Compression::default());
        z.write_all(data)?;
        z.finish()?;
        let name = name.replace('/', "\\") + "\0";
        let length = u32::try_from(name.len())?;
        name_bytes = name_bytes
            .checked_add(length)
            .context("DAT names too long")?;
        index.extend(length.to_le_bytes());
        index.extend(name.as_bytes());
        for value in [0, 2, data.len(), body.len() - offset, offset] {
            index.extend(u32::try_from(value)?.to_le_bytes());
        }
    }
    body.extend(u32::try_from(body.len() + 4)?.to_le_bytes());
    body.extend(u32::try_from(files.len())?.to_le_bytes());
    body.extend(&index);
    body.extend(b" TAD");
    body.extend(name_bytes.to_le_bytes());
    body.extend(u32::try_from(index.len() + 16)?.to_le_bytes());
    write_private(path, body)
}

pub fn game_dat(name: &str) -> bool {
    name.starts_with("arcanum") && name.ends_with(".dat")
}

pub fn archive_set(root: &Path) -> Result<Vec<Archive>> {
    let mut paths = Vec::new();
    for entry in fs::read_dir(root)? {
        let entry = entry?;
        let name = entry.file_name().to_string_lossy().to_lowercase();
        if !entry.file_type()?.is_dir() && game_dat(&name) {
            paths.push((name, entry.path()));
        }
    }
    paths.sort();
    paths.into_iter().map(|(_, p)| Archive::open(p)).collect()
}

pub fn read_resource(repos: &[Archive], name: &str) -> Result<Vec<u8>> {
    for repo in repos.iter().rev() {
        if repo.contains(name) {
            return repo.read(name);
        }
    }
    bail!("missing original French resource: {name}")
}

// Different distributions split files across Modules/ and modules/. Resolve
// the full path before rejecting genuinely ambiguous matches.
pub fn find_cases(root: &Path, relative: &str) -> Result<Vec<PathBuf>> {
    let name = canonical(relative);
    let mut parts = name.split('/').peekable();
    let mut candidates = vec![root.to_owned()];
    while let Some(part) = parts.next() {
        ensure!(!matches!(part, "" | "." | ".."), "invalid relative path");
        let mut matches = Vec::new();
        for current in candidates {
            let entries = match fs::read_dir(&current) {
                Err(e) if e.kind() == io::ErrorKind::NotFound => continue,
                other => other?,
            };
            for entry in entries {
                let entry = entry?;
                if entry.file_name().to_string_lossy().to_lowercase() == part
                    && (parts.peek().is_none() || fs::metadata(entry.path())?.is_dir())
                {
                    matches.push(entry.path());
                }
            }
        }
        candidates = matches;
    }
    candidates.sort();
    Ok(candidates)
}

pub fn optional_case(root: &Path, name: &str) -> Result<Option<PathBuf>> {
    let mut paths = find_cases(root, name)?;
    ensure!(paths.len() <= 1, "ambiguous file case: {name}");
    Ok(paths.pop())
}

pub fn find_case(root: &Path, name: &str) -> Result<PathBuf> {
    optional_case(root, name)?.context("file does not exist")
}
