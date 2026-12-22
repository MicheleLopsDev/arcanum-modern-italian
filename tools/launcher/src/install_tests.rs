use super::*;
use std::io::Cursor;
use std::process::Command;
use tempfile::tempdir;
use zip::{write::SimpleFileOptions, ZipWriter};

fn put(root: &Path, name: &str, bytes: impl AsRef<[u8]>) {
    let path = root.join(name);
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, bytes).unwrap();
}

fn fixture(root: &Path, version: &str) -> Manifest {
    let mut m = Manifest {
        version: version.into(),
        target: TARGET.into(),
        launcher_format: 1,
        ..Default::default()
    };
    for name in [GAME, LAUNCHER, PLAY, "modern-ui/Book.ttf"] {
        put(root, name, format!("{version} {name}"));
        m.sha256
            .insert(name.into(), file_hash(&root.join(name)).unwrap());
    }
    put(root, MANIFEST, serde_json::to_vec(&m).unwrap());
    m
}

fn archive(extra: &[(&str, &[u8])], mutate: impl FnOnce(&mut Manifest)) -> Result<Vec<u8>> {
    let tmp = tempdir()?;
    let root = tmp.path();
    let mut m = fixture(root, "2.0.2");
    for &(name, bytes) in extra {
        m.sha256
            .insert(name.into(), hex::encode(Sha256::digest(bytes)));
    }
    mutate(&mut m);
    let mut writer = ZipWriter::new(Cursor::new(Vec::new()));
    for name in m.sha256.keys() {
        let mode = if name == GAME || name == LAUNCHER {
            0o755
        } else {
            0o644
        };
        writer.start_file(name, SimpleFileOptions::default().unix_permissions(mode))?;
        if let Some((_, b)) = extra.iter().find(|(n, _)| n == name) {
            writer.write_all(b)?;
        } else {
            writer.write_all(&fs::read(root.join(name))?)?;
        }
    }
    writer.start_file(MANIFEST, SimpleFileOptions::default())?;
    writer.write_all(&serde_json::to_vec(&m)?)?;
    Ok(writer.finish()?.into_inner())
}

fn manifest_digest(reader: impl Read + Seek) -> Result<String> {
    let mut zip = ZipArchive::new(reader)?;
    let mut raw = Vec::new();
    zip.by_name(MANIFEST)?.read_to_end(&mut raw)?;
    Ok(hex::encode(Sha256::digest(raw)))
}

#[test]
fn distributed_package() -> Result<()> {
    let Some(path) = std::env::var_os("RENAISSANCE_LAUNCHER_PACKAGE") else {
        return Ok(());
    };
    let mut zip = ZipArchive::new(File::open(&path)?)?;
    let m: Manifest = serde_json::from_reader(zip.by_name(MANIFEST)?)?;
    let dest = tempdir()?;
    unpack(
        Path::new(&path),
        dest.path(),
        &m.version,
        &manifest_digest(File::open(&path)?)?,
    )?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        for name in [
            GAME,
            LAUNCHER,
            PLAY,
            "ArcanumModern/uap/uap-helper",
            "ArcanumModern/uap/7zz",
            "ArcanumModern/launcher/renaissance-launcher-ui",
        ] {
            assert_ne!(
                dest.path().join(name).metadata()?.permissions().mode() & 0o111,
                0,
                "{name}"
            );
        }
    }
    Ok(())
}

#[test]
fn verify_manifest_paths_and_hashes() -> Result<()> {
    let test = |bytes: Vec<u8>| -> Result<Manifest> {
        let dir = tempdir()?;
        let path = dir.path().join("package.zip");
        let digest = manifest_digest(Cursor::new(&bytes))?;
        fs::write(&path, bytes)?;
        unpack(&path, &dir.path().join("payload"), "v2.0.2", &digest)
    };
    test(archive(&[("modern-ui/future/item.png", b"new")], |_| {})?)?;
    let dir = tempdir()?;
    let zip = dir.path().join("package.zip");
    fs::write(&zip, archive(&[], |_| {})?)?;
    assert!(unpack(&zip, dir.path(), "v2.0.2", &"0".repeat(64)).is_err());
    assert!(!dir.path().join(GAME).exists());
    for name in [
        "modules/Arcanum/Save/SlotAuto.tfaf",
        "modern-ui/settings.ini",
        "modern-ui/launcher.json",
        "modern-ui/UAP-fr/marker",
        "modern-ui/save-directory.txt",
        "modern-ui/notebook-player.txt",
        "modern-ui/background-effects.mes",
        "modern-ui/hd-portraits/custom.bmp",
        "modern-ui/tutorial/completed-v1",
        "ArcanumModern/world-updates/index.mes",
        "ArcanumModern/world-updates/user/file",
        "ArcanumModern/docs/LPT1.txt",
        "ArcanumModern/docs/nul .txt",
        "ArcanumModern/launcher-history.json",
        "arcanum.exe",
        "data/art/portrait/custom.bmp",
        "ArcanumModern/docs/../../escaped",
        "../x",
        "/absolute",
        "C:/x",
        "modern-ui\\Book.ttf",
        "ArcanumModern/docs/file:stream",
        "ArcanumModern/docs/CON.txt",
        "ArcanumModern/docs/end. ",
        "ArcanumModern/house/base/Save/slot",
        "ArcanumModern/launcher-release.json",
        "modern-ui/local-maps/a.png",
        "ArcanumModern/uap/active/ready",
    ] {
        assert!(!safe_install_path(name), "{name}");
        assert!(test(archive(&[(name, b"bad")], |_| {})?).is_err());
    }
    let mut colliding = archive(
        &[
            ("ArcanumModern/docs/A.txt", b"a"),
            ("ArcanumModern/docs/a.txt", b"b"),
        ],
        |_| {},
    )?;
    assert!(test(colliding.clone()).is_err());
    for i in 0..colliding.len() - 5 {
        if &colliding[i..i + 5] == b"A.txt" {
            colliding[i] = b'a';
        }
    }
    assert!(open_zip(Cursor::new(colliding), MAX_FILES).is_err());
    let mutations: [fn(&mut Manifest); 6] = [
        |m: &mut Manifest| m.includes_game_data = true,
        |m| m.target = "wrong".into(),
        |m| m.version = "2.1.0".into(),
        |m| m.launcher_format = 0,
        |m| {
            m.sha256.remove(LAUNCHER);
        },
        |m| {
            m.sha256.insert(GAME.into(), "0".repeat(64));
        },
    ];
    for mutate in mutations {
        assert!(test(archive(&[], mutate)?).is_err());
    }
    #[cfg(unix)]
    {
        let dir = tempdir()?;
        let other = tempdir()?;
        std::os::unix::fs::symlink(other.path(), dir.path().join("ArcanumModern"))?;
        assert!(safe_path(dir.path(), MANIFEST).is_err());
    }
    Ok(())
}

#[test]
fn personal_and_modified_obsolete_files_are_preserved() -> Result<()> {
    let dir = tempdir()?;
    let root = dir.path();
    let mut old = fixture(root, "2.0.1");
    let obsolete = "ArcanumModern/docs/old.md";
    let edited = "ArcanumModern/docs/edited.md";
    for name in [obsolete, edited] {
        put(root, name, "old");
        old.sha256.insert(name.into(), file_hash(&root.join(name))?);
    }
    put(root, MANIFEST, serde_json::to_vec(&old)?);
    let personal = [
        edited,
        "modules/Arcanum/Save/SlotAuto.tfaf",
        "arcanum.cfg",
        "modern-ui/settings.ini",
        "modern-ui/launcher.json",
        "modern-ui/uap-fr/active/ready",
        "data/art/portrait/custom.bmp",
        "data/rules/custom-background.mes",
        "ArcanumModern/world-updates/user/manifest.json",
    ];
    for name in personal {
        put(root, name, "preserve");
    }
    let payload = tempdir()?;
    let next = fixture(payload.path(), "2.0.2");
    install(root, payload.path(), &next)?;
    for name in personal {
        assert_eq!(fs::read(root.join(name))?, b"preserve");
    }
    assert!(!root.join(obsolete).exists());
    assert!(!root.join(TRANSACTION_DIR).exists());
    for (name, hash) in next.sha256 {
        assert_eq!(file_hash(&root.join(name))?, hash);
    }
    Ok(())
}

#[test]
fn rollback_and_interruption_at_every_step() -> Result<()> {
    for crash in [true, false] {
        for at in 0..6 {
            let dir = tempdir()?;
            let root = dir.path();
            let old = fixture(root, "2.0.1");
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                fs::set_permissions(root.join(GAME), fs::Permissions::from_mode(0o755))?;
            }
            let before = fs::read(root.join(MANIFEST))?;
            let payload = tempdir()?;
            let mut next = fixture(payload.path(), "2.0.2");
            let new = "ArcanumModern/docs/new.md";
            put(payload.path(), new, "new");
            next.sha256
                .insert(new.into(), file_hash(&payload.path().join(new))?);
            put(payload.path(), MANIFEST, serde_json::to_vec(&next)?);
            let result = std::panic::catch_unwind(|| {
                install_with_step(root, payload.path(), &next, |i| {
                    if i == at {
                        if crash {
                            panic!("interruption at step {at}");
                        }
                        anyhow::bail!("write failure");
                    }
                    Ok(())
                })
            });
            assert_eq!(result.is_err(), crash);
            if let Ok(value) = result {
                assert!(value.is_err());
            }
            recover_install(root)?;
            recover_install(root)?;
            assert_eq!(fs::read(root.join(MANIFEST))?, before);
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                assert_eq!(
                    root.join(GAME).metadata()?.permissions().mode() & 0o777,
                    0o755
                );
            }
            assert!(!root.join(new).exists());
            for (name, hash) in old.sha256 {
                assert_eq!(file_hash(&root.join(name))?, hash);
            }
        }
    }
    Ok(())
}

#[test]
fn go_recovery_and_staging_ownership() -> Result<()> {
    let dir = tempdir()?;
    let root = dir.path();
    let work = workspace(root)?.keep();
    put(&work, "update.zip", "interrupted");
    let again = workspace(root)?.keep();
    assert_eq!(work, again);
    assert!(!again.join("update.zip").exists());
    put(&work, "owner", "custom");
    assert!(workspace(root).is_err());
    assert!(again.exists());
    fixture(root, "2.0.1");
    let txn = root.join(TRANSACTION_DIR);
    fs::create_dir(&txn)?;
    put(root, PENDING, r#"{"Format":1,"Changes":null}"#);
    recover_install(root)?;
    assert!(!txn.exists());
    put(
        &txn,
        "journal.json",
        r#"{"Format":1,"Changes":[{"Name":"modern-ui/Book.ttf","Original":true,"Remove":false}]}"#,
    );
    put(&txn, "backup/modern-ui/Book.ttf", "original");
    recover_install(root)?;
    assert_eq!(fs::read(root.join("modern-ui/Book.ttf"))?, b"original");
    put(
        &txn,
        "journal.json",
        r#"{"Format":1,"Changes":[{"Name":"modules/Arcanum/Save/SlotAuto.tfaf","Original":false,"Remove":false}]}"#,
    );
    let app = App::new(root.to_owned(), vec![], false);
    app.run();
    assert!(app.phase().fatal());
    assert_eq!(app.phase(), Phase::RecoveryFailed);
    Ok(())
}

#[cfg(windows)]
#[test]
fn locked_file_rollback() -> Result<()> {
    use std::os::windows::fs::OpenOptionsExt;
    let dir = tempdir()?;
    let payload = tempdir()?;
    let old = fixture(dir.path(), "2.0.1");
    let next = fixture(payload.path(), "2.0.2");
    let lock = fs::OpenOptions::new()
        .read(true)
        .share_mode(1)
        .open(dir.path().join("modern-ui/Book.ttf"))?;
    assert!(install(dir.path(), payload.path(), &next).is_err());
    drop(lock);
    recover_install(dir.path())?;
    for (name, hash) in old.sha256 {
        assert_eq!(file_hash(&dir.path().join(name))?, hash);
    }
    Ok(())
}

fn mock_release(app: &mut Arc<App>, data: Vec<u8>) {
    let name = "future-archive.zip";
    let api = "https://api.github.com/repos/adraenor/arcanum-modern/releases";
    let base = "https://github.com/adraenor/arcanum-modern/releases/download/v2.0.2";
    let digest = hex::encode(Sha256::digest(&data));
    let index = serde_json::json!({"format":1,"tag":"v2.0.2","packages":[{
        "target":TARGET, "archive":name, "size":data.len(), "sha256":digest,
        "manifest_sha256":manifest_digest(Cursor::new(&data)).unwrap()
    }]})
    .to_string();
    let sums = format!(
        "{digest}  {name}\n{}  renaissance-update.json\n",
        hex::encode(Sha256::digest(&index))
    );
    let release = serde_json::json!({"tag_name":"v2.0.2","published_at":"today","body":"## Fixture",
        "assets":[{"name":name,"size":data.len(),"browser_download_url":format!("{base}/{name}")},
                  {"name":"renaissance-update.json","size":index.len(),"browser_download_url":format!("{base}/renaissance-update.json")},
                  {"name":"SHA256SUMS.txt","size":sums.len(),"browser_download_url":format!("{base}/SHA256SUMS.txt")}]});
    let responses = &mut Arc::get_mut(app).unwrap().responses;
    responses.insert(
        crate::source::LOCATION.into(),
        crate::source::GITHUB_FIXTURE.to_vec(),
    );
    responses.insert(format!("{api}/latest"), release.to_string().into_bytes());
    responses.insert(
        format!("{api}?per_page=30&page=1"),
        format!("[{release}]").into_bytes(),
    );
    responses.insert(
        format!("{base}/renaissance-update.json"),
        index.into_bytes(),
    );
    responses.insert(format!("{base}/{name}"), data);
    responses.insert(format!("{base}/SHA256SUMS.txt"), sums.into_bytes());
}

#[test]
fn restart_only_after_verified_commit() -> Result<()> {
    let _labels = TEST_LABELS.lock().unwrap();
    let data = archive(&[("ArcanumModern/README.md", b"new")], |_| {})?;
    for mode in [
        "install",
        "identical",
        "current",
        "conflict",
        "corruption",
        "resume",
        "bad-index",
    ] {
        let dir = tempdir()?;
        let root = dir.path();
        let ver = if matches!(mode, "current" | "resume") {
            "2.0.2"
        } else {
            "2.0.1"
        };
        fixture(root, ver);
        preparation::tests::fixture_helper(root, 0, false)?;
        put(
            root,
            "modern-ui/launcher.json",
            br#"{"language":"fr","auto_play":false}"#,
        );
        if mode == "identical" {
            put(root, "ArcanumModern/README.md", "new");
        }
        if mode == "conflict" {
            put(root, "ArcanumModern/README.md", "unmanaged");
        }
        let mut args = vec!["-window".into()];
        if mode == "resume" {
            args.splice(..0, ["--launcher-updated".into(), ver.into(), "--".into()]);
        }
        let mut app = App::new(root.into(), args, false);
        mock_release(&mut app, data.clone());
        if mode == "bad-index" {
            Arc::get_mut(&mut app)
                .unwrap()
                .responses
                .retain(|url, _| !url.ends_with("renaissance-update.json"));
        }
        if mode == "corruption" {
            for (url, bytes) in &mut Arc::get_mut(&mut app).unwrap().responses {
                if url.ends_with(".zip") {
                    bytes[0] ^= 1;
                }
            }
        }
        app.run();
        let v = app.snapshot();
        assert_eq!(
            v.phase == Phase::RestartPending,
            matches!(mode, "install" | "identical"),
            "{mode}: {v:?}"
        );
        assert_ne!(v.phase == Phase::RestartPending, v.ready);
        assert_eq!(app.args, ["-window"]);
        assert!(!load_preferences(root).auto_play);
        assert!(!root.join(".renaissance-download").exists());
        assert_eq!(
            v.phase,
            match mode {
                "install" | "identical" => Phase::RestartPending,
                "resume" => Phase::Updated,
                "current" => Phase::Current,
                _ => Phase::UpdateFailed,
            }
        );
        if matches!(mode, "install" | "identical") {
            assert!(!root.join("uap-calls").exists());
            assert!(read_manifest(root)?
                .sha256
                .contains_key("ArcanumModern/README.md"));
            assert_eq!(v.percent, 100);
            assert_eq!(read_manifest(root)?.version, "2.0.2");
        }
        if mode == "conflict" {
            assert_eq!(
                fs::read(root.join("ArcanumModern/README.md"))?,
                b"unmanaged"
            );
        }
    }
    Ok(())
}

#[cfg(windows)]
fn install_test_renderer(root: &Path, binary: &std::ffi::OsStr) -> Result<()> {
    for name in [
        "ArcanumModern/launcher/renaissance-launcher-ui.exe",
        "ArcanumModern/launcher/background.png",
        "modern-ui/Book.ttf",
    ] {
        put(root, name, fs::read(Path::new(binary).parent().unwrap().join(name))?);
    }
    Ok(())
}

#[test]
fn native_restart() -> Result<()> {
    if let Some(path) = std::env::var_os("RENAISSANCE_TEST_UPDATE_ZIP") {
        let root = std::env::current_dir()?;
        ensure!(
            root.join("probe-code").exists(),
            "not an isolated launcher fixture"
        );
        let _lock = platform::instance(&root)?;
        let mut app = App::new(
            root.clone(),
            vec!["-window".into(), "argument é with spaces".into()],
            false,
        );
        mock_release(&mut app, fs::read(path)?);
        return app.run_launcher(load_preferences(&root));
    }
    let Some(binary) = std::env::var_os("RENAISSANCE_LAUNCHER_BINARY") else {
        return Ok(());
    };
    let temp = tempdir()?;
    let root = temp.path().join("game é");
    fixture(&root, "2.0.1");
    put(&root, "Arcanum1.dat", "test");
    preparation::tests::fixture_helper(&root, 0, false)?;
    save_preferences(
        &root,
        &Preferences {
            language: "fr".into(),
            auto_play: true,
        },
    );
    let exe = std::env::current_exe()?;
    #[cfg(windows)]
    let game = fs::read(&exe)?;
    #[cfg(unix)]
    let game = {
        use std::os::unix::fs::PermissionsExt;
        let renderer = "ArcanumModern/launcher/renaissance-launcher-ui";
        put(&root, renderer, "#!/bin/sh\nexec sleep 20\n");
        fs::set_permissions(root.join(renderer), fs::Permissions::from_mode(0o755))?;
        b"#!/bin/sh\nprintf '%s\\n' \"$@\" > game-started.json\n".to_vec()
    };
    let launcher = fs::read(&binary)?;
    let files = vec![(LAUNCHER, launcher), (GAME, game)];
    #[cfg(windows)]
    let files = {
        let mut files = files;
        install_test_renderer(&root, &binary)?;
        for name in ["ArcanumModern/launcher/renaissance-launcher-ui.exe",
                     "ArcanumModern/launcher/background.png", "modern-ui/Book.ttf"] {
            files.push((name, fs::read(root.join(name))?));
        }
        files
    };
    let entries: Vec<_> = files.iter().map(|(name, data)| (*name, data.as_slice())).collect();
    let payload = archive(&entries, |_| {})?;
    let zip = temp.path().join("upgrade.zip");
    fs::write(&zip, payload)?;
    let mut child = Command::new(exe)
        .current_dir(&root)
        .args(["--exact", "install::tests::native_restart"])
        .env("RENAISSANCE_TEST_UPDATE_ZIP", zip)
        .env("RENAISSANCE_TEST_GAME", "1")
        .env("LOCALAPPDATA", temp.path())
        .env("XDG_CACHE_HOME", temp.path())
        .env("HTTPS_PROXY", "http://127.0.0.1:1")
        .spawn()?;
    let deadline = Instant::now() + Duration::from_secs(30);
    loop {
        if let Some(status) = child.try_wait()? {
            ensure!(status.success(), "update worker failed");
            if root.join("game-started.json").exists() && !game_running(&root) {
                break;
            }
        }
        if Instant::now() > deadline {
            let _ = child.kill();
            let _ = child.wait();
            anyhow::bail!("launcher restart timeout");
        }
        thread::sleep(Duration::from_millis(50));
    }
    let log = fs::read_to_string(root.join("ArcanumModern/launcher.log"))?;
    for message in [
        "verified download target=",
        "verified manifest version=2.0.2 files=",
        "restart pending version=2.0.2 install_ms=",
        "restart resumed version=2.0.2",
    ] {
        assert_eq!(log.matches(message).count(), 1, "{log}");
    }
    assert_eq!(fs::read_to_string(root.join("uap-calls"))?, "probe auto\n");
    let args = fs::read_to_string(root.join("game-started.json"))?;
    assert!(
        args.contains("--renaissance-launcher")
            && args.contains("argument é with spaces")
            && !args.contains("--launcher-updated")
    );
    Ok(())
}

#[cfg(windows)]
#[test]
fn native_bootstrap() -> Result<()> {
    let Some(binary) = std::env::var_os("RENAISSANCE_LAUNCHER_BINARY") else {
        return Ok(());
    };
    let dir = tempdir()?;
    let root = dir.path();
    fixture(root, "9999.0.0");
    save_preferences(
        root,
        &Preferences {
            auto_play: true,
            ..Default::default()
        },
    );
    let exe = root.join(LAUNCHER);
    fs::copy(&binary, &exe)?;
    install_test_renderer(root, &binary)?;
    fs::copy(std::env::current_exe()?, root.join(GAME))?;
    put(root, "arcanum1.dat", "test");
    preparation::tests::fixture_helper(root, 0, false)?;
    let mut child = Command::new(&exe)
        .args(["-window", "-geometry=1280x720"])
        .env("RENAISSANCE_TEST_GAME", "1")
        .env("LOCALAPPDATA", root)
        .env("HTTPS_PROXY", "http://127.0.0.1:1")
        .spawn()?;
    assert!(child.wait()?.success());
    fs::rename(&exe, root.join("previous.exe"))?;
    fs::copy(binary, exe)?;
    let start = Instant::now();
    while !root.join("game-started.json").exists() || game_running(root) {
        ensure!(
            start.elapsed() < Duration::from_secs(25),
            "bootstrap timeout"
        );
        thread::sleep(Duration::from_millis(50));
    }
    Ok(())
}

#[test]
fn relocated_releases_use_only_the_configured_source() -> Result<()> {
    let data = archive(&[], |_| {})?;
    for mode in [
        "rename", "mirror", "bad-sums", "bad-zip", "offline", "invalid",
    ] {
        let dir = tempdir()?;
        fixture(dir.path(), "2.0.1");
        let mut app = App::new(dir.path().into(), vec![], false);
        mock_release(&mut app, data.clone());
        let responses = &mut Arc::get_mut(&mut app).unwrap().responses;
        let config = match mode {
            "offline" => None,
            "invalid" => Some(r#"{"format":1,"repository":"http://github.com/owner/project"}"#),
            "rename" => {
                let old = std::mem::take(responses);
                for (url, mut bytes) in old {
                    if url.starts_with("https://api.github.com/") {
                        bytes = String::from_utf8(bytes)?
                            .replace("adraenor/arcanum-modern", "new/project")
                            .into_bytes();
                    }
                    responses.insert(url.replace("adraenor/arcanum-modern", "new/project"), bytes);
                }
                Some(r#"{"format":1,"repository":"https://github.com/new/project"}"#)
            }
            _ => {
                let old = std::mem::take(responses);
                for (url, mut bytes) in old {
                    let Some(name) = url.split_once("/download/v2.0.2/").map(|(_, file)| file)
                    else {
                        continue;
                    };
                    if (mode == "bad-sums" && name == "SHA256SUMS.txt")
                        || (mode == "bad-zip" && name.ends_with(".zip"))
                    {
                        bytes[0] ^= 1;
                    }
                    let name = match name {
                        "SHA256SUMS.txt" => {
                            bytes = String::from_utf8_lossy(&bytes)
                                .replace("renaissance-update.json", "packages.json")
                                .into_bytes();
                            "hashes.txt"
                        }
                        "renaissance-update.json" => "packages.json",
                        other => other,
                    };
                    responses.insert(format!("https://files.example.org/current/{name}"), bytes);
                }
                Some(
                    r#"{"format":1,"repository":"https://forge.example.org/a/b/c","updates":"https://files.example.org/current/","index":"packages.json","checksums":"hashes.txt","releases":"https://forge.example.org/a/b/c/tags"}"#,
                )
            }
        };
        responses.remove(crate::source::LOCATION);
        if let Some(json) = config {
            responses.insert(crate::source::LOCATION.into(), json.as_bytes().to_vec());
        }
        app.update();
        let installed = matches!(mode, "mirror" | "rename");
        assert_eq!(
            read_manifest(dir.path())?.version,
            if installed { "2.0.2" } else { "2.0.1" },
            "{mode}"
        );
        assert_eq!(
            app.phase(),
            match mode {
                "mirror" | "rename" => Phase::RestartPending,
                "bad-zip" => Phase::UpdateFailed,
                _ => Phase::Offline,
            },
            "{mode}"
        );
        if mode == "mirror" {
            let source = app.source.get().unwrap();
            assert_eq!(source.releases, "https://forge.example.org/a/b/c/tags");
            assert_eq!(
                source.catalogue,
                "https://files.example.org/current/language-packs-2.json"
            );
        }
    }
    Ok(())
}
