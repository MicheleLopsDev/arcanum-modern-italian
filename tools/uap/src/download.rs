use crate::{backup::Fingerprint, Work};
use aes::cipher::{KeyIvInit, StreamCipher};
use anyhow::{ensure, Context, Result};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use serde::Deserialize;
use std::io::{Read, Write};
use std::path::Path;
use std::time::{Duration, Instant};

pub const INSTALLER: &str = "UAP2.0.2.exe";
const MEGA_KEY: &str = "nkZe6neiNS2n4J3A01_r1XOhwOa5cTkGH5IzJQBI3IU";

pub fn fingerprint() -> Fingerprint {
    Fingerprint {
        size: 508_253_841,
        sha256: "8cc3e89859a0d669910483622741180c1f60a605bbb924f65c60df18ddd8dc1c".to_owned(),
    }
}

type MegaStream = ctr::Ctr128BE<aes::Aes128>;
fn mega_stream(key: &str) -> Result<MegaStream> {
    let raw = URL_SAFE_NO_PAD.decode(key)?;
    ensure!(raw.len() == 32, "invalid download key");
    let mut key = [0; 16];
    let mut iv = [0; 16];
    for i in 0..16 {
        key[i] = raw[i] ^ raw[i + 16];
    }
    iv[..8].copy_from_slice(&raw[16..24]);
    Ok(MegaStream::new(&key.into(), &iv.into()))
}

fn client(seconds: u64) -> ureq::Agent {
    ureq::AgentBuilder::new()
        .https_only(true)
        .redirects(5)
        .timeout(Duration::from_secs(seconds))
        .build()
}

fn verified_download(
    path: &Path,
    want: &Fingerprint,
    mut source: impl Read,
    mut process: impl FnMut(&mut [u8], u64),
) -> Result<()> {
    let mut partial =
        tempfile::NamedTempFile::new_in(path.parent().context("missing target directory")?)?;
    let mut buffer = vec![0; 64 * 1024];
    let mut total = 0;
    loop {
        let n = source.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        total += n as u64;
        ensure!(total <= want.size, "download too large");
        process(&mut buffer[..n], total);
        partial.write_all(&buffer[..n])?;
    }
    partial.as_file().sync_all()?;
    want.verify(partial.path())
        .context("download checksum mismatch")?;
    partial.persist(path)?;
    Ok(())
}

pub fn fetch_hotfix(path: &Path, url: &str, want: &Fingerprint) -> Result<()> {
    let response = client(120).get(url).call()?;
    ensure!(
        response.status() == 200,
        "hotfix download: HTTP {}",
        response.status()
    );
    verified_download(path, want, response.into_reader(), |_, _| {})
}

#[derive(Deserialize)]
struct Metadata {
    g: String,
    s: u64,
}

pub fn download_installer(path: &Path, work: &Work) -> Result<()> {
    let want = fingerprint();
    if want.verify(path).is_ok() {
        return Ok(());
    }
    let agent = client(7200);
    let response = agent
        .post("https://g.api.mega.co.nz/cs?id=174318201")
        .set("Content-Type", "application/json")
        .send_bytes(br#"[{"a":"g","g":1,"p":"Qwp2BKwQ","ssl":2}]"#)?;
    ensure!(
        response.status() == 200,
        "download service: HTTP {}",
        response.status()
    );
    let [meta]: [Metadata; 1] = serde_json::from_reader(response.into_reader().take(65536))
        .context("UAP download unavailable")?;
    ensure!(meta.s == want.size, "UAP download unavailable");
    let url = meta.g.replacen("http://", "https://", 1);
    ensure!(url.starts_with("https://"), "insecure UAP download URL");
    let response = agent.get(&url).call()?;
    ensure!(
        response.status() == 200,
        "UAP download: HTTP {}",
        response.status()
    );
    let mut cipher = mega_stream(MEGA_KEY)?;
    let mut last: Option<Instant> = None;
    verified_download(path, &want, response.into_reader(), |buffer, total| {
        cipher.apply_keystream(buffer);
        if last.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
            work.progress("download", (total * 100 / want.size) as usize);
            last = Some(Instant::now());
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn installer_counter_stream_matches_reference() -> Result<()> {
        let mut cipher = mega_stream(MEGA_KEY)?;
        let mut bytes = [0; 32];
        // The network may split the input in the middle of an AES block.
        cipher.apply_keystream(&mut bytes[..13]);
        cipher.apply_keystream(&mut bytes[13..]);
        assert_eq!(
            hex::encode(bytes),
            "1d4b7b13787cb451b4be081a55daa01073f787080ea0a1cf729ba5a599e13a0a"
        );
        assert!(mega_stream("invalid").is_err());
        Ok(())
    }

    #[test]
    fn rejects_corruption_and_cleans_partial_files() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join(INSTALLER);
        let want = Fingerprint::from_reader(&b"good"[..])?;
        for bytes in ["", "bad", "fake", "excess"] {
            assert!(verified_download(&path, &want, bytes.as_bytes(), |_, _| {}).is_err());
            assert_eq!(dir.path().read_dir()?.count(), 0);
        }
        let mut encrypted = b"good".to_vec();
        let mut stream = mega_stream(MEGA_KEY)?;
        stream.apply_keystream(&mut encrypted);
        let mut stream = mega_stream(MEGA_KEY)?;
        verified_download(&path, &want, encrypted.as_slice(), |data, _| {
            stream.apply_keystream(data)
        })?;
        want.verify(&path)
    }

    #[test]
    fn official_download() -> Result<()> {
        let Some(dir) = std::env::var_os("UAP_TEST_DOWNLOAD").filter(|p| !p.is_empty()) else {
            return Ok(());
        };
        let path = Path::new(&dir);
        crate::mkdir(path)?;
        let progress = tempfile::tempdir()?;
        download_installer(&path.join(INSTALLER), &Work(progress.path().to_owned()))
    }
}
