//! Optional translations. The bundled or cached catalogue supplies the trusted
//! repository, version and digest. A ZIP can never choose its own update server.
use crate::text::{localized, set_labels};
use crate::{
    game_running, newer, read_manifest, read_remote, version, App, Phase, BUILD_VERSION,
};
use anyhow::{ensure, Context, Result};
use sha2::{Digest, Sha256};
use std::cell::RefCell;
use std::collections::HashMap;
use std::fs;
use std::io::{self, Write};
#[cfg(unix)]
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::rc::Rc;
use std::sync::Arc;
use std::time::{Duration, Instant};

#[path = "pack_validation.rs"]
mod validation;
use validation::*;
#[path = "pack_menu.rs"]
mod menu;
pub use menu::PackPage;
#[cfg(test)]
#[path = "pack_tests.rs"]
mod tests;

const BUNDLED: &[u8] = include_bytes!("../language-packs-2.json");
const CATALOGUE_CACHE: &str = "catalogue-2.json";
const LEGACY: &str = "modern-ui/uap-en/active/hotfix/spanish";
const LANGUAGE: &str = "ARCANUM_UI_LANGUAGE";
const ENCODING: &str = "ARCANUM_GAME_ENCODING";
type Fetch = dyn Fn(&str, u64, Duration, &dyn Fn() -> bool) -> Result<Vec<u8>>;

struct Store {
    root: PathBuf,
    dir: PathBuf,
    engine: String,
    edition: String,
    uap: String,
    hotfix: String,
    reported_hotfix: Option<String>,
    legacy_marker: bool,
    legacy: bool,
    language_override: Option<String>,
    catalogue: Catalogue,
    fetch: Box<Fetch>,
    catalogue_url: Option<String>,
    // Reuse checks within one rendering pass. Mutations check disk afresh.
    checked: Option<RefCell<HashMap<String, Rc<Pack>>>>,
}

fn digest(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

fn names(dir: &Path) -> Vec<String> {
    let mut names: Vec<_> = fs::read_dir(dir)
        .into_iter()
        .flatten()
        .filter_map(|e| e.ok()?.file_name().into_string().ok())
        .collect();
    names.sort();
    names
}

fn directory(root: &Path, relative: &str) -> Result<PathBuf> {
    let mut path = root.to_owned();
    for component in relative.split('/') {
        path.push(component);
        match path.symlink_metadata() {
            Ok(meta) => ensure!(meta.is_dir(), "unsafe pack directory"),
            Err(e) if e.kind() == io::ErrorKind::NotFound => (),
            Err(e) => return Err(e.into()),
        }
    }
    Ok(path)
}

#[cfg(test)]
fn catalogue_url() -> String {
    crate::source::Source::parse(crate::source::GITHUB_FIXTURE).unwrap().catalogue
}

impl Store {
    fn open(root: &Path, engine: &str) -> Result<Self> {
        let dir = directory(root, "modern-ui/language-packs")?;
        let bundled = catalogue(BUNDLED)?;
        let catalogue = regular(&dir.join(CATALOGUE_CACHE), 1 << 20)
            .and_then(|b| catalogue(&b))
            .ok()
            .filter(|c| c.revision > bundled.revision)
            .unwrap_or(bundled);
        let mut s = Self {
            root: root.to_owned(),
            dir,
            engine: engine.strip_prefix('v').unwrap_or(engine).to_owned(),
            edition: String::new(),
            uap: String::new(),
            hotfix: String::new(),
            reported_hotfix: None,
            legacy_marker: false,
            legacy: false,
            catalogue,
            checked: None,
            language_override: std::env::var_os(LANGUAGE).map(|s| s.to_string_lossy().into_owned()),
            #[cfg(test)]
            catalogue_url: Some(catalogue_url()),
            #[cfg(not(test))]
            catalogue_url: None,
            fetch: Box::new(|url, limit, timeout, cancelled| {
                read_remote(url, limit, timeout, cancelled)
            }),
        };
        for lang in ["fr", "en"] {
            let base = root.join(format!("modern-ui/uap-{lang}/active"));
            let marker = |name: &str, want: &str| {
                regular(&base.join(name), 64).is_ok_and(|b| b == want.as_bytes())
            };
            if !marker("ready", &format!("2.0.2-{lang}-1\n")) {
                continue;
            }
            s.edition = lang.into();
            s.uap = "2.0.2".into();
            if base.join("hotfix/Arcanum8.dat").exists()
                && base.join("hotfix/Arcanum.PATCH8").exists()
            {
                let suffix = format!("-{lang}-1\n");
                s.reported_hotfix = regular(&base.join("hotfix/ready"), 64)
                    .ok()
                    .and_then(|bytes| String::from_utf8(bytes).ok())
                    .and_then(|marker| marker.strip_suffix(&suffix).filter(|v| valid_version(v)).map(str::to_owned));
                // Reporting an older version does not make it compatible.
            }
            if s.reported_hotfix.as_deref() == Some("1.2.0") {
                s.hotfix = "1.2.0".into();
                s.legacy_marker = lang == "en" && marker("hotfix/spanish/ready", "v3-1.2.0-es-1\n");
                let old = root.join(LEGACY);
                s.legacy = s.legacy_marker
                    && old.join("global.dat").exists()
                    && old.join("module.dat").exists();
            }
            break;
        }
        for file in names(root) {
            if file.eq_ignore_ascii_case("arcanum5.dat") {
                s.uap.clear();
                s.hotfix.clear();
                s.reported_hotfix = None;
                s.legacy_marker = false;
                s.legacy = false;
            }
            if s.edition.is_empty() && file.eq_ignore_ascii_case("arcanum3.dat") {
                s.edition = match fs::metadata(root.join(file)).map(|m| m.len()) {
                    Ok(10170607) => "fr",
                    Ok(9605011) => "en",
                    _ => "",
                }
                .into();
            }
        }
        Ok(s)
    }

    fn cache(&mut self) {
        self.checked = Some(RefCell::default());
    }

    fn matches_installation(&self, m: &Meta) -> bool {
        let has = |lang: &str| m.editions.iter().any(|e| e == lang);
        (has(&self.edition) || (self.edition.is_empty() && has("fr") && has("en")))
            && (m.uap.is_empty() || m.uap == self.uap)
            && (m.hotfix.is_empty() || m.hotfix == self.hotfix)
    }

    fn compatible(&self, m: &Meta) -> Result<()> {
        ensure!(
            valid_version(&self.engine)
                && !newer(&self.engine, &m.minimum)
                && !newer(&m.maximum, &self.engine),
            "requires Renaissance {}–{}",
            m.minimum,
            m.maximum
        );
        let hotfix_mismatch = if !m.hotfix.is_empty() && m.hotfix != self.hotfix {
            format!(" (installed: {})", self.reported_hotfix.as_deref().unwrap_or("unknown"))
        } else {
            String::new()
        };
        ensure!(
            self.matches_installation(m),
            "requires {} · UAP {} · Hotfixes {}{}",
            m.editions.join("/"),
            m.uap,
            m.hotfix,
            hotfix_mismatch
        );
        Ok(())
    }

    fn stage_write(&self, data: &[u8]) -> Result<tempfile::NamedTempFile> {
        crate::mkdir(&self.dir)?;
        let mut tmp = tempfile::Builder::new()
            .prefix(".write-")
            .tempfile_in(&self.dir)?;
        tmp.write_all(data)?;
        Ok(tmp)
    }

    fn write(&self, name: &str, data: &[u8]) -> Result<()> {
        self.stage_write(data)?
            .persist(self.dir.join(name))
            .map_err(|e| e.error)?;
        Ok(())
    }

    fn refresh(&mut self, timeout: u64, cancelled: &dyn Fn() -> bool) -> Result<()> {
        let data = (self.fetch)(
            self.catalogue_url.as_deref().context("catalogue offline")?,
            1 << 20,
            Duration::from_secs(timeout),
            cancelled,
        )?;
        let next = catalogue(&data)?;
        if next == self.catalogue {
            return Ok(());
        }
        ensure!(next.revision > self.catalogue.revision, "stale catalogue");
        self.write(CATALOGUE_CACHE, &data)?;
        self.catalogue = next;
        Ok(())
    }

    fn choice(&self) -> String {
        regular(&self.dir.join("selected"), 32)
            .ok()
            .and_then(|b| String::from_utf8(b).ok())
            .map(|s| s.trim().to_owned())
            .filter(|s| valid_locale(s) || s == "off")
            .unwrap_or_else(|| "auto".into())
    }

    fn local(&self, locale: &str) -> Result<Rc<Pack>> {
        ensure!(valid_locale(locale), "invalid locale");
        if let Some(pack) = self
            .checked
            .as_ref()
            .and_then(|c| c.borrow().get(locale).cloned())
        {
            return Ok(pack);
        }
        let path = self.dir.join(locale);
        // Recover an interruption between the two installation renames.
        if path
            .symlink_metadata()
            .is_err_and(|e| e.kind() == io::ErrorKind::NotFound)
        {
            let old = self.dir.join(format!("{locale}.previous"));
            if validate(&old).is_ok_and(|m| m.meta.locale == locale) {
                fs::rename(old, &path)?;
            }
        }
        let pack = Rc::new(validate(&path)?);
        ensure!(pack.meta.locale == locale, "locale mismatch");
        if let Some(cache) = &self.checked {
            cache.borrow_mut().insert(locale.into(), pack.clone());
        }
        Ok(pack)
    }

    fn select(&self, locale: &str) -> Result<()> {
        if !matches!(locale, "auto" | "off") {
            self.compatible(&self.local(locale)?.meta)?;
        }
        self.write_selected(locale)
    }

    fn write_selected(&self, locale: &str) -> Result<()> {
        self.write("selected", format!("{locale}\n").as_bytes())
    }

    fn legacy_spanish_available(&self) -> bool {
        self.legacy && self.local("es").is_err()
    }

    // A row advertised as installed does not authorize a download if it
    // disappears before the click arrives.
    fn choose_game_language(
        &mut self,
        locale: &str,
        download: bool,
        cancelled: &dyn Fn() -> bool,
        begin_selection: impl FnOnce() -> bool,
    ) -> Result<()> {
        ensure!(self.language_override.is_none(), "language is set by ARCANUM_UI_LANGUAGE");
        ensure!(!game_running(&self.root), "game is running");
        ensure!(!cancelled(), "cancelled");
        self.checked = None;
        let mut staged = None;
        if locale == "auto" {
            // In the picker, auto is only the existing Spanish installation.
            // Revalidate the advertised local action against the newly opened store.
            ensure!(
                !download && self.legacy_spanish_available(),
                "existing Spanish installation is unavailable"
            );
        } else if locale != "off" {
            ensure!(valid_locale(locale), "invalid locale");
            match self.local(locale) {
                Ok(pack) => self.compatible(&pack.meta)?,
                Err(err)
                    if download && err.downcast_ref::<io::Error>().is_some_and(|e| {
                        e.kind() == io::ErrorKind::NotFound
                    }) =>
                {
                    ensure!(
                        self.dir.join(locale).symlink_metadata().is_err_and(|e| {
                            e.kind() == io::ErrorKind::NotFound
                        }),
                        "unmanaged or damaged directory"
                    );
                    staged = Some(self.stage_download(locale, cancelled)?.0);
                }
                Err(err) => return Err(err),
            }
        }
        let selected = self.stage_write(format!("{locale}\n").as_bytes())?;
        ensure!(!game_running(&self.root), "game is running");
        ensure!(!cancelled() && begin_selection(), "cancelled");

        // Installing alone may change the effective language (a stale choice
        // or Automatic with legacy Spanish). Publish only after the cancel
        // gate and roll back a new installation if saving the choice fails.
        if let Some(stage) = staged {
            let path = self.dir.join(locale);
            ensure!(
                path.symlink_metadata().is_err_and(|e| e.kind() == io::ErrorKind::NotFound),
                "language directory changed during download"
            );
            fs::rename(stage.path(), &path)?;
            if let Err(e) = selected.persist(self.dir.join("selected")) {
                fs::rename(&path, stage.path())
                    .with_context(|| format!("saving language selection: {} (rollback)", e.error))?;
                return Err(e.error.into());
            }
            // The staging path no longer belongs to this transaction.
            let _ = stage.keep();
        } else {
            selected.persist(self.dir.join("selected")).map_err(|e| e.error)?;
        }
        Ok(())
    }

    fn releases<'a>(&'a self, locale: &'a str) -> impl Iterator<Item = &'a Release> {
        self.catalogue.packs.iter().filter(move |p| p.meta.locale == locale)
    }

    // The highest compatible release can be downloaded. Otherwise show the
    // highest release and a reason, without authorizing any download.
    fn release_choice(&self, locale: &str) -> Option<(&Release, Result<()>)> {
        let releases = || self.catalogue.packs.iter().filter(|p| p.meta.locale == locale);
        let release_version = |p: &&Release| version(&p.meta.version);
        if let Some(release) = releases()
            .filter(|p| self.compatible(&p.meta).is_ok())
            .max_by_key(release_version)
        {
            return Some((release, Ok(())));
        }
        let highest = releases().max_by_key(release_version)?;
        // When the engine is older than every minimum, show the range with
        // the lowest minimum that makes sense for the installed edition and
        // patches. Otherwise retain the highest release's normal reason.
        let reason = if releases().all(|p| newer(&self.engine, &p.meta.minimum)) {
            releases()
                .filter(|p| self.matches_installation(&p.meta))
                .min_by_key(|p| {
                    (version(&p.meta.minimum), std::cmp::Reverse(version(&p.meta.version)))
                })
                .unwrap_or(highest)
        } else {
            highest
        };
        Some((highest, self.compatible(&reason.meta)))
    }

    #[cfg(test)]
    fn release(&self, locale: &str) -> Option<&Release> {
        self.release_choice(locale).map(|(release, _)| release)
    }

    fn stage_download(
        &self,
        locale: &str,
        cancelled: &dyn Fn() -> bool,
    ) -> Result<(tempfile::TempDir, Meta)> {
        let (p, requirements) = self.release_choice(locale).context("not in catalogue")?;
        requirements?;
        let url = format!(
            "https://github.com/{}/releases/download/v{}/{}",
            p.repo, p.meta.version, p.asset
        );
        let data = (self.fetch)(&url, PACK_LIMIT, Duration::from_secs(600), cancelled)?;
        ensure!(!cancelled(), "cancelled");
        ensure!(!game_running(&self.root), "game is running");
        self.stage_install(&data, Some(p))
    }

    fn download(&self, locale: &str, cancelled: &dyn Fn() -> bool) -> Result<()> {
        let (stage, meta) = self.stage_download(locale, cancelled)?;
        self.publish_install(stage, meta)
    }

    fn install(&self, data: &[u8], expected: Option<&Release>) -> Result<()> {
        let (stage, meta) = self.stage_install(data, expected)?;
        self.publish_install(stage, meta)
    }

    fn stage_install(
        &self,
        data: &[u8],
        expected: Option<&Release>,
    ) -> Result<(tempfile::TempDir, Meta)> {
        let hash = digest(data);
        ensure!(
            expected.is_none_or(|p| p.sha256 == hash),
            "SHA-256 mismatch"
        );
        crate::mkdir(&self.dir)?;
        let mut builder = tempfile::Builder::new();
        #[cfg(unix)]
        builder.permissions(fs::Permissions::from_mode(0o700));
        let stage = builder.prefix(".stage-").tempdir_in(&self.dir)?;
        extract(data, stage.path())?;
        let pack = validate(stage.path())?;
        let m = pack.meta;
        self.compatible(&m)?;
        if let Some(p) = expected {
            ensure!(hash == p.sha256 && m == p.meta, "catalogue mismatch");
        } else if self.releases(&m.locale).next().is_some() {
            ensure!(
                self.releases(&m.locale).any(|p| m == p.meta && hash == p.sha256),
                "catalogue mismatch"
            );
        }
        Ok((stage, m))
    }

    fn publish_install(&self, stage: tempfile::TempDir, m: Meta) -> Result<()> {
        let path = self.dir.join(&m.locale);
        let old = self.dir.join(format!("{}.previous", m.locale));
        let replacing = match path.symlink_metadata() {
            Ok(_) => true,
            Err(e) if e.kind() == io::ErrorKind::NotFound => false,
            Err(e) => return Err(e.into()),
        };
        if replacing {
            let current = self
                .local(&m.locale)
                .context("unmanaged or damaged directory")?;
            ensure!(!newer(&m.version, &current.meta.version), "older pack");
            fs::rename(&path, &old)?;
        }
        if let Err(e) = fs::rename(stage.path(), &path) {
            if replacing {
                fs::rename(&old, &path).with_context(|| format!("{e} (rollback)"))?;
            }
            return Err(e.into());
        }
        // The staging path no longer belongs to this transaction.
        let _ = stage.keep();
        if replacing {
            fs::remove_dir_all(old)?;
        }
        Ok(())
    }

    fn remove(&self, locale: &str) -> Result<()> {
        self.local(locale)?;
        let choice = self.choice();
        if choice == locale || (choice == "auto" && self.legacy && locale == "es") {
            self.select("off")?;
        }
        fs::remove_dir_all(self.dir.join(locale))?;
        Ok(())
    }

    fn migrate_spanish(&self, cancelled: &dyn Fn() -> bool) -> Result<()> {
        if self.language_override.is_some() || !self.legacy_marker || cancelled() {
            return Ok(());
        }
        let choice = self.choice();
        let automatic = choice == "auto" && self.legacy;
        if (!automatic && choice != "es") || game_running(&self.root) {
            return Ok(());
        }
        if automatic && !self.dir.join("es").exists() && !self.dir.join("es.previous").exists() {
            self.download("es", cancelled)?;
        }

        // Reopen from disk and check both replacement archives before touching
        // legacy files. Older compatible versions must still work offline.
        let mut fresh = Self::open(&self.root, &self.engine)?;
        if !fresh.legacy_marker || (automatic && !fresh.legacy) || cancelled() {
            return Ok(());
        }
        fresh.cache();
        let pack = fresh.local("es")?;
        fresh.compatible(&pack.meta)?;
        let recognised = fresh.releases("es").any(|p| {
            let mut expected = p.meta.clone();
            expected.version = pack.meta.version.clone();
            expected == pack.meta
                && pack.files.contains_key("interface.tsv")
                && ["global/", "module/"]
                    .iter()
                    .all(|prefix| pack.files.keys().any(|name| name.starts_with(prefix)))
        });
        ensure!(recognised, "unrecognised Spanish replacement pack");
        if cancelled() || game_running(&self.root) || fresh.choice() != choice {
            return Ok(());
        }
        if automatic {
            fresh.select("es")?;
        }
        ensure!(
            fresh.choice() == "es" && fresh.active() == "es",
            "Spanish selection was not saved"
        );

        let old = directory(&self.root, LEGACY)?;
        let files = ["global.dat", "module.dat", "ready"];
        for file in files {
            match old.join(file).symlink_metadata() {
                Err(e) if file != "ready" && e.kind() == io::ErrorKind::NotFound => (),
                other => ensure!(
                    other.is_ok_and(|m| m.is_file()),
                    "unsafe legacy Spanish file: {file}"
                ),
            }
        }
        // Keep the marker until both archives are gone so a locked file can
        // be retried on the next launch. Leave unrelated user files intact.
        for file in files {
            if let Err(e) = fs::remove_file(old.join(file)) {
                if e.kind() != io::ErrorKind::NotFound {
                    return Err(e.into());
                }
            }
        }
        if fs::read_dir(&old)?.next().is_none() {
            fs::remove_dir(old)?;
        }
        Ok(())
    }

    fn active(&self) -> String {
        if let Some(lang) = &self.language_override {
            return lang.clone();
        }
        let mut locale = self.choice();
        if locale == "auto" && self.legacy {
            locale = "es".into();
        }
        if valid_locale(&locale)
            && self
                .local(&locale)
                .is_ok_and(|p| self.compatible(&p.meta).is_ok())
        {
            return locale;
        }
        if locale != "off" && self.legacy {
            return "legacy".into();
        }
        String::new()
    }

    fn offer_french(&self, system_language: &str) -> bool {
        system_language == "fr"
            && self.edition == "en"
            && self.language_override.is_none()
            && !self.legacy_marker
            && self.choice() == "auto"
            && !self.dir.join("declined-fr").exists()
            && !self.dir.join("fr").exists()
            && !self.dir.join("fr.previous").exists()
            && self
                .release_choice("fr")
                .is_some_and(|(_, requirements)| requirements.is_ok())
    }

    fn language(&self) -> String {
        match self.active().as_str() {
            "legacy" => "es".into(),
            "" if self.edition.is_empty() => "en".into(),
            "" => self.edition.clone(),
            other => other.into(),
        }
    }

    fn load_labels(&self) -> String {
        let lang = self.language();
        let mut labels = HashMap::new();
        if valid_locale(&lang)
            && self.active() == lang
            && self.local(&lang).is_ok_and(|m| {
                self.compatible(&m.meta).is_ok() && m.files.contains_key("interface.tsv")
            })
        {
            labels = regular(&self.dir.join(&lang).join("interface.tsv"), 1 << 20)
                .and_then(|b| interface(&b))
                .unwrap_or_default();
        }
        set_labels(&lang, &self.edition, labels);
        lang
    }
}

pub fn pack_environment(root: &Path, cmd: &mut Command) {
    if std::env::var_os(LANGUAGE).is_some() {
        return;
    }
    let engine = read_manifest(root)
        .map(|m| m.version)
        .unwrap_or_else(|_| BUILD_VERSION.into());
    let Ok(mut s) = Store::open(root, &engine) else {
        return;
    };
    s.cache();
    let locale = s.active();
    if locale == "legacy" {
        return;
    }
    cmd.env(LANGUAGE, if locale.is_empty() { "off" } else { &locale });
    if std::env::var_os(ENCODING).is_none() && valid_locale(&locale) {
        if let Ok(pack) = s.local(&locale) {
            if pack
                .files
                .keys()
                .any(|n| n.starts_with("global/") || n.starts_with("module/"))
            {
                cmd.env(ENCODING, &pack.meta.encoding);
            }
        }
    }
}

impl App {
    pub fn prepare_packs(&self) {
        let engine = self.snapshot().installed;
        if let Ok(s) = Store::open(&self.root, &engine) {
            if let Err(e) = s.migrate_spanish(&|| self.stopped()) {
                self.record(format!("Spanish migration: {e:#}"));
            }
        }
        if let Ok(mut s) = Store::open(&self.root, &engine) {
            s.catalogue_url = self.source.get().map(|source| source.catalogue.clone());
            s.cache();
            if !self.stopped()
                && !self.phase().preparation_failed()
                && s.offer_french(&crate::platform::system_language())
                && !game_running(&self.root)
            {
                self.prompt_french_pack(&mut s);
            } else {
                self.update_selected_pack(&mut s, &|| self.cancelled());
            }
            let lang = s.load_labels();
            self.set(|v| {
                v.pack.language = lang;
                v.pack.update_picker(&s, false);
            });
        }
    }

    fn prompt_french_pack(&self, store: &mut Store) {
        let previous = self.phase();
        let mut view = self.state.lock().unwrap();
        view.pack.open = false;
        view.pack.language = "fr".into();
        view.phase = Phase::OfferFrenchPack;
        let view = self
            .changed
            .wait_while(view, |v| {
                v.phase == Phase::OfferFrenchPack && !self.stopped()
            })
            .unwrap();
        let choice = view.phase;
        drop(view);
        match choice {
            Phase::FrenchPackChoice(true) => {
                let result = store.choose_game_language("fr", true, &|| self.stopped(), || true);
                store.cache();
                if let Err(e) = result {
                    self.record(format!("French language pack: {e:#}"));
                    self.set_phase(Phase::FrenchPackFailed);
                    return;
                }
            }
            Phase::FrenchPackChoice(false) => {
                if let Err(e) = store.write("declined-fr", b"1\n") {
                    self.record(format!("French pack preference: {e:#}"));
                }
            }
            _ => {} // Closing an unanswered prompt leaves the choice open.
        }
        self.set_phase(previous);
    }

    fn update_selected_pack(&self, s: &mut Store, cancelled: &dyn Fn() -> bool) {
        let phase = self.phase();
        if cancelled()
            || !matches!(phase, Phase::Updated | Phase::Current)
            || s.language_override.is_some()
        {
            return;
        }
        // Use the choice, even if a new game version has outgrown the pack.
        let choice = s.choice();
        let locale = if choice == "auto" && s.legacy {
            "es"
        } else {
            &choice
        };
        if s.releases(locale).next().is_none() || game_running(&self.root) {
            return;
        }
        let Ok(current) = s.local(locale) else {
            return;
        };
        self.set_phase(Phase::CheckingPacks);
        let started = Instant::now();
        let check = s.refresh(5, cancelled);
        if !cancelled() {
            if let Err(err) = check {
                self.log(format!(
                    "language catalogue check locale={locale} revision={}: {err:#}",
                    s.catalogue.revision
                ));
            }
            if let Some((next, _)) = s.release_choice(locale).filter(|(p, requirements)| {
                requirements.is_ok()
                    && newer(&current.meta.version, &p.meta.version)
                    && s.choice() == choice
                    && !game_running(&self.root)
            }) {
                let to = next.meta.version.clone();
                let from = &current.meta.version;
                s.checked = None;
                let result = s.download(locale, cancelled);
                s.cache();
                let info = format!(
                    "locale={locale} from={from} to={to} elapsed_ms={}",
                    started.elapsed().as_millis()
                );
                match result {
                    Ok(()) => self.log(format!("language updated {info}")),
                    Err(err) => self.log(format!("language update failed {info}: {err:#}")),
                }
            }
        }
        self.set_phase(phase);
    }
}
