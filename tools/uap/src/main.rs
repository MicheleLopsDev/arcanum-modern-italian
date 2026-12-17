mod archive;
mod backup;
mod download;
mod hotfix;
mod localize;
#[cfg(test)]
mod tests;

use anyhow::{bail, ensure, Context, Result};
use archive::{archive_set, find_case, game_dat, optional_case, read_resource, Archive};
use backup::{backup_saves, Files, RESTORE};
use hotfix::{Base, Hotfix};
use renaissance_desktop::desktop_fs::{mkdir, write_private};
use renaissance_desktop::uap_protocol::{Mode, Offer};
use serde::Deserialize;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

struct Work(PathBuf);
impl Work {
    fn progress(&self, phase: &str, value: usize) {
        let text = format!("{phase} {value}\n");
        print!("{text}");
        let tmp = self.0.join("progress.new");
        if write_private(&tmp, text).is_ok() {
            let _ = fs::rename(tmp, self.0.join("progress"));
        }
    }
}

#[derive(Deserialize, Default)]
#[serde(rename_all = "camelCase")]
struct Catalog {
    steam_english_art: Files,
    original: Files,
    patch: Files,
}

impl Catalog {
    fn load() -> Result<Self> {
        Ok(serde_json::from_slice(include_bytes!(
            "../data/catalog.json"
        ))?)
    }

    fn check_layout(&self, game: &Path) -> Result<()> {
        for entry in fs::read_dir(game)? {
            let name = entry?.file_name().to_string_lossy().to_lowercase();
            ensure!(
                !game_dat(&name) || self.original.contains_key(&name),
                "additional game archive: {name}"
            );
        }
        for entry in fs::read_dir(find_case(game, "modules")?)? {
            let entry = entry?;
            let name = entry.file_name().to_string_lossy().to_lowercase();
            if name.contains(".patch") && name != "arcanum.patch0" {
                let archive = Archive::open(entry.path())?;
                ensure!(
                    name.ends_with(".patch9") && archive.names().all(|n| n.starts_with("townmap/")),
                    "additional module patch: {name}"
                );
            }
        }
        Ok(())
    }

    fn check_originals(&self, game: &Path) -> Result<()> {
        for (name, want) in &self.original {
            want.verify(&find_case(game, name)?)?;
        }
        Ok(())
    }

    fn edition(&self, game: &Path) -> Result<&'static str> {
        self.check_layout(game)?;
        if self.check_originals(game).is_ok() {
            return Ok("fr");
        }
        // Steam's English depot uses a distinct pair of shared art archives.
        // Match the complete pair, then check English text with loose-file precedence.
        let first = fs::metadata(find_case(game, "arcanum1.dat")?)?;
        let art = if self
            .steam_english_art
            .get("arcanum1.dat")
            .is_some_and(|s| s.size == first.len())
        {
            &self.steam_english_art
        } else {
            &self.original
        };
        for name in self.original.keys() {
            let path = find_case(game, name)?;
            if matches!(name.as_str(), "arcanum1.dat" | "arcanum2.dat") {
                art.get(name)
                    .context("incomplete art pair")?
                    .verify(&path)?;
            }
            ensure!(
                Archive::open(path)?.names().next().is_some(),
                "empty game archive: {name}"
            );
        }
        let mut raw = read_resource(&archive_set(game)?, "mes/intgame.mes")?;
        if let Some(path) = optional_case(game, "data/mes/intgame.mes")? {
            raw = fs::read(path)?;
        }
        ensure!(
            localize::english_interface(&raw),
            "unrecognized English game text"
        );
        Ok("en")
    }
}

fn overlay_version(language: &str) -> String {
    format!("2.0.2-{language}-1")
}

fn overlay_ready(game: &Path, language: &str) -> bool {
    fs::read_to_string(game.join(format!("modern-ui/uap-{language}/active/ready")))
        .is_ok_and(|s| s == overlay_version(language) + "\n")
}

fn prepare(game: &Path, work: &Work, c: &Catalog, language: &str, args: &Args) -> Result<()> {
    let edition = c.edition(game)?;
    ensure!(edition == language, "game language changed: {edition}");
    let active = work.0.join("active");
    ensure!(
        !active.try_exists()?,
        "an active UAP overlay already exists"
    );
    let stage = tempfile::Builder::new()
        .prefix("stage-")
        .tempdir_in(&work.0)?;
    let installer = if let Some(path) = &args.installer {
        path.clone()
    } else {
        let path = stage.path().join(download::INSTALLER);
        work.progress("download", 0);
        download::download_installer(&path, work)?;
        path
    };
    work.progress("verify", 0);
    download::fingerprint().verify(&installer)?;
    work.progress("extract", 0);
    let unpack = stage.path().join("unpacked");
    let seven =
        std::env::current_exe()?.with_file_name(if cfg!(windows) { "7z.exe" } else { "7zz" });
    let mut command = Command::new(seven);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW, like the launcher.
    }
    let status = command
        .args(["x", "-y"])
        .arg(format!("-o{}", unpack.display()))
        .arg(installer)
        .status()
        .context("UAP extraction failed")?;
    ensure!(status.success(), "UAP extraction failed: {status}");
    let overlay = stage.path().join("overlay");
    mkdir(&overlay)?;
    for (i, (name, want)) in c.patch.iter().enumerate() {
        let source = find_case(&unpack, name)?;
        let target = if name.contains('/') {
            overlay.join(name)
        } else {
            overlay.join("global").join(name)
        };
        want.copy_verified(&source, &target)?;
        work.progress("files", (i + 1) * 100 / c.patch.len());
    }
    if language == "fr" {
        work.progress("translate", 0);
        localize::build_french(game, &unpack, &overlay)?;
    }
    let base = Base::inspect(game, Some((&overlay, language)), c)?;
    base.build(
        game,
        &base.destination,
        args.downloads.as_deref(),
        work,
        c,
        &Hotfix::load()?,
    )?;
    work.progress("backup", 0);
    let backup = backup_saves(game, RESTORE)?;
    hotfix::finish(&base.destination, language, &backup)?;
    println!("Verified save backup: {}", backup.display());
    #[derive(serde::Serialize)]
    struct Overlay {
        version: String,
        backup: PathBuf,
    }
    let metadata = Overlay {
        version: overlay_version(language),
        backup,
    };
    write_private(
        &overlay.join("manifest.json"),
        serde_json::to_vec_pretty(&metadata)?,
    )?;
    write_private(&overlay.join("ready"), metadata.version + "\n")?;
    fs::rename(overlay, active)?;
    work.progress("ready", 100);
    Ok(())
}

struct Args {
    game: PathBuf,
    mode: String,
    language: String,
    downloads: Option<PathBuf>,
    installer: Option<PathBuf>,
    extracted: PathBuf,
    output: PathBuf,
}

fn usage() {
    let exe = std::env::args_os()
        .next()
        .unwrap_or_else(|| "uap-helper".into());
    eprintln!(
        "Usage of {}:
  -extracted string
    \tExtracted UAP directory for localization checks
  -game string
    \tInstalled game directory (default \".\")
  -hotfix-downloads string
    \tDirectory with the CE hotfix ZIP or both extracted archives (offline installation)
  -installer string
    \tOptional local UAP installer
  -language string
    \tauto, fr or en (default \"auto\")
  -mode string
    \tprobe, install, decline, install-hotfix, decline-hotfix, localize (default \"probe\")
  -output string
    \tLocalization check output directory",
        exe.to_string_lossy()
    );
}

impl Args {
    fn parse(mut args: impl Iterator<Item = String>) -> Result<Option<Self>> {
        let mut result = Self {
            game: ".".into(),
            mode: Mode::Probe.as_str().into(),
            language: "auto".into(),
            downloads: None,
            installer: None,
            extracted: PathBuf::new(),
            output: PathBuf::new(),
        };
        while let Some(arg) = args.next() {
            if !arg.starts_with('-') || arg == "-" || arg == "--" {
                break;
            }
            let flag = arg.strip_prefix("--").unwrap_or(&arg[1..]);
            ensure!(!flag.starts_with(['-', '=']), "bad flag syntax: {arg}");
            let (flag, value) = flag
                .split_once('=')
                .map_or((flag, None), |(key, value)| (key, Some(value.to_owned())));
            if matches!(flag, "help" | "h") {
                return Ok(None);
            }
            let next = || {
                value
                    .or_else(|| args.next())
                    .with_context(|| format!("flag needs an argument: -{flag}"))
            };
            let optional_path = |value: String| (!value.is_empty()).then(|| PathBuf::from(value));
            match flag {
                "game" => result.game = next()?.into(),
                "mode" => result.mode = next()?,
                "language" => result.language = next()?,
                "hotfix-downloads" => result.downloads = optional_path(next()?),
                "installer" => result.installer = optional_path(next()?),
                "extracted" => result.extracted = next()?.into(),
                "output" => result.output = next()?.into(),
                _ => bail!("flag provided but not defined: -{flag}"),
            }
        }
        Ok(Some(result))
    }
}

fn run(args: Args) -> Result<u8> {
    let game = std::path::absolute(if args.game.as_os_str().is_empty() {
        Path::new(".")
    } else {
        &args.game
    })?;
    let c = Catalog::load()?;
    let mode = Mode::parse(&args.mode);
    let requested = args.language.as_str();
    ensure!(
        matches!(requested, "fr" | "en" | "auto"),
        "unsupported language"
    );
    // Hotfixes always use the language of the active UAP installation.
    let language = match mode {
        Some(Mode::Probe)
            if find_case(&game, "Arcanum5.dat").is_ok()
                || overlay_ready(&game, "fr")
                || overlay_ready(&game, "en") =>
        {
            let offer = Base::probe(&game, &c).unwrap_or_else(|e| {
                println!("Hotfix not offered: {e:#}");
                None
            });
            return Ok(offer.map_or(0, Offer::code));
        }
        Some(Mode::InstallHotfix) => {
            Base::inspect(&game, None, &c)?.install(&game, &c, args.downloads.as_deref())?;
            return Ok(0);
        }
        Some(Mode::DeclineHotfix) => {
            Base::inspect(&game, None, &c)?.decline(&game)?;
            return Ok(0);
        }
        _ if requested != "auto" => requested,
        _ => match c.edition(&game) {
            Ok(edition) => edition,
            Err(e) => {
                println!("UAP not offered: {e:#}");
                return Ok(u8::from(mode != Some(Mode::Probe)));
            }
        },
    };
    let work = Work(game.join(format!("modern-ui/uap-{language}")));
    if mode == Some(Mode::Probe) && fs::read(work.0.join("choice")).is_ok_and(|b| b == b"no\n") {
        return Ok(0);
    }
    mkdir(&work.0)?;
    let result = match mode {
        Some(Mode::Probe) => {
            if requested != "auto" && c.edition(&game).ok() != Some(language) {
                return Ok(0);
            }
            let offer = if language == "en" {
                Offer::English
            } else {
                Offer::French
            };
            return Ok(offer.code());
        }
        Some(Mode::Decline) => write_private(&work.0.join("choice"), b"no\n"),
        Some(Mode::Install) => prepare(&game, &work, &c, language, &args),
        Some(Mode::Localize) => mkdir(&args.output)
            .and_then(|_| localize::build_french(&game, &args.extracted, &args.output)),
        _ => Err(anyhow::anyhow!("unknown mode: {}", args.mode)),
    };
    result.inspect_err(|_| work.progress("failed", 0))?;
    Ok(0)
}

fn main() -> ExitCode {
    match Args::parse(std::env::args().skip(1)) {
        Err(e) => {
            eprintln!("{e}");
            usage();
            ExitCode::from(2)
        }
        Ok(None) => {
            usage();
            ExitCode::SUCCESS
        }
        Ok(Some(args)) => match run(args) {
            Ok(code) => ExitCode::from(code),
            Err(e) => {
                eprintln!("{e:#}");
                ExitCode::FAILURE
            }
        },
    }
}
