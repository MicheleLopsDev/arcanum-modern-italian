#![cfg_attr(all(windows, not(test)), windows_subsystem = "windows")]

use desktop_fs::{mkdir, private_file, write_private};
use renaissance_desktop::{
    desktop_fs,
    uap_protocol::{Mode, Offer},
};

mod install;
mod notes;
use notes::{history_text, release_text, Notes};
mod packs;
mod platform;
mod preparation;
mod process_log;
mod source;
mod text;
mod ui;
mod update;

use anyhow::{ensure, Result};
use install::*;
use platform::game_running;
use serde::{Deserialize, Serialize};
use std::fmt::Display;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Condvar, Mutex,
};
use std::thread;
use std::time::{Duration, Instant};
use text::localized;
use update::*;

const BUILD_VERSION: &str = env!("RENAISSANCE_VERSION");
const LAUNCHER: &str = if cfg!(windows) {
    "renaissance-launcher.exe"
} else {
    "renaissance-launcher"
};
const GAME: &str = if cfg!(windows) {
    "arcanum-modern.exe"
} else if cfg!(target_os = "macos") {
    "Arcanum Modern.app/Contents/MacOS/Arcanum Community Edition"
} else {
    "arcanum-modern"
};
const PLAY: &str = if cfg!(windows) {
    "Play Arcanum Renaissance.bat"
} else if cfg!(target_os = "macos") {
    "Play Arcanum Renaissance.command"
} else {
    "Play Arcanum Renaissance.sh"
};
const TARGET: &str = if cfg!(windows) {
    "windows-x86_64"
} else if cfg!(target_os = "macos") {
    if cfg!(target_arch = "x86_64") {
        "macos-x86_64"
    } else {
        "macos-arm64"
    }
} else {
    "linux-x86_64"
};

fn main() {
    if let Err(e) = platform::run() {
        eprintln!("{e:#}");
    }
}

fn has_game_archive(root: &Path) -> bool {
    root.read_dir()
        .into_iter()
        .flatten()
        .flatten()
        .any(|entry| {
            entry.file_name().eq_ignore_ascii_case("arcanum1.dat") && entry.path().is_file()
        })
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
struct Preferences {
    language: String,
    auto_play: bool,
}
impl Default for Preferences {
    fn default() -> Self {
        Self {
            language: platform::system_language(),
            auto_play: false,
        }
    }
}
fn load_preferences(root: &Path) -> Preferences {
    let mut p: Preferences = fs::read(root.join("modern-ui/launcher.json"))
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_default();
    if !matches!(p.language.as_str(), "fr" | "es") {
        p.language = "en".into();
    }
    p
}
fn save_preferences(root: &Path, p: &Preferences) {
    if let Ok(bytes) = serde_json::to_vec(p) {
        let _ = write_private(&root.join("modern-ui/launcher.json"), bytes);
    }
}

/// The UI and worker share a single transition for each UAP offer.
/// RestartPending belongs to the old process, Updated to its successor.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
enum Phase {
    #[default]
    Checking,
    Downloading,
    Verifying,
    Installing,
    RestartPending,
    Updated,
    Current,
    Skipped,
    Offline,
    UpdateFailed,
    GameRunning,
    RecoveryFailed,
    Probing,
    Awaiting(Offer),
    Preparing(Mode),
    PreparationFailed,
    OfferFrenchPack,
    FrenchPackChoice(bool),
    FrenchPackFailed,
    CheckingPacks,
}

impl Phase {
    fn has_offer(self) -> bool {
        self.offer().is_some() || self == Self::OfferFrenchPack
    }

    fn preparation_failed(self) -> bool {
        matches!(self, Self::PreparationFailed | Self::FrenchPackFailed)
    }

    fn offer(self) -> Option<Offer> {
        if let Self::Awaiting(offer) = self {
            Some(offer)
        } else {
            None
        }
    }

    fn fatal(self) -> bool {
        matches!(self, Self::GameRunning | Self::RecoveryFailed)
    }
}

#[derive(Clone, Default, Debug, PartialEq)]
struct View {
    pack: packs::PackPage,
    phase: Phase,
    percent: i32,
    tag: String,
    notes: Arc<Notes>,
    installed: String,
    ready: bool,
    stage: String,
}

struct App {
    source: std::sync::OnceLock<source::Source>,
    root: PathBuf,
    args: Vec<String>,
    resume: Option<String>,
    preview: bool,
    language: String,
    state: Mutex<View>,
    cancel_update: AtomicBool,
    language_selection: std::sync::atomic::AtomicU8,
    shutdown: AtomicBool,
    changed: Condvar,
    #[cfg(test)]
    responses: std::collections::HashMap<String, Vec<u8>>,
}

// Tests that publish a translation catalogue share this process-wide state.
#[cfg(test)]
static TEST_LABELS: Mutex<()> = Mutex::new(());

impl App {
    fn new(root: PathBuf, mut args: Vec<String>, preview: bool) -> Arc<Self> {
        let resume = if args.len() >= 3 && args[0] == "--launcher-updated" && args[2] == "--" {
            let tag = args[1].clone();
            args.drain(..3);
            Some(tag)
        } else {
            None
        };
        let language = load_preferences(&root).language;
        let mut v = View {
            installed: BUILD_VERSION.into(),
            ..Default::default()
        };
        if preview {
            v.phase = Phase::Downloading;
            v.percent = 64;
            v.tag = "v2.2.1".into();
            v.notes = history_text(&[
                Release::preview(&v.tag, "Feedbacks et historique des cinq dernières versions.".into()),
                Release::preview("v2.2.0", "## Arcanum Renaissance\n\n### Character creation\n- Import a custom portrait, crop it and convert it in game.\n- Create backgrounds with native effects and advanced editing.\n\n### Improvements\n- Various bug fixes not covered by UAP.\n\nRelease notes are displayed in their published language.\n\n### Compatibility\nYour saves, settings and custom content are preserved.\n\n### Installation\nBoth the setup and the ZIP include the Renaissance launcher.\n\n### Credits\nBased on Arcanum Community Edition.".into())
            ]).into();
        } else {
            if let Some(version) = installed_version(&root) {
                v.installed = version;
            }
            let history = load_history(&root);
            if let Some(first) = history.first() {
                v.tag = first.tag_name.clone();
                v.notes = history_text(&history).into();
            } else if let Some(r) = cached_release(&root) {
                v.tag = r.tag_name;
                v.notes = release_text(&r.body).into();
            }
        }
        Arc::new(Self {
            source: Default::default(),
            root,
            args,
            resume,
            preview,
            language,
            state: Mutex::new(v),
            cancel_update: AtomicBool::new(false),
            language_selection: 0.into(),
            shutdown: AtomicBool::new(false),
            changed: Condvar::new(),
            #[cfg(test)]
            responses: Default::default(),
        })
    }
    fn snapshot(&self) -> View {
        self.state.lock().unwrap().clone()
    }
    fn set(&self, f: impl FnOnce(&mut View)) {
        f(&mut self.state.lock().unwrap());
    }
    fn set_phase(&self, phase: Phase) {
        self.set(|v| v.phase = phase);
    }
    fn phase(&self) -> Phase {
        self.state.lock().unwrap().phase
    }
    fn log(&self, msg: impl Display) {
        let now = time::OffsetDateTime::now_utc()
            .format(&time::format_description::well_known::Rfc3339)
            .unwrap_or_default();
        let _ = writeln!(
            process_log::ProcessLog::new(&self.root, "launcher.log"),
            "{now} {msg}"
        );
    }
    fn record(&self, e: impl Display) {
        self.log(format_args!("{e:#}"));
    }
    fn cancel(&self) {
        self.cancel_update.store(true, Ordering::Release);
    }
    fn cancelled(&self) -> bool {
        self.cancel_update.load(Ordering::Acquire)
    }
    fn stopped(&self) -> bool {
        self.shutdown.load(Ordering::Acquire)
    }
    fn stop(&self) {
        self.cancel();
        let _guard = self.state.lock().unwrap();
        self.shutdown.store(true, Ordering::Release);
        self.changed.notify_all();
    }

    fn run(self: &Arc<Self>) {
        self.update();
        if self.phase() == Phase::RestartPending {
            return;
        }
        if !self.phase().fatal() && !self.stopped() {
            if let Err(e) = self.prepare_uap() {
                self.record(e);
                self.set_phase(Phase::PreparationFailed);
            }
            if !self.stopped() {
                self.prepare_packs();
            }
        }
        self.set(|v| v.ready = true);
        if self.snapshot().pack.open {
            self.pack_command("open");
        }
    }

    fn run_launcher(self: &Arc<Self>, p: Preferences) -> Result<()> {
        if self.preview {
            return ui::show_launcher(self, p);
        }
        let shown = thread::scope(|scope| {
            let worker = scope.spawn(|| self.run());
            let shown = ui::show_launcher(self, p);
            self.stop();
            worker
                .join()
                .map(|()| shown)
                .map_err(|_| anyhow::anyhow!("launcher worker failed"))
        })?;
        let v = self.snapshot();
        if v.phase != Phase::RestartPending {
            return shown;
        }
        if let Err(e) = shown {
            self.record(e);
        }
        let mut args = vec![
            "--launcher-updated".into(),
            v.installed.clone(),
            "--".into(),
        ];
        args.extend_from_slice(&self.args);
        platform::restart_launcher(&self.root, &args)
            .inspect_err(|e| self.log(format!("restart failed version={}: {e}", v.installed)))
    }

    fn launch(&self) -> Result<()> {
        if self.preview {
            return Ok(());
        }
        ensure!(
            !game_running(&self.root),
            "Arcanum Renaissance is already running"
        );
        let mut args = vec!["--renaissance-launcher".into()];
        if self.args.is_empty() {
            args.push("-geometry=1280x720".into());
        } else {
            args.extend_from_slice(&self.args);
        }
        platform::run_game(&self.root, &args)
    }
}
