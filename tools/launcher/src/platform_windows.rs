use super::*;
use crate::process_log::ProcessLog;
use std::{
    process::{self, Stdio},
    ptr::null,
};
use windows_sys::Win32::{
    Foundation::{CloseHandle, GetLastError, ERROR_ALREADY_EXISTS, HANDLE, INVALID_HANDLE_VALUE},
    Globalization::GetUserDefaultUILanguage,
    System::{Diagnostics::ToolHelp::*, Threading::*},
    UI::WindowsAndMessaging::{MessageBoxW, MB_ICONERROR},
};

pub(super) fn message(text: &str) {
    let text = wide(text);
    unsafe {
        MessageBoxW(
            std::ptr::null_mut(),
            text.as_ptr(),
            wide("Arcanum Renaissance").as_ptr(),
            MB_ICONERROR,
        );
    }
}
pub(crate) fn open_url(url: &str) {
    use windows_sys::Win32::UI::{Shell::ShellExecuteW, WindowsAndMessaging::SW_SHOWNORMAL};
    unsafe {
        ShellExecuteW(std::ptr::null_mut(), wide("open").as_ptr(), wide(url).as_ptr(),
            null(), null(), SW_SHOWNORMAL);
    }
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().filter(|n| *n != 0).chain([0]).collect()
}
pub fn system_language() -> String {
    primary_language(unsafe { GetUserDefaultUILanguage() }).into()
}

fn primary_language(id: u16) -> &'static str {
    match id & 0x3ff {
        0x0a => "es",
        0x0c => "fr",
        _ => "en",
    }
}

// canonicalize returns extended Windows paths. Keep the existing installation
// identity for the mutex, cached worker, process checks and external helpers.
pub(super) fn normal_path(root: &Path) -> PathBuf {
    let name = root.to_string_lossy();
    if let Some(unc) = name.strip_prefix(r"\\?\UNC\") {
        return PathBuf::from(format!(r"\\{unc}"));
    }
    PathBuf::from(name.strip_prefix(r"\\?\").unwrap_or(&name))
}
fn installation_id(root: &Path) -> String {
    let hash = Sha256::digest(root.to_string_lossy().to_lowercase().as_bytes());
    hex::encode(&hash[..16])
}

struct Handle(HANDLE);
impl Drop for Handle {
    fn drop(&mut self) {
        unsafe {
            CloseHandle(self.0);
        }
    }
}

pub fn instance(root: &Path) -> Result<impl Drop> {
    let name = wide(&format!(
        r"Local\ArcanumRenaissanceLauncher-{}",
        installation_id(root)
    ));
    unsafe {
        let mutex = CreateMutexW(null(), 0, name.as_ptr());
        if mutex.is_null() {
            return Err(io::Error::last_os_error().into());
        }
        let guard = Handle(mutex);
        ensure!(
            GetLastError() != ERROR_ALREADY_EXISTS,
            "Arcanum Renaissance is already running. / Arcanum Renaissance est déjà lancé."
        );
        Ok(guard)
    }
}

pub fn game_running(root: &Path) -> bool {
    // Match the executable path, so other installations stay independent.
    let target = root.join(GAME).to_string_lossy().to_lowercase();
    unsafe {
        let handle = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if handle == INVALID_HANDLE_VALUE {
            return true;
        }
        let snapshot = Handle(handle);
        let mut entry: PROCESSENTRY32W = std::mem::zeroed();
        entry.dwSize = std::mem::size_of_val(&entry) as u32;
        let mut found = Process32FirstW(snapshot.0, &mut entry);
        while found != 0 {
            let end = entry
                .szExeFile
                .iter()
                .position(|c| *c == 0)
                .unwrap_or(entry.szExeFile.len());
            if String::from_utf16_lossy(&entry.szExeFile[..end]).eq_ignore_ascii_case(GAME) {
                let process =
                    OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, entry.th32ProcessID);
                if process.is_null() {
                    return true;
                }
                let process = Handle(process);
                let mut buf = vec![0u16; 32768];
                let mut size = buf.len() as u32;
                if QueryFullProcessImageNameW(process.0, 0, buf.as_mut_ptr(), &mut size) == 0
                    || String::from_utf16_lossy(&buf[..size as usize]).to_lowercase() == target
                {
                    return true;
                }
            }
            found = Process32NextW(snapshot.0, &mut entry);
        }
    }
    false
}

pub(super) fn bootstrap(exe: &Path, root: &Path, args: &[String]) -> Result<()> {
    let _guard = instance(root)?;
    ensure!(
        !game_running(root),
        "Close Arcanum Renaissance first. / Fermez d’abord Arcanum Renaissance."
    );
    let dir = PathBuf::from(env::var_os("LOCALAPPDATA").context("cache directory unavailable")?)
        .join("ArcanumRenaissance/launcher");
    fs::create_dir_all(&dir)?;
    let worker = dir.join(format!("{}.exe", installation_id(root)));
    // Close the write handle before starting the private executable.
    let mut temporary = tempfile::Builder::new()
        .prefix("worker-")
        .suffix(".tmp")
        .tempfile_in(&dir)?;
    io::copy(&mut fs::File::open(exe)?, &mut temporary)?;
    temporary.into_temp_path().persist(&worker)?;
    Command::new(worker)
        .arg("--launcher-worker")
        .arg(root)
        .arg(process::id().to_string())
        .arg("--")
        .args(args)
        .current_dir(root)
        .spawn()?;
    Ok(())
}

pub(super) fn wait_for_parent(value: &str) -> Result<()> {
    let pid = value
        .parse::<u32>()
        .ok()
        .filter(|n| *n > 0)
        .context("invalid launcher parent")?;
    unsafe {
        let handle = OpenProcess(PROCESS_SYNCHRONIZE, 0, pid);
        if !handle.is_null() {
            let parent = Handle(handle);
            ensure!(
                WaitForSingleObject(parent.0, 15_000) == 0,
                "previous game process is still running"
            );
        }
    }
    Ok(())
}

pub fn restart_launcher(root: &Path, args: &[String]) -> Result<()> {
    Command::new(root.join(LAUNCHER))
        .arg("--launcher-redirect-parent")
        .arg(process::id().to_string())
        .arg("--")
        .args(args)
        .current_dir(root)
        .spawn()?;
    Ok(())
}

pub(super) fn execute(root: &Path, mut command: Command) -> Result<()> {
    let start = Instant::now();
    let mut log = ProcessLog::new(root, "game-process.log");
    let digest = fs::File::open(root.join(GAME)).and_then(|mut file| {
        let mut sha = Sha256::new();
        io::copy(&mut file, &mut sha)?;
        Ok(hex::encode(sha.finalize()))
    });
    let detail = match digest {
        Ok(hash) => format!("engine_sha256={hash} hash_error=<nil>"),
        Err(e) => format!("engine_sha256= hash_error={e}"),
    };
    log.event("start", &detail);
    let status = (|| -> io::Result<_> {
        let mut child = command
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        log.event("running", &format!("pid={}", child.id()));
        let mut stdout = child.stdout.take().unwrap();
        let mut stderr = child.stderr.take().unwrap();
        thread::scope(|scope| {
            let mut out_log = log.clone();
            let mut err_log = log.clone();
            scope.spawn(move || io::copy(&mut stdout, &mut out_log));
            scope.spawn(move || io::copy(&mut stderr, &mut err_log));
            child.wait()
        })
    })();
    let code = status.as_ref().ok().and_then(|s| s.code()).unwrap_or(-1) as u32;
    let error = match &status {
        Ok(s) if s.success() => "<nil>".into(),
        Ok(s) => s.to_string(),
        Err(e) => e.to_string(),
    };
    log.event(
        "exit",
        &format!(
            "code=0x{code:08x} elapsed_ms={} error={error}",
            start.elapsed().as_millis()
        ),
    );
    let status = status?;
    ensure!(status.success(), "{status}");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{json, Value};
    use std::time::Duration;

    #[test]
    fn french_display_language_is_independent_of_region() {
        for id in [0x040c, 0x080c, 0x0c0c, 0x100c, 0x140c, 0x180c] {
            assert_eq!(primary_language(id), "fr");
        }
        assert_eq!(primary_language(0x1009), "en");
        assert_eq!(primary_language(0x080a), "es");
    }

    // Copied test binaries need to receive real game arguments unchanged,
    // before libtest attempts to parse its own flags.
    #[used]
    #[link_section = ".CRT$XCU"]
    static CHILD: extern "C" fn() = child;

    extern "C" fn child() {
        let Ok(exe) = env::current_exe() else { return };
        let Some(name) = exe.file_name().and_then(|f| f.to_str()) else {
            return;
        };
        let game = name.eq_ignore_ascii_case(GAME)
            && env::var("RENAISSANCE_TEST_GAME").as_deref() == Ok("1");
        let redirect = name.eq_ignore_ascii_case(LAUNCHER)
            && env::var("RENAISSANCE_TEST_REDIRECT").as_deref() == Ok("1");
        if !game && !redirect {
            return;
        }
        let data = json!({
            "Directory":env::current_dir().unwrap(),
            "Args":env::args().skip(1).collect::<Vec<_>>(),
            "Window":env::var("ARCANUM_IGNORE_DISPLAY_SETTINGS").unwrap_or_default(),
        });
        let path = if game {
            "game-started.json"
        } else {
            "redirect-started.json"
        };
        fs::write("child.tmp", data.to_string()).unwrap();
        fs::rename("child.tmp", path).unwrap();
        if game {
            if env::var("RENAISSANCE_TEST_GAME_FAILURE").as_deref() == Ok("1") {
                eprintln!("diagnostic child failure");
                process::exit(-1);
            }
            thread::sleep(Duration::from_millis(800));
        }
        process::exit(0);
    }

    fn wait_started(path: &Path) -> Result<Value> {
        let start = Instant::now();
        while !path.exists() && start.elapsed() < Duration::from_secs(30) {
            thread::sleep(Duration::from_millis(20));
        }
        Ok(serde_json::from_slice(&fs::read(path)?)?)
    }

    #[test]
    fn native_game_handoff() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        let root = tmp.path();
        fs::copy(env::current_exe()?, root.join(GAME))?;
        let args = [
            "--renaissance-launcher",
            "-window",
            "-geometry=1280x720",
            "argument é with spaces",
        ]
        .map(String::from);
        let mut cmd = game_command(root, &args);
        cmd.env("RENAISSANCE_TEST_GAME", "1");
        thread::scope(|scope| -> Result<()> {
            let done = scope.spawn(|| execute(root, cmd));
            let started = wait_started(&root.join("game-started.json"))?;
            assert!(game_running(root));
            assert!(!game_running(tempfile::tempdir()?.path()));
            done.join().unwrap()?;
            assert_eq!(started["Directory"], json!(root));
            assert_eq!(started["Args"], json!(args));
            assert_eq!(started["Window"], "1");
            Ok(())
        })
    }

    #[test]
    fn native_game_failure_log() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        let root = tmp.path();
        fs::copy(env::current_exe()?, root.join(GAME))?;
        let mut cmd = game_command(root, &[]);
        cmd.env("RENAISSANCE_TEST_GAME", "1")
            .env("RENAISSANCE_TEST_GAME_FAILURE", "1");
        assert!(execute(root, cmd).is_err());
        let log = fs::read_to_string(root.join("ArcanumModern/game-process.log"))?;
        for entry in [
            "engine_sha256=",
            "process_running pid=",
            "diagnostic child failure",
            "process_exit code=0xffffffff",
            "elapsed_ms=",
        ] {
            assert!(log.contains(entry), "missing {entry} in {log}");
        }
        Ok(())
    }

    #[test]
    fn native_engine_redirect() -> Result<()> {
        let Some(binary) = env::var_os("RENAISSANCE_ENGINE_BINARY").map(PathBuf::from) else {
            return Ok(());
        };
        let tmp = tempfile::tempdir()?;
        let root = tmp.path();
        let other = tempfile::tempdir()?;
        fs::copy(&binary, root.join(GAME))?;
        let dir = binary.parent().unwrap();
        for dll in ["avformat-62.dll", "avcodec-62.dll", "avutil-60.dll"] {
            fs::copy(dir.join(dll), root.join(dll))
                .or_else(|_| fs::copy(dir.join("../ffmpeg/bin").join(dll), root.join(dll)))?;
        }
        fs::copy(env::current_exe()?, root.join(LAUNCHER))?;
        let args = ["-window", "argument é with spaces"];
        let status = Command::new(root.join(GAME))
            .args(args)
            .current_dir(other.path())
            .env("RENAISSANCE_TEST_REDIRECT", "1")
            .status()?;
        assert!(status.success());
        let path = root.join("redirect-started.json");
        let result = wait_started(&path)?;
        assert_eq!(result["Directory"], json!(root));
        let got = result["Args"].as_array().unwrap();
        assert_eq!(got.len(), 5);
        assert_eq!(got[0], "--launcher-redirect-parent");
        assert_eq!(got[2], "--");
        assert_eq!(json!(&got[3..]), json!(args));
        fs::remove_file(&path)?;
        let status = Command::new(root.join(GAME))
            .args(["--renaissance-launcher", "--check-movies"])
            .current_dir(root)
            .env("RENAISSANCE_TEST_REDIRECT", "1")
            .status()?;
        assert!(status.success());
        assert!(!path.exists());
        Ok(())
    }
}
