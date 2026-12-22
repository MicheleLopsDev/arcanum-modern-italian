use crate::{
    has_game_archive, load_preferences, packs::pack_environment, App, GAME, LAUNCHER,
    TRANSACTION_DIR,
};
use anyhow::{ensure, Context, Result};
use sha2::{Digest, Sha256};
use std::{
    env, fs, io,
    path::{Path, PathBuf},
    process::Command,
    thread,
    time::Instant,
};

#[cfg_attr(windows, path = "platform_windows.rs")]
#[cfg_attr(unix, path = "platform_unix.rs")]
mod native;
pub use native::{game_running, instance, restart_launcher, system_language};

pub fn run() -> Result<()> {
    let result = entry();
    #[cfg(windows)]
    if let Err(error) = &result {
        native::message(&format!("{error:#}"));
    }
    result
}

fn entry() -> Result<()> {
    let exe = env::current_exe()?.canonicalize()?;
    let root = exe.parent().context("missing launcher directory")?;
    let mut args: Vec<_> = env::args().skip(1).collect();
    if args.len() >= 3 && args[0] == "--launcher-redirect-parent" && args[2] == "--" {
        native::wait_for_parent(&args[1])?;
        args.drain(..3);
    }
    let preview = args.first().is_some_and(|s| s == "--launcher-preview");
    #[cfg(windows)]
    let root = if preview {
        native::normal_path(root)
    } else if args.len() >= 4 && args[0] == "--launcher-worker" && args[3] == "--" {
        native::wait_for_parent(&args[2])?;
        let root = PathBuf::from(&args[1]);
        args.drain(..4);
        root
    } else {
        return native::bootstrap(&exe, &native::normal_path(root), &args);
    };
    #[cfg(unix)]
    let root = if cfg!(target_os = "macos") && root.ends_with("MacOS") {
        root.ancestors()
            .nth(3)
            .context("invalid app bundle")?
            .to_owned()
    } else {
        root.to_owned()
    };
    let _guard = instance(&root)?;
    if !preview {
        let diagnostic = if cfg!(windows) {
            "Place the complete Renaissance package in your Arcanum game folder.\nPlacez Renaissance dans le dossier de votre jeu Arcanum."
        } else {
            "Extract the complete Renaissance package beside arcanum1.dat."
        };
        ensure!(
            has_game_archive(&root)
                && (root.join(GAME).exists() || root.join(TRANSACTION_DIR).exists()),
            "{diagnostic}"
        );
    }
    #[cfg(unix)]
    ensure!(!game_running(&root), "Close Arcanum Renaissance first.");
    let mut prefs = load_preferences(&root);
    if preview {
        #[cfg(windows)]
        if let Some(lang @ ("en" | "es" | "fr")) = args.get(1).map(String::as_str) {
            prefs.language = lang.to_owned();
        }
        args.clear();
        prefs.auto_play = false;
    }
    App::new(root, args, preview).run_launcher(prefs)
}

fn game_command(root: &Path, args: &[String]) -> Command {
    let mut command = Command::new(root.join(GAME));
    command.current_dir(root).args(args);
    pack_environment(root, &mut command);
    if args.iter().any(|arg| arg == "-window") {
        command.env("ARCANUM_IGNORE_DISPLAY_SETTINGS", "1");
    }
    command
}

pub fn run_game(root: &Path, args: &[String]) -> Result<()> {
    native::execute(root, game_command(root, args))
}

#[cfg(target_os = "linux")]
pub(crate) use native::software;
#[cfg(windows)]
pub(crate) use native::open_url;

#[cfg(test)]
mod tests {
    #[test]
    fn instance_lock_per_installation() -> anyhow::Result<()> {
        let first = tempfile::tempdir()?;
        let second = tempfile::tempdir()?;
        let guard = super::instance(first.path())?;
        assert!(super::instance(first.path()).is_err());
        assert!(super::instance(second.path()).is_ok());
        drop(guard);
        assert!(super::instance(first.path()).is_ok());
        Ok(())
    }
}
