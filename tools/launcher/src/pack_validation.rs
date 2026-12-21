use super::*;
use anyhow::{bail, ensure};
use regex::Regex;
use serde::de::{DeserializeOwned, Error, MapAccess, Visitor};
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::{Map, Value};
use std::collections::HashSet;
use std::io::{Cursor, Read};
use std::sync::LazyLock;

const TEXT_LIMIT: u64 = 64 << 20;
const SPEECH_LIMIT: u64 = 256 << 20;
pub(super) const PACK_LIMIT: u64 = TEXT_LIMIT + SPEECH_LIMIT;
const MEMBER_LIMIT: u64 = 8 << 20;
const MAX_MEMBERS: usize = 4096;

#[derive(Clone, Debug, PartialEq, Deserialize, Serialize)]
pub(super) struct Meta {
    format: u32,
    pub locale: String,
    pub name: String,
    author: String,
    license: String,
    pub version: String,
    pub minimum: String,
    pub maximum: String,
    pub editions: Vec<String>,
    #[serde(default)]
    pub uap: String,
    #[serde(default)]
    pub hotfix: String,
    #[serde(default)]
    modules: Vec<String>,
    pub encoding: String,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Pack {
    #[serde(flatten)]
    pub meta: Meta,
    pub files: HashMap<String, String>,
}

#[derive(Clone, Debug, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Release {
    #[serde(flatten)]
    pub meta: Meta,
    pub repo: String,
    pub asset: String,
    pub sha256: String,
}

#[derive(Clone, Debug, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Catalogue {
    pub format: u32,
    pub revision: i64,
    pub packs: Vec<Release>,
}

// Older launchers accept both Go field names and lower-case JSON keys.
// Normalize metadata at the boundary, preserving the original file names.
// A map collected by serde_json alone would silently coalesce duplicate keys.
struct Object<const FILES: bool>(Value);

impl<'de, const FILES: bool> Deserialize<'de> for Object<FILES> {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct Fields<const FILES: bool>;
        impl<'de, const FILES: bool> Visitor<'de> for Fields<FILES> {
            type Value = Object<FILES>;
            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("a pack object")
            }
            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<Self::Value, A::Error> {
                let mut keys = HashSet::new();
                let mut fields = Map::new();
                while let Some(name) = map.next_key::<String>()? {
                    let lower = name.to_lowercase();
                    if !keys.insert(lower.clone()) {
                        return Err(A::Error::custom(format!("duplicate JSON key {lower}")));
                    }
                    let value = match (FILES, lower.as_str()) {
                        (false, "packs") => Value::Array(
                            map.next_value::<Vec<Object<false>>>()?
                                .into_iter()
                                .map(|p| p.0)
                                .collect(),
                        ),
                        (false, "files") => map.next_value::<Object<true>>()?.0,
                        _ => map.next_value::<Value>()?,
                    };
                    fields.insert(if FILES { name } else { lower }, value);
                }
                Ok(Object(Value::Object(fields)))
            }
        }
        d.deserialize_map(Fields::<FILES>)
    }
}

fn parse<T: DeserializeOwned>(data: &[u8]) -> Result<T> {
    let obj = serde_json::from_slice::<Object<false>>(data)?;
    Ok(serde_json::from_value(obj.0)?)
}

static RESERVED: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)").unwrap());

pub(super) fn valid_locale(locale: &str) -> bool {
    static LOCALE: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"^[a-z]{2,3}(-[a-z]{2,8})*$").unwrap());
    locale.len() <= 15
        && !matches!(locale, "off" | "auto")
        && LOCALE.is_match(locale)
        && !RESERVED.is_match(locale)
}

pub(super) fn valid_version(s: &str) -> bool {
    !s.starts_with('v') && version(s).is_some()
}

impl Meta {
    fn validate(&self) -> Result<()> {
        ensure!(
            self.format == 1
                && valid_locale(&self.locale)
                && self.name.len() <= 100
                && [&self.name, &self.author, &self.license]
                    .iter()
                    .all(|s| !s.is_empty() && !s.contains(['\n', '\r', '\t', '\0']))
                && valid_version(&self.version)
                && valid_version(&self.minimum)
                && valid_version(&self.maximum)
                && !newer(&self.maximum, &self.minimum)
                && (1..=2).contains(&self.editions.len())
                && self.modules.len() <= 1
                && matches!(
                    self.encoding.as_str(),
                    "windows-1252" | "windows-1251" | "utf-8"
                )
                && (self.uap.is_empty() || valid_version(&self.uap))
                && (self.hotfix.is_empty() || valid_version(&self.hotfix)),
            "invalid language manifest"
        );
        ensure!(
            self.editions
                .iter()
                .all(|x| matches!(x.as_str(), "fr" | "en")),
            "unknown edition"
        );
        ensure!(
            self.modules.iter().all(|x| x == "Arcanum"),
            "unsupported module"
        );
        Ok(())
    }
}

fn valid_digest(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|c| matches!(c,b'0'..=b'9'|b'a'..=b'f'))
}

pub(super) fn catalogue(data: &[u8]) -> Result<Catalogue> {
    catalogue_format(data, 2)
}

#[cfg(test)]
pub(super) fn legacy_catalogue(data: &[u8]) -> Result<Catalogue> {
    catalogue_format(data, 1)
}

fn catalogue_format(data: &[u8], format: u32) -> Result<Catalogue> {
    static REPO: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"^[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9._-]+$").unwrap());
    let c: Catalogue = parse(data)?;
    ensure!(
        c.format == format && c.revision >= 1 && !c.packs.is_empty(),
        "invalid catalogue"
    );
    let mut entries = HashSet::new();
    for p in &c.packs {
        let locale = &p.meta.locale;
        let release_version = if format == 1 { "" } else { &p.meta.version };
        ensure!(
            p.meta.validate().is_ok()
                && entries.insert((locale, release_version))
                && REPO.is_match(&p.repo)
                && !p.repo.contains("..")
                && p.asset == format!("arcanum-{locale}-{}.zip", p.meta.version)
                && valid_digest(&p.sha256),
            "invalid catalogue entry {locale}"
        );
    }
    Ok(c)
}

fn aid_literal_key(key: &str) -> bool {
    static KEYS: LazyLock<HashSet<String>> = LazyLock::new(|| {
        include_str!("../../../source/src/ui/modern_aid_literal_keys.inc")
            .lines()
            .filter_map(|line| line.strip_prefix("AID_LITERAL(")?.strip_suffix(')'))
            .map(|literal| serde_json::from_str(literal).expect("generated AID literal key"))
            .collect()
    });
    KEYS.contains(key)
}

pub(super) fn interface(bytes: &[u8]) -> Result<HashMap<String, String>> {
    static FORMAT: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"%[-+ #0'123456789.*$hljztL]*[diuoxXfFeEgGaAcspn%]|@[sktpid][0-9]+@").unwrap()
    });
    ensure!(
        bytes.len() <= 1 << 20 && !bytes.starts_with(&[0xef, 0xbb, 0xbf]),
        "invalid UTF-8 interface"
    );
    let text = std::str::from_utf8(bytes).context("invalid UTF-8 interface")?;
    static TOKEN: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"@[sktpid][0-9]+@").unwrap());
    // Ownership is compiled in; the pack cannot select the label type.
    let mut seen = HashSet::new();
    let mut labels = HashMap::new();
    for (i, line) in text.split('\n').enumerate() {
        let line = line.strip_suffix('\r').unwrap_or(line);
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let (key, value) = line.split_once('\t').unwrap_or((line, ""));
        let aid_literal = aid_literal_key(key);
        let tokens = if aid_literal { &*TOKEN } else { &*FORMAT };
        ensure!(
            !key.is_empty()
                && !value.is_empty()
                && !seen.contains(key)
                && !line.contains(['\r', '\0'])
                && !value.contains('\t')
                && seen.len() < MAX_MEMBERS
                && key.matches('%').count() == value.matches('%').count()
                && (!aid_literal || !TOKEN.replace_all(value, "").contains('@'))
                && tokens
                    .find_iter(key)
                    .map(|m| m.as_str())
                    .eq(tokens.find_iter(value).map(|m| m.as_str())),
            "invalid interface.tsv line {}",
            i + 1
        );
        ensure!(
            !FORMAT.find_iter(key).any(|m| m.as_str().ends_with('n')),
            "unsafe format"
        );
        seen.insert(key);
        // AID-only rows remain in the ZIP for the engine, never launcher labels.
        if !aid_literal {
            labels.insert(key.to_owned(), value.to_owned());
        }
    }
    ensure!(!seen.is_empty(), "empty catalogue");
    Ok(labels)
}

fn speech_path(name: &str) -> bool {
    static SPEECH: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^module/sound/speech/(?:[0-9]{5}/v[0-9]+_[mf]|slide/(?:v[0-9]+_[mf]|10second|deathsound))\.mp3$").unwrap()
    });
    SPEECH.is_match(name)
}

// Original speech may start with an ID3v2 tag before the first MPEG Layer III frame.
fn speech_header(data: &[u8]) -> bool {
    let offset = if data.starts_with(b"ID3") {
        let Some(size) = data.get(6..10) else {
            return false;
        };
        if size.iter().any(|b| *b >= 128) {
            return false;
        }
        10 + size.iter().fold(0usize, |n, b| (n << 7) + *b as usize)
    } else {
        0
    };
    matches!(data.get(offset..), Some([0xff, b, c, _, ..])
        if b & 0xe6 == 0xe2 && b & 0x18 != 0x08 && c & 0xf0 != 0xf0 && c & 0x0c != 0x0c)
}

#[derive(Default)]
struct PackSize {
    text: u64,
    speech: u64,
}

impl PackSize {
    fn add(&mut self, name: &str, size: u64) -> Result<()> {
        ensure!(size > 0 && size <= MEMBER_LIMIT, "invalid member size");
        if speech_path(name) {
            self.speech += size;
            ensure!(self.speech <= SPEECH_LIMIT, "speech too large");
        } else {
            self.text += size;
            ensure!(self.text <= TEXT_LIMIT, "text resources too large");
        }
        Ok(())
    }
}

fn valid_resource(name: &str) -> bool {
    static RESOURCE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^(interface\.tsv|notices/[A-Za-z0-9_-]+\.(txt|rtf)|(module|global)/([a-z0-9_][a-z0-9_ '.-]*/)+[a-z0-9_][a-z0-9_ '.-]*\.(mes|dlg))$").unwrap()
    });
    name.len() <= 170
        && (RESOURCE.is_match(name) || speech_path(name))
        && !name.contains("..")
        && name
            .split('/')
            .all(|part| !RESERVED.is_match(part) && !part.ends_with(['.', ' ']))
}

pub(super) fn regular(path: &Path, limit: u64) -> Result<Vec<u8>> {
    let info = path.symlink_metadata()?;
    ensure!(
        info.is_file() && info.len() <= limit,
        "invalid file: {}",
        path.file_name().unwrap_or_default().to_string_lossy()
    );
    let mut data = Vec::new();
    fs::File::open(path)?
        .take(limit + 1)
        .read_to_end(&mut data)?;
    ensure!(data.len() as u64 <= limit, "invalid file size");
    Ok(data)
}

pub(super) fn validate(dir: &Path) -> Result<Pack> {
    ensure!(dir.symlink_metadata()?.is_dir(), "missing pack");
    let m: Pack = parse(&regular(&dir.join("pack.json"), 1 << 20)?)?;
    m.meta.validate()?;
    let mut sizes = PackSize::default();
    let mut count = 0;
    let mut content = false;
    let mut pending = vec![dir.to_owned()];
    while let Some(folder) = pending.pop() {
        for entry in fs::read_dir(folder)? {
            let entry = entry?;
            let path = entry.path();
            if entry.file_type()?.is_dir() {
                pending.push(path);
                continue;
            }
            let relative = path.strip_prefix(dir)?;
            let name = relative.to_str().context("invalid resource path")?;
            #[cfg(windows)]
            let name = &name.replace('\\', "/")[..];
            if name == "pack.json" {
                continue;
            }
            count += 1;
            ensure!(
                count <= MAX_MEMBERS
                    && valid_resource(name)
                    && m.files.get(name).is_some_and(|h| valid_digest(h))
                    && (!name.starts_with("module/") || !m.meta.modules.is_empty()),
                "invalid pack member {name}"
            );
            let data = regular(&path, MEMBER_LIMIT)?;
            sizes.add(name, data.len() as u64)?;
            ensure!(digest(&data) == m.files[name], "corrupt pack member {name}");
            if name.starts_with("notices/") {
                continue;
            }
            content = true;
            if speech_path(name) {
                ensure!(speech_header(&data), "invalid speech recording {name}");
                continue;
            }
            ensure!(!data.contains(&0), "binary resource");
            if name == "interface.tsv" {
                interface(&data)?;
            } else if m.meta.encoding == "utf-8" && std::str::from_utf8(&data).is_err() {
                bail!("invalid UTF-8 resource");
            }
        }
    }
    ensure!(content && count == m.files.len(), "incomplete pack");
    Ok(m)
}

pub(super) fn extract(data: &[u8], stage: &Path) -> Result<()> {
    ensure!(data.len() as u64 <= PACK_LIMIT, "archive too large");
    let mut archive = crate::open_zip(Cursor::new(data), MAX_MEMBERS + 1)?;
    let mut seen = HashSet::new();
    let mut sizes = PackSize::default();
    for i in 0..archive.len() {
        let mut file = archive.by_index(i)?;
        let name = file.name();
        let size = file.size();
        let kind = file.unix_mode().unwrap_or_default() & 0o170000;
        ensure!(
            matches!(kind, 0 | 0o100000)
                && seen.insert(name.to_ascii_lowercase())
                && (name == "pack.json" || valid_resource(name)),
            "unsafe pack member {name:?}"
        );
        sizes.add(name, size)?;
        let path = stage.join(name);
        let mut data = Vec::new();
        (&mut file).take(size + 1).read_to_end(&mut data)?;
        ensure!(data.len() as u64 == size, "damaged ZIP");
        crate::mkdir(path.parent().unwrap())?;
        crate::private_file(&path, true)?.write_all(&data)?;
    }
    Ok(())
}

#[test]
fn speech_paths_headers_and_budgets() -> Result<()> {
    let speech = "module/sound/speech/01324/v1_f.mp3";
    assert!(valid_resource(speech));
    assert!(!valid_resource("global/sound/speech/01324/v1_f.mp3"));
    assert!(!valid_resource("module/sound/speech/../v1_f.mp3"));
    assert!(speech_header(b"\xff\xfb\x50\xc4"));
    assert!(speech_header(b"ID3\x03\0\0\0\0\0\x01X\xff\xfb\x50\xc4"));
    assert!(!speech_header(b"ID3\x03\0\0\0\0\0\x10"));
    assert!(!speech_header(b"\xff\xff\xff\xff"));
    let mut sizes = PackSize::default();
    for _ in 0..TEXT_LIMIT / MEMBER_LIMIT {
        sizes.add("interface.tsv", MEMBER_LIMIT)?;
    }
    assert!(sizes.add("interface.tsv", 1).is_err());
    for _ in 0..SPEECH_LIMIT / MEMBER_LIMIT {
        sizes.add(speech, MEMBER_LIMIT)?;
    }
    assert!(sizes.add(speech, 1).is_err());
    Ok(())
}
