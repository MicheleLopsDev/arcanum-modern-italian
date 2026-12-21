use super::*;
use crate::text::ui_language;
use std::os::unix::{
    ffi::OsStrExt,
    fs::{DirBuilderExt, OpenOptionsExt},
    io::AsRawFd,
    process::{CommandExt, ExitStatusExt},
};
use std::process::ExitStatus;
use std::time::Duration;

fn setting(key: &str) -> String {
    env::var(key).unwrap_or_default()
}

pub fn system_language() -> String {
    #[cfg(target_os = "macos")]
    if let Ok(out) = Command::new("/usr/bin/defaults")
        .args(["read", "-g", "AppleLanguages"])
        .output()
    {
        if out.status.success() {
            if let Some(first) = String::from_utf8_lossy(&out.stdout)
                .split(['(', ')', '\n', '\t', ' ', '"', ','])
                .find(|s| !s.is_empty())
            {
                return ui_language(first);
            }
        }
    }
    for key in ["LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"] {
        let value = setting(key);
        if !value.is_empty() {
            return ui_language(&value);
        }
    }
    "en".into()
}

pub struct Instance(fs::File);

impl Drop for Instance {
    fn drop(&mut self) {
        // A child spawned concurrently can retain a duplicate until exec.
        // SAFETY: the guard still owns the open descriptor.
        unsafe { libc::flock(self.0.as_raw_fd(), libc::LOCK_UN) };
    }
}

pub fn instance(root: &Path) -> Result<Instance> {
    #[cfg(target_os = "macos")]
    let cache =
        PathBuf::from(env::var_os("HOME").context("HOME unavailable")?).join("Library/Caches");
    #[cfg(not(target_os = "macos"))]
    let cache = env::var_os("XDG_CACHE_HOME")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .or_else(|| env::var_os("HOME").map(|h| PathBuf::from(h).join(".cache")))
        .context("cache directory unavailable")?;
    let dir = cache.join("ArcanumRenaissance");
    fs::DirBuilder::new()
        .mode(0o700)
        .recursive(true)
        .create(&dir)?;
    let hash = Sha256::digest(root.as_os_str().as_bytes());
    let path = dir.join(format!("launcher-{}.lock", hex::encode(&hash[..16])));
    let file = fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .mode(0o600)
        .open(path)?;
    ensure!(
        unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } == 0,
        "Arcanum Renaissance is already running"
    );
    Ok(Instance(file))
}

pub fn game_running(root: &Path) -> bool {
    let target = root.join(GAME);
    if cfg!(target_os = "linux") {
        return fs::read_dir("/proc")
            .into_iter()
            .flatten()
            .flatten()
            .any(|entry| {
                if entry.file_name().to_string_lossy().parse::<u32>().is_err() {
                    return false;
                }
                fs::read_link(entry.path().join("exe")).is_ok_and(|exe| {
                    let name = exe.as_os_str().as_bytes();
                    name.strip_suffix(b" (deleted)").unwrap_or(name)
                        == target.as_os_str().as_bytes()
                })
            });
    }
    match Command::new("/bin/ps").args(["-axo", "comm="]).output() {
        Ok(out) if out.status.success() => String::from_utf8_lossy(&out.stdout)
            .lines()
            .any(|line| line.trim() == target.to_string_lossy()),
        _ => true,
    }
}

pub(super) fn wait_for_parent(value: &str) -> Result<()> {
    let pid = value
        .parse::<i32>()
        .ok()
        .filter(|n| *n > 0)
        .context("invalid launcher parent")?;
    let start = Instant::now();
    while unsafe { libc::kill(pid, 0) } == 0 && start.elapsed() < Duration::from_secs(15) {
        thread::sleep(Duration::from_millis(20));
    }
    Ok(())
}

pub fn restart_launcher(root: &Path, args: &[String]) -> Result<()> {
    // exec releases the close-on-exec installation lock.
    Err(Command::new(root.join(LAUNCHER)).args(args).exec().into())
}

pub(crate) fn software(command: &mut Command) {
    command
        .env("SDL_RENDER_DRIVER", "software")
        .env("SDL_VIDEO_DRIVER", "x11")
        .env("SDL_FRAMEBUFFER_ACCELERATION", "0");
}

pub(super) fn execute(root: &Path, command: Command) -> Result<()> {
    run(root, command, &setting("SDL_RENDER_DRIVER"))
}

fn run(root: &Path, mut command: Command, driver: &str) -> Result<()> {
    let auto = cfg!(target_os = "linux") && driver.is_empty();
    if auto {
        command.env("SDL_RENDER_DRIVER", "vulkan");
    } else if cfg!(target_os = "linux") && driver == "software" {
        for (k, v) in [
            ("SDL_VIDEO_DRIVER", "x11"),
            ("SDL_FRAMEBUFFER_ACCELERATION", "0"),
        ] {
            if setting(k).is_empty() {
                command.env(k, v);
            }
        }
    }
    let path = root.join("modern-launch.log");
    let launch = |cmd: &mut Command| -> io::Result<ExitStatus> {
        let log = fs::File::create(&path)?;
        cmd.stdout(log.try_clone()?).stderr(log).status()
    };
    let mut status = launch(&mut command)?;
    if auto && (status.code() == Some(139) || status.signal() == Some(libc::SIGSEGV)) {
        let log = fs::read(&path).unwrap_or_default();
        if !String::from_utf8_lossy(&log).contains("Arcanum Modern: startup complete") {
            if let Ok(mut saved) = fs::OpenOptions::new()
                .create(true)
                .truncate(true)
                .write(true)
                .mode(0o600)
                .open(root.join("modern-launch-vulkan.log"))
            {
                use io::Write;
                let _ = saved.write_all(&log);
            }
            software(&mut command);
            status = launch(&mut command)?;
        }
    }
    ensure!(status.success(), "{status}");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    fn executable(path: &Path, data: impl AsRef<[u8]>) -> Result<()> {
        fs::create_dir_all(path.parent().unwrap())?;
        fs::write(path, data)?;
        fs::set_permissions(path, fs::Permissions::from_mode(0o755))?;
        Ok(())
    }

    #[test]
    fn lock_lifetime_is_independent_of_inherited_descriptors() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let guard = instance(dir.path())?;
        let inherited = guard.0.try_clone()?;
        assert!(instance(dir.path()).is_err());
        drop(guard);
        let _next = instance(dir.path())?;
        drop(inherited);
        Ok(())
    }

    // Limit this to the fixture launcher: a transient busy executable may fail
    // before spawn. Never repeat a child exit or any other I/O error.
    fn retry_archive_exec<T>(mut run: impl FnMut() -> io::Result<T>) -> io::Result<T> {
        for _ in 0..2 {
            match run() {
                Err(err) if err.raw_os_error() == Some(libc::ETXTBSY) => {
                    thread::sleep(Duration::from_millis(10));
                }
                result => return result,
            }
        }
        run()
    }

    #[test]
    fn archive_exec_retries_only_transient_busy() {
        let mut calls = 0;
        let result = retry_archive_exec(|| {
            calls += 1;
            if calls == 1 {
                Err(io::Error::from_raw_os_error(libc::ETXTBSY))
            } else {
                Ok(42)
            }
        });
        assert_eq!(result.unwrap(), 42);
        assert_eq!(calls, 2);

        for (errno, expected_calls) in [(libc::ETXTBSY, 3), (libc::ENOENT, 1)] {
            let mut calls = 0;
            let result = retry_archive_exec(|| {
                calls += 1;
                Err::<(), _>(io::Error::from_raw_os_error(errno))
            });
            assert_eq!(result.unwrap_err().raw_os_error(), Some(errno));
            assert_eq!(calls, expected_calls);
        }
    }

    #[test]
    fn native_archive_detection() -> Result<()> {
        let data = if let Some(binary) = env::var_os("RENAISSANCE_LAUNCHER_BINARY") {
            fs::read(binary)?
        } else if let Some(archive) = env::var_os("RENAISSANCE_LAUNCHER_PACKAGE") {
            use io::Read;
            let mut archive = crate::open_zip(fs::File::open(archive)?, 100_000)?;
            let mut bytes = Vec::new();
            archive.by_name(LAUNCHER)?.read_to_end(&mut bytes)?;
            bytes
        } else {
            return Ok(());
        };
        for name in [
            "",
            "arcanum1.dat",
            "Arcanum1.dat",
            "ARCANUM1.DAT",
            "aRcAnUm1.DaT",
        ] {
            let tmp = tempfile::tempdir()?;
            let root = tmp.path();
            executable(&root.join(LAUNCHER), &data)?;
            executable(&root.join(GAME), "unused")?;
            if !name.is_empty() {
                fs::write(root.join(name), "fixture")?;
            }
            executable(
                &root.join("ArcanumModern/launcher/renaissance-launcher-ui"),
                "#!/bin/sh\nprintf reached > helper-reached\n",
            )?;
            let mut launcher = Command::new(root.join(LAUNCHER));
            launcher
                .env("XDG_CACHE_HOME", root)
                .env("HOME", root)
                .env("HTTPS_PROXY", "http://127.0.0.1:1")
                .env("NO_PROXY", "");
            let out = retry_archive_exec(|| launcher.output())?;
            let err = String::from_utf8_lossy(&out.stderr);
            assert!(out.status.success(), "{err}");
            assert_eq!(
                root.join("helper-reached").exists(),
                !name.is_empty(),
                "{name}: {err}"
            );
            if name.is_empty() {
                assert!(err.contains("arcanum1.dat"), "{err}");
            }
        }
        Ok(())
    }

    #[test]
    fn game_handoff_and_recovery() -> Result<()> {
        for crash in [true, false] {
            let tmp = tempfile::tempdir()?;
            let root = tmp.path().canonicalize()?;
            let mut script=String::from("#!/bin/sh\nprintf '%s\\n' \"$PWD\" \"$@\" \"$ARCANUM_IGNORE_DISPLAY_SETTINGS\" >> launched\n");
            if crash && cfg!(target_os = "linux") {
                script.push_str("if [ \"$SDL_RENDER_DRIVER\" = vulkan ]; then exit 139; fi\n");
            }
            executable(&root.join(GAME), script)?;
            let mut cmd = game_command(
                &root,
                &[
                    "--renaissance-launcher".into(),
                    "-window".into(),
                    "argument é with spaces".into(),
                ],
            );
            cmd.env("SDL_RENDER_DRIVER", "");
            run(&root, cmd, "")?;
            let want = format!(
                "{}\n--renaissance-launcher\n-window\nargument é with spaces\n1\n",
                root.display()
            );
            let attempts = if crash && cfg!(target_os = "linux") {
                2
            } else {
                1
            };
            assert_eq!(
                fs::read_to_string(root.join("launched"))?,
                want.repeat(attempts)
            );
        }
        Ok(())
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn renderer_fallback_conditions() -> Result<()> {
        for (mode, driver, calls, success) in [
            ("crash", "", 2, true),
            ("ready", "", 1, false),
            ("error", "", 1, false),
            ("ok", "", 1, true),
            ("crash", "vulkan", 1, false),
            ("ok", "software", 1, true),
            ("both", "", 2, false),
        ] {
            let tmp = tempfile::tempdir()?;
            let root = tmp.path();
            executable(
                &root.join(GAME),
                r#"#!/bin/sh
ulimit -c 0
echo "$SDL_RENDER_DRIVER" >> attempts
if [ "$SDL_RENDER_DRIVER" = software ] && [ "$TEST_MODE" != both ]; then exit 0; fi
case "$TEST_MODE" in
ready) echo 'Arcanum Modern: startup complete'; kill -SEGV $$ ;;
crash|both) kill -SEGV $$ ;;
error) exit 24 ;;
esac
"#,
            )?;
            let mut cmd = game_command(root, &[]);
            cmd.env("SDL_RENDER_DRIVER", driver).env("TEST_MODE", mode);
            assert_eq!(run(root, cmd, driver).is_ok(), success, "{mode}");
            assert_eq!(
                fs::read_to_string(root.join("attempts"))?.lines().count(),
                calls
            );
            assert_eq!(root.join("modern-launch-vulkan.log").exists(), calls == 2);
        }
        Ok(())
    }
}
