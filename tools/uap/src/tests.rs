use super::*;
use archive::{canonical, write_dat};
use backup::Fingerprint;
use std::collections::BTreeMap;
use std::fs::File;
use std::io::Read;
use tempfile::{tempdir, TempDir};
use zip::ZipArchive;

fn dat(path: &Path, name: &str, value: &[u8]) -> Result<()> {
    mkdir(path.parent().unwrap())?;
    write_dat(path, &BTreeMap::from([(name.into(), value.to_vec())]))
}

#[test]
fn dat_round_trip_and_validation() -> Result<()> {
    let dir = tempdir()?;
    let path = dir.path().join("test.dat");
    let files = BTreeMap::from([
        ("mes/test.mes".into(), b"{1}{texte accentu\xe9}".to_vec()),
        ("empty".into(), Vec::new()),
    ]);
    write_dat(&path, &files)?;
    let archive = Archive::open(&path)?;
    let raw = fs::read(&path)?;
    let n = raw.len();
    assert_eq!(&raw[n - 12..n - 8], b" TAD");
    let expected = (b"mes/test.mes\0empty\0".len() as u32).to_le_bytes();
    assert_eq!(&raw[n - 8..n - 4], expected);
    for (name, data) in files {
        assert_eq!(archive.read(&name)?, data);
    }
    assert!(archive.read("missing").is_err());
    let prefix = b"self-extracting archive prefix";
    fs::write(&path, [prefix.as_slice(), raw.as_slice()].concat())?;
    assert_eq!(
        Archive::open(&path)?.read(r"MES\Test.mes")?,
        b"{1}{texte accentu\xe9}"
    );
    for len in [0, 4, 8, n - 1] {
        fs::write(&path, &raw[..len])?;
        assert!(Archive::open(&path).is_err());
    }
    Ok(())
}

#[test]
fn backup_never_replaces() -> Result<()> {
    let root = tempdir()?;
    let names = [
        "Modules/Arcanum/Save/Slot0001.tfaf",
        "SAVES/été/sub/file",
        "Save/root",
    ];
    for name in names {
        let path = root.path().join(name);
        mkdir(path.parent().unwrap())?;
        fs::write(path, b"original")?;
    }
    let a = backup_saves(root.path(), RESTORE)?;
    fs::write(root.path().join(names[0]), b"updated")?;
    let b = backup_saves(root.path(), RESTORE)?;
    assert_ne!(a, b);
    let mut zip = ZipArchive::new(File::open(a)?)?;
    let manifest: serde_json::Value =
        serde_json::from_reader(zip.by_name("backup-manifest.json")?)?;
    for name in names {
        let mut bytes = Vec::new();
        zip.by_name(name)?.read_to_end(&mut bytes)?;
        assert_eq!(bytes, b"original");
        assert_eq!(
            manifest["files"][name],
            serde_json::to_value(Fingerprint::from_reader(bytes.as_slice())?)?
        );
    }
    let mut instructions = String::new();
    zip.by_name("RESTORE.txt")?
        .read_to_string(&mut instructions)?;
    assert_eq!(instructions, RESTORE);
    Ok(())
}

#[test]
fn backup_rejects_linked_saves() -> Result<()> {
    let root = tempdir()?;
    let file = root.path().join("external");
    fs::write(&file, b"save")?;
    let save = root.path().join("Save");
    mkdir(&save)?;
    #[cfg(unix)]
    std::os::unix::fs::symlink(&file, save.join("slot"))?;
    #[cfg(windows)]
    if std::os::windows::fs::symlink_file(&file, save.join("slot")).is_err() {
        return Ok(());
    }
    assert!(backup_saves(root.path(), RESTORE).is_err());
    Ok(())
}

#[test]
fn case_split_directories_and_ambiguity() -> Result<()> {
    let root = tempdir()?;
    let game = root.path();
    for name in [
        "Modules/Arcanum.PATCH0",
        "modules/Arcanum.PATCH1",
        "modules/Arcanum.PATCH9",
    ] {
        let p = game.join(name);
        mkdir(p.parent().unwrap())?;
        fs::write(p, name)?;
    }
    for name in [
        "modules/arcanum.patch0",
        "MODULES/ARCANUM.PATCH1",
        r"Modules\Arcanum.patch9",
    ] {
        assert_eq!(
            canonical(&fs::read_to_string(find_case(game, name)?)?),
            canonical(name)
        );
    }
    assert_eq!(optional_case(game, "modules/missing.patch")?, None);
    let duplicate = game.join("Modules/Arcanum.PATCH1");
    if !duplicate.exists() {
        fs::write(duplicate, b"duplicate")?;
        assert!(find_case(game, "modules/arcanum.patch1")
            .unwrap_err()
            .to_string()
            .contains("ambiguous file case"));
    }
    for name in [
        "",
        "/modules",
        "../modules",
        "modules/../file",
        "modules//file",
        r"modules\..\file",
    ] {
        assert!(optional_case(game, name).is_err());
    }
    Ok(())
}

fn edition_fixture() -> Result<(TempDir, Catalog)> {
    let root = tempdir()?;
    let mut c = Catalog::default();
    for name in [
        "arcanum1.dat",
        "arcanum2.dat",
        "arcanum3.dat",
        "arcanum4.dat",
        "modules/arcanum.dat",
        "modules/arcanum.patch0",
    ] {
        let path = root.path().join(name);
        dat(&path, "fixture", name.as_bytes())?;
        c.original.insert(name.into(), Fingerprint::of(&path)?);
    }
    Ok((root, c))
}

fn put_language(game: &Path, text: &str) -> Result<()> {
    dat(
        &game.join("arcanum3.dat"),
        "mes/intgame.mes",
        format!("{{0}}{{{text}}}\n{{1}}{{Reaction}}\n").as_bytes(),
    )
}

#[test]
fn edition_detection() -> Result<()> {
    let (root, c) = edition_fixture()?;
    let game = root.path();
    assert_eq!(c.edition(game)?, "fr");
    for label in ["Niveau", "Stufe", "", "Level up"] {
        put_language(game, label)?;
        assert!(c.edition(game).is_err());
    }
    put_language(game, "Level")?;
    assert_eq!(c.edition(game)?, "en");
    let loose = game.join("data/mes/intgame.mes");
    mkdir(loose.parent().unwrap())?;
    fs::write(&loose, b"{0}{Niveau}\n")?;
    assert!(c.edition(game).is_err());
    fs::remove_file(loose)?;
    for name in [
        "Arcanum5.dat",
        "ArcanumXCustom.dat",
        "modules/arcanum.patch1",
        "modules/arcanum.patch9",
    ] {
        let p = game.join(name);
        dat(&p, "scr/changed.scr", b"mod")?;
        assert!(c.edition(game).is_err());
        fs::remove_file(p)?;
    }
    dat(
        &game.join("modules/arcanum.patch9"),
        "townmap/test.art",
        b"map",
    )?;
    assert_eq!(c.edition(game)?, "en");
    fs::write(game.join("arcanum1.dat"), b"changed art")?;
    assert!(c.edition(game).is_err());
    Ok(())
}

#[test]
fn steam_english_art_pair() -> Result<()> {
    let (root, mut c) = edition_fixture()?;
    let game = root.path();
    put_language(game, "Level")?;
    let second = game.join("arcanum2.dat");
    let original = fs::read(&second)?;
    for name in ["arcanum1.dat", "arcanum2.dat"] {
        let p = game.join(name);
        dat(&p, "fixture", format!("Steam English {name}").as_bytes())?;
        c.steam_english_art
            .insert(name.into(), Fingerprint::of(&p)?);
    }
    assert_eq!(c.edition(game)?, "en");
    put_language(game, "Niveau")?;
    assert!(c.edition(game).is_err());
    put_language(game, "Level")?;
    fs::write(second, original)?;
    assert!(c.edition(game).is_err());
    Ok(())
}

#[test]
fn cli_defaults_and_invalid_modes() -> Result<()> {
    let root = tempdir()?;
    let game = root.path().to_str().unwrap();
    let parse = |args: &[&str]| Args::parse(args.iter().map(|s| s.to_string())).map(Option::unwrap);
    let defaults = parse(&["--game", game, "--installer=", "--hotfix-downloads="])?;
    assert_eq!(defaults.mode, "probe");
    assert!(defaults.installer.is_none() && defaults.downloads.is_none());
    assert_eq!(run(defaults)?, 0);
    assert!(parse(&["--mode"]).is_err());
    for mode in ["", "unknown", "null", "Install", "install-hotfix "] {
        let args = parse(&["--game", game, "--mode", mode, "--language", "en"])?;
        assert_eq!(
            run(args).unwrap_err().to_string(),
            format!("unknown mode: {mode}")
        );
        assert_eq!(
            fs::read(root.path().join("modern-ui/uap-en/progress"))?,
            b"failed 0\n"
        );
    }
    assert!(!root.path().join("modern-ui/uap-en/choice").exists());
    Ok(())
}

#[test]
fn overlay_markers_and_decline_protocol() -> Result<()> {
    let root = tempdir()?;
    let game = root.path();
    for lang in ["fr", "en"] {
        let work = game.join(format!("modern-ui/uap-{lang}"));
        let args = |mode: &str| {
            Args::parse(
                [
                    "-game",
                    game.to_str().unwrap(),
                    "-mode",
                    mode,
                    &format!("--language={lang}"),
                ]
                .into_iter()
                .map(String::from),
            )
            .map(Option::unwrap)
        };
        assert_eq!(run(args("decline")?)?, 0);
        assert_eq!(fs::read(work.join("choice"))?, b"no\n");
        assert_eq!(run(args("probe")?)?, 0);
        assert!(run(args("unknown")?).is_err());
        assert_eq!(fs::read(work.join("progress"))?, b"failed 0\n");
        let p = work.join("active/ready");
        mkdir(p.parent().unwrap())?;
        for marker in ["", "partial", &overlay_version(lang), "2.0.2-unknown-1\n"] {
            fs::write(&p, marker)?;
            assert!(!overlay_ready(game, lang));
        }
        fs::write(p, overlay_version(lang) + "\n")?;
        assert!(overlay_ready(game, lang));
    }
    Ok(())
}

#[test]
fn installed_game_edition() -> Result<()> {
    let Some(game) = std::env::var_os("UAP_TEST_GAME").filter(|p| !p.is_empty()) else {
        return Ok(());
    };
    let game = Path::new(&game);
    let want = std::env::var("UAP_TEST_LANGUAGE")?;
    assert!(matches!(want.as_str(), "en" | "fr"));
    let c = Catalog::load()?;
    assert_eq!(c.edition(game)?, want);
    if overlay_ready(game, &want) {
        let base = Base::inspect(game, None, &c)?;
        assert_eq!(base.language, want);
        if want == "fr" {
            french_overlay_parity(game, &base, &c)?;
        }
    }
    Ok(())
}

// Reference digests from the original helper. Compare uncompressed entries:
// deflate streams may vary between encoders even when the game sees identical bytes.
fn resource_digest(path: &Path) -> Result<String> {
    use sha2::{Digest, Sha256};
    let dat = Archive::open(path)?;
    let mut names: Vec<_> = dat.names().collect();
    names.sort_unstable();
    let mut hash = Sha256::new();
    for name in names {
        hash.update(name.as_bytes());
        hash.update([0]);
        hash.update(Sha256::digest(dat.read(name)?));
    }
    Ok(hex::encode(hash.finalize()))
}

fn french_overlay_parity(game: &Path, base: &Base, catalog: &Catalog) -> Result<()> {
    let active = game.join("modern-ui/uap-fr/active");
    let tmp = tempdir()?;
    let stage = tmp.path();
    mkdir(&stage.join("modules"))?;
    for name in ["arcanum5.dat", "arcanumxraces.dat"] {
        fs::copy(find_case(&active.join("global"), name)?, stage.join(name))?;
    }
    let patch = "modules/arcanum.patch1";
    fs::copy(find_case(&active, patch)?, stage.join(patch))?;
    localize::build_french(game, stage, stage)?;
    assert_eq!(
        resource_digest(&stage.join("french-global.dat"))?,
        "e250618ae4de3e4a8ab879d17b1a0897fa6dfb7b78d5e4d7f4e9ec453b710740"
    );
    assert_eq!(
        resource_digest(&stage.join("french-module.dat"))?,
        "4de9b85f4b0e108d4837e8ba05c64a5261f633e770c974e015ebf7ba40a80d69"
    );
    if fs::read(base.destination.join("ready")).is_ok_and(|v| v == b"1.2.0-fr-1\n") {
        let output = stage.join("hotfix");
        base.build(
            game,
            &output,
            Some(&base.destination),
            &Work(stage.to_owned()),
            catalog,
            &Hotfix::load()?,
        )?;
        assert_eq!(
            resource_digest(&output.join("french-module.dat"))?,
            "68cfbc16e24fc53012fe10bb41878f1f4b89233fbcb8be846fb23ad765ac9983"
        );
    }
    Ok(())
}
