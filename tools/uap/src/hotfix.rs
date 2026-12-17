use crate::archive::{
    archive_set, canonical, find_case, find_cases, optional_case, read_resource, write_dat, Archive,
};
use crate::backup::{backup_saves, Files, Fingerprint};
use crate::download::fetch_hotfix;
use crate::localize::{load_plan, localize};
use crate::{overlay_ready, Catalog, Work};
use anyhow::{bail, ensure, Context, Result};
use renaissance_desktop::desktop_fs::{mkdir, write_private};
use renaissance_desktop::uap_protocol::Offer;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashSet};
use std::fs::{self, File};
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use zip::ZipArchive;

const VERSION: &str = "1.2.0";
const PACKAGE: &str = "uap-hotfixes-ce.zip";

#[derive(Deserialize)]
pub struct Hotfix {
    version: String,
    archive: Fingerprint,
    assets: Files,
    inputs: BTreeMap<String, Vec<String>>,
}

impl Hotfix {
    pub fn load() -> Result<Self> {
        let c: Self = serde_json::from_slice(include_bytes!("../data/hotfix-catalog.json"))?;
        ensure!(
            c.version == VERSION && c.archive.size > 0 && c.assets.len() == 2,
            "incompatible hotfix catalog"
        );
        Ok(c)
    }

    fn extract(&self, path: &Path, output: &Path) -> Result<()> {
        self.archive.verify(path)?;
        let mut zip = ZipArchive::new(File::open(path)?)?;
        ensure!(
            zip.len() == self.assets.len(),
            "unexpected CE hotfix contents"
        );
        let mut seen = HashSet::new();
        for i in 0..zip.len() {
            let entry = zip.by_index(i)?;
            let name = match entry.name() {
                "Arcanum8.dat" => "Arcanum8.dat",
                "modules/Arcanum/Arcanum.PATCH8" => "Arcanum.PATCH8",
                other => bail!("unexpected CE hotfix file: {other}"),
            };
            let want = self.assets.get(name).context("unknown CE hotfix entry")?;
            ensure!(
                seen.insert(name)
                    && entry.is_file()
                    && entry.size() == want.size
                    && matches!(
                        entry.unix_mode().unwrap_or_default() & 0o170000,
                        0 | 0o100000
                    ),
                "unexpected CE hotfix entry: {name}"
            );
            let mut data = Vec::new();
            entry.take(want.size + 1).read_to_end(&mut data)?;
            ensure!(
                Fingerprint::from_reader(data.as_slice())? == *want,
                "invalid hotfix checksum: {name}"
            );
            write_private(&output.join(name), data)?;
        }
        Ok(())
    }

    fn prepare_files(&self, output: &Path, downloads: Option<&Path>) -> Result<()> {
        if let Some(dir) = downloads {
            let zip = dir.join(PACKAGE);
            if zip.try_exists()? {
                return self.extract(&zip, output);
            }
            // Older offline downloads can also be supplied as two loose archives.
            for (name, want) in &self.assets {
                want.copy_verified(&dir.join(name), &output.join(name))?;
            }
            return Ok(());
        }
        let url = format!(
            "https://github.com/Dergash/arcanum-uap-hotfixes/releases/download/{VERSION}/{PACKAGE}"
        );
        let zip = output.join(PACKAGE);
        fetch_hotfix(&zip, &url, &self.archive)?;
        self.extract(&zip, output)?;
        fs::remove_file(zip)?;
        Ok(())
    }
}

enum Layer {
    Archive(Archive),
    Directory(PathBuf),
}

impl Layer {
    fn read(&self, name: &str) -> Result<Option<Vec<u8>>> {
        match self {
            Self::Archive(a) if a.contains(name) => Ok(Some(a.read(name)?)),
            Self::Archive(_) => Ok(None),
            Self::Directory(path) => {
                let paths = find_cases(path, name)?;
                let Some((first, other)) = paths.split_first() else {
                    return Ok(None);
                };
                let data = fs::read(first)?;
                for path in other {
                    ensure!(
                        name.starts_with("proto/")
                            && resource_hash(&data, name) == resource_hash(&fs::read(path)?, name),
                        "ambiguous file case: {name}"
                    );
                }
                Ok(Some(data))
            }
        }
    }
}

fn add_optional(layers: &mut Vec<Layer>, root: &Path, name: &str) -> Result<()> {
    if let Some(path) = optional_case(root, name)? {
        layers.push(Layer::Archive(Archive::open(path)?));
    }
    Ok(())
}

pub struct Base {
    pub language: String,
    pub destination: PathBuf,
    layers: Vec<Layer>,
}

impl Base {
    // Match engine repository precedence, including loose files. A temporary
    // overlay is visible only during the initial installation.
    pub fn inspect(game: &Path, stage: Option<(&Path, &str)>, c: &Catalog) -> Result<Self> {
        let (overlay, language) = if let Some((path, lang)) = stage {
            (Some(path.to_owned()), lang)
        } else if let Some(p) = optional_case(game, "Arcanum5.dat")? {
            c.patch["arcanum5.dat"].verify(&p)?;
            (
                None,
                if c.check_originals(game).is_ok() {
                    "fr"
                } else {
                    "en"
                },
            )
        } else {
            let lang = ["fr", "en"]
                .into_iter()
                .find(|l| overlay_ready(game, l))
                .context("recognized UAP 2.0.2 is required")?;
            (
                Some(game.join(format!("modern-ui/uap-{lang}/active"))),
                lang,
            )
        };
        ensure!(matches!(language, "fr" | "en"), "unknown UAP language");
        let mut layers: Vec<_> = archive_set(game)?.into_iter().map(Layer::Archive).collect();
        layers.push(Layer::Directory(game.join("data")));
        let destination = if let Some(root) = &overlay {
            for name in ["arcanum5.dat", "arcanumxraces.dat"] {
                c.patch[name].verify(&find_case(root, &format!("global/{name}"))?)?;
            }
            layers.extend(
                archive_set(&root.join("global"))?
                    .into_iter()
                    .map(Layer::Archive),
            );
            if language == "fr" {
                layers.push(Layer::Archive(Archive::open(
                    root.join("french-global.dat"),
                )?));
            }
            layers.push(Layer::Directory(root.join("data")));
            root.join("hotfix")
        } else {
            game.join(format!("modern-ui/uap-hotfix/{language}/active"))
        };
        add_optional(&mut layers, game, "modules/arcanum.dat")?;
        for i in 0..10 {
            add_optional(&mut layers, game, &format!("modules/arcanum.patch{i}"))?;
        }
        let name = "modules/arcanum.patch1";
        c.patch[name].verify(&find_case(overlay.as_deref().unwrap_or(game), name)?)?;
        if let Some(root) = overlay {
            for name in ["modules/arcanum.patch1", "modules/arcanum.patch9"] {
                add_optional(&mut layers, &root, name)?;
            }
            if language == "fr" {
                layers.push(Layer::Archive(Archive::open(
                    root.join("french-module.dat"),
                )?));
            }
        }
        if let Some(dir) = optional_case(game, "modules/arcanum")? {
            layers.push(Layer::Directory(dir));
        }
        Ok(Self {
            language: language.into(),
            destination,
            layers,
        })
    }

    fn check_inputs(&self, h: &Hotfix) -> Result<()> {
        for (name, allowed) in &h.inputs {
            let mut hash = String::new();
            for layer in self.layers.iter().rev() {
                if let Some(data) = layer.read(name)? {
                    hash = resource_hash(&data, name);
                    break;
                }
            }
            ensure!(
                allowed.contains(&hash),
                "hotfix conflict: {name} differs from the supported UAP data"
            );
        }
        Ok(())
    }

    fn previous(&self) -> Result<()> {
        // Only migrate a complete Renaissance overlay. Preserve any custom files.
        let root = &self.destination;
        ensure!(fs::symlink_metadata(root)?.is_dir(), "invalid destination");
        let mut count = 0;
        for entry in fs::read_dir(root)? {
            ensure!(entry?.file_type()?.is_file(), "unexpected entry");
            count += 1;
        }
        ensure!(
            count == if self.language == "fr" { 5 } else { 4 },
            "unexpected file count"
        );
        let old = Files::from([
            (
                "Arcanum8.dat".into(),
                Fingerprint {
                    size: 558,
                    sha256: "6d39c02f5f529b8606d62afe8e660f8d5d8e218d02b2a8e94b29bf312cbfd3fa"
                        .into(),
                },
            ),
            (
                "Arcanum.PATCH8".into(),
                Fingerprint {
                    size: 943032,
                    sha256: "9afba7a0ed43666e099263ee32538223f834eb1c5f8b0377c7a15aab2467f61c"
                        .into(),
                },
            ),
        ]);
        ready(root, &self.language, "1.1.0", &old)
    }

    fn check_destination(&self) -> Result<bool> {
        match fs::symlink_metadata(&self.destination) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
            Ok(_) if self.previous().is_ok() => Ok(true),
            _ => bail!(
                "unrecognized existing hotfix; leaving it unchanged: {}",
                self.destination.display()
            ),
        }
    }

    pub fn build(
        &self,
        game: &Path,
        output: &Path,
        downloads: Option<&Path>,
        work: &Work,
        c: &Catalog,
        h: &Hotfix,
    ) -> Result<()> {
        self.check_inputs(h)?;
        mkdir(output)?;
        work.progress("hotfix", 0);
        h.prepare_files(output, downloads)?;
        if self.language == "fr" {
            work.progress("translate", 0);
            let plan = load_plan(include_bytes!("../data/hotfix-plan.json.gz"))?;
            let module = Archive::open(output.join("Arcanum.PATCH8"))?;
            // Use original French references, never English patches or loose mods.
            let originals = c
                .original
                .keys()
                .map(|name| Archive::open(find_case(game, name)?))
                .collect::<Result<Vec<_>>>()?;
            let mut localized = BTreeMap::new();
            for file in plan {
                let raw = module.read(&file.path)?;
                let text = localize(&raw, &file, |name| read_resource(&originals, name))?;
                localized.insert(file.path, text);
            }
            write_dat(&output.join("french-module.dat"), &localized)?;
        }
        Ok(())
    }

    fn work(&self, game: &Path) -> Work {
        Work(game.join(format!("modern-ui/uap-hotfix/{}", self.language)))
    }

    pub fn decline(&self, game: &Path) -> Result<()> {
        let work = self.work(game);
        mkdir(&work.0)?;
        write_private(&work.0.join("choice"), format!("no {VERSION}\n"))
    }

    pub fn install(&self, game: &Path, c: &Catalog, downloads: Option<&Path>) -> Result<()> {
        let work = self.work(game);
        mkdir(&work.0)?;
        let h = Hotfix::load()?;
        if ready(&self.destination, &self.language, VERSION, &h.assets).is_ok() {
            return Ok(());
        }
        self.check_destination()?;
        let root = self.destination.parent().context("missing hotfix parent")?;
        mkdir(root)?;
        let stage = tempfile::Builder::new()
            .prefix("hotfix-stage-")
            .tempdir_in(root)?;
        self.build(game, stage.path(), downloads, &work, c, &h)?;
        work.progress("backup", 0);
        let relative = self
            .destination
            .strip_prefix(game)?
            .to_string_lossy()
            .replace('/', std::path::MAIN_SEPARATOR_STR);
        let instructions = format!(
            "Close Arcanum. Keep newer saves separately. Rename only {relative} to disable the \
            hotfix, keeping UAP installed. Restore saved files to their matching paths under the \
            game folder. Keep this ZIP intact.\n\nFermez Arcanum. Conservez les nouvelles \
            sauvegardes a part. Renommez uniquement {relative} pour desactiver le hotfix en \
            conservant l'UAP. Replacez les fichiers sauvegardes aux memes chemins dans le \
            dossier du jeu. Conservez ce ZIP intact.\n"
        );
        let backup = backup_saves(game, &instructions)?;
        finish(stage.path(), &self.language, &backup)?;
        ready(stage.path(), &self.language, VERSION, &h.assets)
            .context("incomplete hotfix staging directory")?;
        if self.check_destination()? {
            let previous = backup
                .parent()
                .context("missing backup directory")?
                .join("hotfix-1.1.0");
            replace_hotfix(&self.destination, stage.path(), &previous)?;
        } else {
            fs::rename(stage.path(), &self.destination)?;
        }
        work.progress("ready", 100);
        Ok(())
    }

    pub fn probe(game: &Path, c: &Catalog) -> Result<Option<Offer>> {
        let base = Self::inspect(game, None, c)?;
        let h = Hotfix::load()?;
        if ready(&base.destination, &base.language, VERSION, &h.assets).is_ok() {
            return Ok(None);
        }
        if let Err(e) = base.check_destination() {
            println!("{e}");
            return Ok(None);
        }
        if fs::read_to_string(base.work(game).0.join("choice"))
            .is_ok_and(|s| s == format!("no {VERSION}\n"))
        {
            return Ok(None);
        }
        base.check_inputs(&h)?;
        Ok(Some(if base.language == "fr" {
            Offer::FrenchHotfix
        } else {
            Offer::EnglishHotfix
        }))
    }
}

// Ignore only known process-local ObjectID padding and SizeableArray allocator
// IDs. Every persisted field, bitset and unknown layout remains significant.
fn resource_hash(raw: &[u8], name: &str) -> String {
    let ids = match (canonical(name).as_str(), raw.len()) {
        ("proto/008219 - armor.pro", 534) => Some([98, 204, 274, 365]),
        ("proto/010114 - food.pro" | "proto/010115 - food.pro", 464) => Some([98, 151, 204, 274]),
        _ => None,
    };
    let mut bytes = raw.to_owned();
    if let Some(ids) = ids {
        if raw[..4] == 119u32.to_le_bytes() && raw[4..6] == [255, 255] && raw[28..30] == [1, 0] {
            for region in [6..28, 30..36, 40..52] {
                bytes[region].fill(0);
            }
            for at in ids {
                bytes[at..at + 4].fill(0);
            }
        }
    } else if name.ends_with(".dlg") || name.ends_with(".mes") {
        let mut i = 0;
        bytes.retain(|&b| {
            i += 1;
            b != b'\r' || raw.get(i) != Some(&b'\n')
        });
    }
    hex::encode(Sha256::digest(bytes))
}

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "PascalCase")]
struct Manifest {
    #[serde(alias = "version")]
    version: String,
    #[serde(alias = "language")]
    language: String,
    #[serde(alias = "base")]
    base: String,
    #[serde(alias = "backup", default)]
    backup: PathBuf,
    #[serde(rename = "files")]
    files: Files,
}

fn ready(root: &Path, lang: &str, version: &str, assets: &Files) -> Result<()> {
    ensure!(
        fs::read_to_string(root.join("ready"))? == format!("{version}-{lang}-1\n"),
        "wrong hotfix marker"
    );
    let manifest: Manifest = serde_json::from_slice(&fs::read(root.join("manifest.json"))?)?;
    ensure!(
        manifest.version == version && manifest.language == lang && manifest.base == "UAP 2.0.2",
        "wrong hotfix version"
    );
    for (name, want) in assets {
        ensure!(
            manifest.files.get(name) == Some(want),
            "unexpected hotfix fingerprint: {name}"
        );
        want.verify(&root.join(name))?;
    }
    if lang == "fr" {
        manifest
            .files
            .get("french-module.dat")
            .context("missing translation")?
            .verify(&root.join("french-module.dat"))?;
    }
    Ok(())
}

pub fn finish(root: &Path, lang: &str, backup: &Path) -> Result<()> {
    let mut files = Files::new();
    for name in ["Arcanum8.dat", "Arcanum.PATCH8", "french-module.dat"] {
        let path = root.join(name);
        if lang == "en" && name == "french-module.dat" && !path.try_exists()? {
            continue;
        }
        files.insert(name.into(), Fingerprint::of(&path)?);
    }
    let metadata = Manifest {
        version: VERSION.into(),
        language: lang.into(),
        base: "UAP 2.0.2".into(),
        backup: backup.to_owned(),
        files,
    };
    write_private(
        &root.join("manifest.json"),
        serde_json::to_vec_pretty(&metadata)?,
    )?;
    write_private(&root.join("ready"), format!("{VERSION}-{lang}-1\n"))
}

fn replace_hotfix(destination: &Path, stage: &Path, previous: &Path) -> Result<()> {
    fs::rename(destination, previous)?;
    if let Err(e) = fs::rename(stage, destination) {
        fs::rename(previous, destination).with_context(|| {
            format!(
                "activation failed: {e}; restore from {}",
                previous.display()
            )
        })?;
        return Err(e.into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use tempfile::tempdir;
    use zip::write::SimpleFileOptions;
    use zip::ZipWriter;

    const FOOD: &str = "proto/010114 - food.pro";
    fn prototype() -> Vec<u8> {
        let mut bytes = vec![0; 464];
        bytes[..4].copy_from_slice(&119u32.to_le_bytes());
        bytes[4..6].copy_from_slice(&[255, 255]);
        bytes[28] = 1;
        bytes
    }

    #[test]
    fn prototype_cache_identity() {
        let mut cached = prototype();
        let original = resource_hash(&cached, FOOD);
        cached[31] = 42;
        cached[99] = 67;
        assert_eq!(original, resource_hash(&cached, FOOD));
        cached[300] = 1;
        assert_ne!(original, resource_hash(&cached, FOOD));
        cached[300] = 0;
        cached.push(0);
        assert_ne!(original, resource_hash(&cached, FOOD));
        assert_eq!(
            resource_hash(b"abc\r\n", "a.dlg"),
            resource_hash(b"abc\n", "a.dlg")
        );
        assert_ne!(
            resource_hash(b"abc\r\n", "a.scr"),
            resource_hash(b"abc\n", "a.scr")
        );
    }

    #[test]
    fn loose_conflicts_and_case_variants() -> Result<()> {
        let root = tempdir()?;
        let mut bytes = prototype();
        for dir in ["Proto", "proto"] {
            let path = root.path().join(dir);
            mkdir(&path)?;
            fs::write(path.join("010114 - food.pro"), &bytes)?;
        }
        let base = Base {
            language: "en".into(),
            destination: PathBuf::new(),
            layers: vec![Layer::Directory(root.path().to_owned())],
        };
        let mut h = Hotfix::load()?;
        h.inputs = BTreeMap::from([(FOOD.into(), vec![resource_hash(&bytes, FOOD)])]);
        base.check_inputs(&h)?;
        bytes[300] = 1;
        fs::write(root.path().join(FOOD), bytes)?;
        assert!(base.check_inputs(&h).is_err());
        Ok(())
    }

    #[test]
    fn metadata_and_corrupt_download() -> Result<()> {
        let mut h = Hotfix::load()?;
        assert_eq!(h.inputs.len(), 436);
        let download = tempdir()?;
        fs::write(download.path().join("Arcanum8.dat"), b"bad download")?;
        h.inputs.clear();
        let root = tempdir()?;
        let stage = root.path().join("stage");
        let base = Base {
            language: "en".into(),
            destination: stage.clone(),
            layers: vec![],
        };
        let work = Work(root.path().to_owned());
        assert!(base
            .build(
                root.path(),
                &stage,
                Some(download.path()),
                &work,
                &Catalog::load()?,
                &h
            )
            .is_err());
        assert!(!stage.join("ready").exists());
        Ok(())
    }

    fn sample_zip(h: &mut Hotfix, dir: &Path, name: &str, data: &[u8]) -> Result<()> {
        let path = dir.join(PACKAGE);
        let mut zip = ZipWriter::new(File::create(&path)?);
        zip.start_file(name, SimpleFileOptions::default())?;
        zip.write_all(data)?;
        zip.start_file(
            "modules/Arcanum/Arcanum.PATCH8",
            SimpleFileOptions::default(),
        )?;
        zip.write_all(b"module")?;
        zip.finish()?;
        h.archive = Fingerprint::of(&path)?;
        Ok(())
    }

    #[test]
    fn ce_archive_verifies_outer_and_inner_fingerprints_and_paths() -> Result<()> {
        let downloads = tempdir()?;
        let dir = downloads.path();
        let mut h = Hotfix::load()?;
        h.assets = Files::from([
            (
                "Arcanum8.dat".into(),
                Fingerprint::from_reader(&b"global"[..])?,
            ),
            (
                "Arcanum.PATCH8".into(),
                Fingerprint::from_reader(&b"module"[..])?,
            ),
        ]);
        sample_zip(&mut h, dir, "Arcanum8.dat", b"global")?;
        let output = tempdir()?;
        h.prepare_files(output.path(), Some(dir))?;
        for (name, want) in &h.assets {
            want.verify(&output.path().join(name))?;
        }
        let loose = tempdir()?;
        h.prepare_files(loose.path(), Some(output.path()))?;
        finish(loose.path(), "en", Path::new("test-backup.zip"))?;
        ready(loose.path(), "en", VERSION, &h.assets)?;
        let metadata: serde_json::Value =
            serde_json::from_slice(&fs::read(loose.path().join("manifest.json"))?)?;
        assert_eq!(metadata["Version"], VERSION);
        assert_eq!(metadata["Language"], "en");
        assert_eq!(metadata["Base"], "UAP 2.0.2");
        assert_eq!(metadata["Backup"], "test-backup.zip");
        assert_eq!(metadata["files"], serde_json::to_value(&h.assets)?);
        fs::write(loose.path().join("Arcanum8.dat"), b"edited")?;
        assert!(ready(loose.path(), "en", VERSION, &h.assets).is_err());
        h.archive.sha256 = "invalid".into();
        assert!(h.prepare_files(tempdir()?.path(), Some(dir)).is_err());
        sample_zip(&mut h, dir, "Arcanum8.dat", b"broken")?;
        assert!(h.prepare_files(tempdir()?.path(), Some(dir)).is_err());
        sample_zip(&mut h, dir, "../Arcanum8.dat", b"global")?;
        assert!(h.prepare_files(tempdir()?.path(), Some(dir)).is_err());
        Ok(())
    }

    #[test]
    fn failed_activation_restores_previous() -> Result<()> {
        let dir = tempdir()?;
        let active = dir.path().join("active");
        mkdir(&active)?;
        let marker = active.join("ready");
        fs::write(&marker, b"1.1.0-fr-1\n")?;
        assert!(replace_hotfix(
            &active,
            &dir.path().join("missing"),
            &dir.path().join("previous")
        )
        .is_err());
        assert_eq!(fs::read(marker)?, b"1.1.0-fr-1\n");
        Ok(())
    }
}
