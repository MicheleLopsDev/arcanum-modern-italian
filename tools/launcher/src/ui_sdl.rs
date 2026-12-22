use super::*;
use crate::{process_log::ProcessLog, text::pack_labels};
#[cfg(unix)]
use std::os::unix::fs::OpenOptionsExt;
#[cfg(target_os = "linux")]
use std::os::unix::process::ExitStatusExt;
use anyhow::ensure;
use std::{
    env, fs,
    io::{self, BufRead, BufReader, Read, Write},
    path::Path,
    process::{Child, Command, ExitStatus, Stdio},
    time::Duration,
};

const RENDERER: &str = if cfg!(windows) {
    "ArcanumModern/launcher/renaissance-launcher-ui.exe"
} else {
    "ArcanumModern/launcher/renaissance-launcher-ui"
};

// Only the captions still drawn from C defaults, in tools/launcher-ui/main.c order.
const CHROME_LABELS: [&str; 8] = [
    "News",
    "Feedbacks",
    "Remove",
    "Refresh",
    "Older releases on GitHub",
    "Send",
    "Privacy",
    "You like it? Star it on GitHub!",
];
const LABEL_LIMIT: usize = 128;

fn renderer_labels(language: &str) -> String {
    // Preserve the established EN/FR/ES bytes. Game language and Cancel are
    // localized separately by the existing picker sidecar, not this extension.
    if matches!(language, "en" | "fr" | "es") {
        return String::new();
    }
    encode_labels(pack_labels(language, CHROME_LABELS))
}

fn encode_labels(labels: [Option<String>; 8]) -> String {
    let labels = labels.map(|label| {
        label
            .filter(|value| {
                value.len() <= LABEL_LIMIT
                    && !value.trim().is_empty()
                    && !value.contains(['\0', '\t', '\r', '\n'])
            })
            .unwrap_or_default()
    });
    if labels.iter().all(String::is_empty) {
        String::new()
    } else {
        format!("\tlabels-v1\t{}", labels.join("\t"))
    }
}

pub fn show_launcher(app: &Arc<App>, prefs: Preferences) -> Result<()> {
    let driver = env::var("SDL_RENDER_DRIVER").unwrap_or_default();
    let forced = env::var("RENAISSANCE_LAUNCHER_SOFTWARE").as_deref() == Ok("1");
    show(app, prefs, &driver, forced)
}

fn show(app: &Arc<App>, prefs: Preferences, driver: &str, forced: bool) -> Result<()> {
    let mut log = ProcessLog::new(&app.root, "launcher-ui.log");
    let start = Instant::now();
    let video = env::var("SDL_VIDEO_DRIVER").unwrap_or_default();
    log.event(
        "start",
        &format!("ui=true video={video:?} renderer={driver:?}"),
    );
    let result = attempt(app, prefs.clone(), driver, forced, &log);
    #[cfg(target_os = "linux")]
    let mut result = result;
    #[cfg(target_os = "linux")]
    if !forced && driver.is_empty() {
        if let Ok(Some(status)) = &result {
            if matches!(status.signal(), Some(libc::SIGSEGV | libc::SIGABRT)) {
                log.event(
                    "fallback",
                    &format!(
                        "elapsed_ms={} error={status} renderer=software video=x11",
                        start.elapsed().as_millis()
                    ),
                );
                result = attempt(app, prefs, driver, true, &log);
            }
        }
    }
    let outcome = result.and_then(|status| {
        if let Some(status) = status {
            ensure!(status.success(), "{status}");
        }
        Ok(())
    });
    let error = outcome
        .as_ref()
        .err()
        .map_or_else(|| "<nil>".into(), ToString::to_string);
    log.event(
        "exit",
        &format!("elapsed_ms={} error={error}", start.elapsed().as_millis()),
    );
    outcome
}

impl Controls {
    // Wire format consumed by tools/launcher-ui/main.c. The last field may
    // span several lines and is intentionally not terminated with a newline.
    fn renderer_state(&self) -> String {
        let v = &self.view;
        let lang = &self.prefs.language;
        let mut status = status_text(v, lang);
        if self.auto_start() {
            status.push_str(&format!(" ({} s)", self.seconds_left()));
        }
        let (tab, heading, notes) = if v.pack.open {
            (2, v.pack.action.clone(), v.pack.text.clone())
        } else if v.pack.picker_open {
            let options = v.pack.picker_choices.iter().map(|e| {
                let active = !e.id.is_empty() && e.id == v.pack.picker_selected;
                let title = e.title.replace(['\r', '\n', '\t'], " ");
                let state = e.state.replace(['\r', '\n', '\t'], " ");
                format!("{}\t{}{}\t{}", e.command(), if active { "* " } else { "" }, title, state)
            }).collect::<Vec<_>>().join("\n");
            (3, v.pack.picker_status.clone(), options)
        } else if self.feedback {
            let labels = format!("{}\n{}", self.feedback_label(), self.email_label());
            (1, self.tr("Feedbacks", "Feedbacks"), labels)
        } else {
            (0, v.heading(lang), v.notes(lang))
        };
        let language = match lang.as_str() {
            "fr" => 1,
            "es" => 2,
            _ => 0,
        };
        // Old renderers ignore the optional header suffix. All original fields stay put.
        let labels = if self.app.source.get().is_some_and(|s| s.repository.starts_with("https://github.com/")) {
            renderer_labels(lang)
        } else {
            let (releases, project) = match lang.as_str() {
                "fr" => ("Versions précédentes", "Voir le projet"),
                "es" => ("Versiones anteriores", "Ver el proyecto"),
                _ => ("Older releases", "Visit project"),
            };
            let mut labels = pack_labels(lang, CHROME_LABELS);
            labels[4] = Some(releases.into());
            labels[7] = Some(project.into());
            encode_labels(labels)
        };
        let styles = if tab == 0 && notes == v.notes.text {
            v.notes.styles.as_str()
        } else {
            ""
        };
        format!(
            "{} {} {} {} {} {tab} {} {} {language}{styles}{labels}\n{status}\n{}{}\n{heading}\n{}\n{}\n{}",
            v.percent,
            self.prefs.auto_play,
            !v.busy() && !v.phase.fatal(),
            !v.busy(),
            v.phase.offer().map_or(u8::from(v.phase == Phase::OfferFrenchPack), |offer| offer.code()),
            u8::from(!COMMUNITY_URL.is_empty() && !self.app.preview),
            u8::from(self.sending.is_some()),
            self.tr("Version installée : ", "Installed version: "),
            v.installed,
            v.play_label(lang),
            v.secondary_label(lang),
            notes.replace('\r', "")
        )
    }

    fn renderer_language(&self) -> String {
        let v = &self.view;
        let p = &v.pack;
        let title = if p.picker_title.is_empty() {
            self.tr("Langue du jeu", "Game language")
        } else {
            p.picker_title.clone()
        };
        let enabled = v.ready && !v.busy() && !v.phase.has_offer() && !v.phase.fatal() && !self.app.preview;
        format!("{} {}\n{}\n{}\n{}", u8::from(enabled), u8::from(p.picker_pending),
            title.replace(['\r', '\n'], " "),
            p.picker_status.replace(['\r', '\n'], " "),
            self.tr("Annuler", "Cancel"))
    }

    fn renderer_action(&mut self, action: &str) {
        if let Some(fields) = action.strip_prefix("feedback:") {
            if let Some((body, email)) = decode_feedback(fields) {
                self.send(body, email);
            }
            return;
        }
        let source = self.app.source.get();
        let home = "https://arcanum-renaissance.org/";
        let url = match action {
            "github" => source.map_or(home, |s| s.repository.as_str()),
            "releases" => source.map_or(home, |s| s.releases.as_str()),
            "discord" => DISCORD_URL,
            _ => return self.action(action),
        };
        #[cfg(windows)]
        crate::platform::open_url(url);
        #[cfg(unix)]
        let url = url.to_owned();
        #[cfg(unix)]
        let opener = if cfg!(target_os = "macos") {
            "open"
        } else {
            "xdg-open"
        };
        #[cfg(unix)]
        thread::spawn(move || {
            let _ = Command::new(opener).arg(url).status();
        });
    }
}

fn decode_feedback(fields: &str) -> Option<(String, String)> {
    let (body, email) = fields.split_once(':').unwrap_or((fields, ""));
    let decode = |hex: &str| String::from_utf8(hex::decode(hex).ok()?).ok();
    Some((decode(body)?, decode(email)?))
}

fn publish_state(dir: &Path, name: &str) -> io::Result<()> {
    let source = dir.join(format!("{name}.new"));
    let destination = dir.join(name);
    // SDL opens files without FILE_SHARE_DELETE. Allow a concurrent Windows
    // read to finish before publishing the next complete state.
    #[cfg(windows)]
    for _ in 0..10 {
        match fs::rename(&source, &destination) {
            Err(e) if matches!(e.raw_os_error(), Some(5 | 32)) => {
                thread::sleep(Duration::from_millis(5));
            }
            result => return result,
        }
    }
    fs::rename(source, destination)
}

fn write_state(dir: &Path, text: &str, language: &str, picker: &str) -> io::Result<()> {
    let write = |name: &str, data: &str| {
        let mut options = fs::OpenOptions::new();
        #[cfg(unix)]
        options.mode(0o600);
        options.create(true).truncate(true).write(true).open(dir.join(name))?
            .write_all(data.as_bytes())
    };
    write("state.txt.privacy", &community_notice(language))?;
    write("state.txt.language.new", picker)?;
    publish_state(dir, "state.txt.language")?;
    write("state.txt.new", text)?;
    publish_state(dir, "state.txt")
}

#[cfg(windows)]
fn stop(child: &mut Child) {
    let _ = child.kill();
    let _ = child.wait();
}

#[cfg(unix)]
fn stop(child: &mut Child) {
    unsafe {
        libc::kill(child.id() as i32, libc::SIGINT);
    }
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(2) {
        if let Ok(Some(_)) = child.try_wait() {
            return;
        }
        thread::sleep(Duration::from_millis(20));
    }
    let _ = child.kill();
    let _ = child.wait();
}

// Some(status) means the renderer exited by itself. A failure returned by
// app.launch() must never trigger the renderer's own software fallback.
fn attempt(
    app: &Arc<App>,
    prefs: Preferences,
    driver: &str,
    force: bool,
    log: &ProcessLog,
) -> Result<Option<ExitStatus>> {
    let work = tempfile::Builder::new()
        .prefix("renaissance-ui-")
        .tempdir()?;
    let dir = work.path();
    let mut ui = Controls::new(app, prefs);
    let mut last = ui.renderer_state();
    let mut last_language = ui.renderer_language();
    write_state(dir, &last, &ui.prefs.language, &last_language)?;
    let renderer = app.root.join(RENDERER);
    // Windows locks running executables. Keep the installed renderer replaceable
    // while the update worker commits a new package.
    #[cfg(windows)]
    let renderer = {
        let local = dir.join("renaissance-launcher-ui.exe");
        fs::copy(renderer, &local)?;
        local
    };
    let mut command = Command::new(renderer);
    command
        .current_dir(&app.root)
        .arg(dir.join("state.txt"))
        .arg(app.root.join("ArcanumModern/launcher/background.png"))
        .arg(app.root.join("modern-ui/Book.ttf"))
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if force {
        command.env("SDL_RENDER_DRIVER", "software");
        #[cfg(target_os = "linux")]
        crate::platform::software(&mut command);
    } else if !driver.is_empty() {
        command.env("SDL_RENDER_DRIVER", driver);
    } else {
        command.env_remove("SDL_RENDER_DRIVER");
    }
    let mut child = command.spawn()?;
    let output = child.stdout.take().unwrap();
    let mut err = child.stderr.take().unwrap();
    let (tx, rx) = mpsc::sync_channel(16);
    thread::spawn(move || {
        for event in BufReader::new(output).lines().map_while(Result::ok) {
            if tx.send(event).is_err() {
                break;
            }
        }
    });
    let mut log = log.clone();
    let diagnostics = thread::spawn(move || {
        let mut buf = [0; 8192];
        while let Ok(n) = err.read(&mut buf) {
            if n == 0 {
                break;
            }
            let _ = io::stderr().write_all(&buf[..n]);
            let _ = log.write_all(&buf[..n]);
        }
    });
    let next = loop {
        match rx.recv_timeout(Duration::from_millis(TICK_MS.into())) {
            Ok(action) => ui.renderer_action(&action),
            Err(mpsc::RecvTimeoutError::Disconnected) => {
                let status = child.wait()?;
                let _ = diagnostics.join();
                return Ok(Some(status));
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
        }
        let next = ui.tick();
        let state = ui.renderer_state();
        let language = ui.renderer_language();
        if last != state || last_language != language {
            if let Err(e) = write_state(dir, &state, &ui.prefs.language, &language) {
                break Err(e);
            }
            last = state;
            last_language = language;
        }
        if next != Next::Wait {
            break Ok(next);
        }
    };
    stop(&mut child);
    let _ = diagnostics.join();
    if next? == Next::Launch {
        app.launch()?;
    }
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn feedback_fields_are_separate_and_optional() {
        let body = "Feedback: première ligne\nSecond line";
        let email = "a+b@example.org";
        let hex = hex::encode(body);
        assert_eq!(decode_feedback(&hex), Some((body.into(), String::new())));
        assert_eq!(
            decode_feedback(&format!("{hex}:{}", hex::encode(email))),
            Some((body.into(), email.into()))
        );
        assert!(decode_feedback(&format!("{hex}:ff")).is_none());
        assert!(decode_feedback(&format!("{hex}:00:00")).is_none());
    }

    #[cfg(windows)]
    #[test]
    fn renderer_read_does_not_interrupt_state_updates() -> Result<()> {
        use std::os::windows::fs::OpenOptionsExt;
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("state.txt");
        write_state(dir.path(), "old", "en", "")?;
        let reader = fs::OpenOptions::new().read(true).share_mode(1).open(&path)?;
        let release = thread::spawn(move || {
            thread::sleep(Duration::from_millis(10));
            drop(reader);
        });
        write_state(dir.path(), "ready", "en", "")?;
        release.join().unwrap();
        assert_eq!(fs::read_to_string(path)?, "ready");
        Ok(())
    }

    #[test]
    fn legacy_renderer_protocol() -> Result<()> {
        let _labels = crate::TEST_LABELS.lock().unwrap();
        let tmp = tempfile::tempdir()?;
        let app = App::new(tmp.path().to_owned(), vec![], true);
        app.source.set(crate::source::Source::parse(crate::source::GITHUB_FIXTURE)?).unwrap();
        // The SDL reader expects nine fields, then one line per control.
        // These values come from the original launcher preview.
        for (locale, language, status, title, feedback) in [
            (
                0,
                "en",
                "Downloading v2.2.1 · 64%",
                "RELEASE NOTES",
                "Feedbacks",
            ),
            (
                1,
                "fr",
                "Téléchargement de v2.2.1 · 64 %",
                "NOTES DE VERSION",
                "Feedbacks",
            ),
            (
                2,
                "es",
                "Descargando v2.2.1 · 64%",
                "NOTAS DE LA VERSIÓN",
                "Opiniones",
            ),
        ] {
            let mut ui = Controls::new(
                &app,
                Preferences {
                    language: language.into(),
                    auto_play: false,
                },
            );
            for (action, tab, heading) in [
                ("news", 0, format!("{title} · v2.2.1")),
                ("feedback", 1, feedback.to_owned()),
            ] {
                ui.renderer_action(action);
                assert!(ui.tick() == Next::Wait);
                let state = ui.renderer_state();
                let lines: Vec<_> = state.splitn(7, '\n').collect();
                assert_eq!(lines[0].contains("|md1:"), tab == 0);
                assert_eq!(lines[0].split('|').next().unwrap(), format!("64 false true true 0 {tab} 0 0 {locale}"));
                assert_eq!(lines[1], status);
                assert!(lines[2].ends_with(crate::BUILD_VERSION));
                assert_eq!(lines[3], heading);
                assert_eq!(lines[4], ui.view.play_label(language));
                assert_eq!(lines[5], ui.view.secondary_label(language));
                assert!(!lines[6].is_empty() && !state.contains('\r'));
            }
        }
        Ok(())
    }

    #[test]
    fn installed_catalogue_labels_follow_switches_without_changing_the_old_state() -> Result<()> {
        use sha2::{Digest, Sha256};
        let _labels = crate::TEST_LABELS.lock().unwrap();
        let tmp = tempfile::tempdir()?;
        let root = tmp.path();
        let packs = root.join("modern-ui/language-packs");
        let engine = crate::BUILD_VERSION;
        let ru = ["Новости", "Отклики", "Удалить", "Обновить список",
            "Прежние выпуски", "Отправить", "Личные данные", "Поставить звезду"];
        let uk = ["Новини", "Відгуки", "Видалити", "Оновити список",
            "Попередні випуски", "Надіслати", "Особисті дані", "Поставити зірку"];
        // Fixed protocol order, independent of the producer's table.
        let keys = ["News", "Feedbacks", "Remove", "Refresh",
            "Older releases on GitHub", "Send", "Privacy", "You like it? Star it on GitHub!"];
        for (locale, captions) in [("ru", ru), ("uk", uk)] {
            let path = packs.join(locale);
            fs::create_dir_all(&path)?;
            let table = keys.into_iter().zip(captions)
                .map(|(key, value)| format!("{key}\t{value}\n"))
                .collect::<String>();
            fs::write(path.join("interface.tsv"), &table)?;
            fs::write(path.join("pack.json"), serde_json::to_vec(&serde_json::json!({
                "format": 1, "locale": locale, "name": "Fixture", "author": "Test",
                "license": "MIT", "version": "1.0.0", "minimum": engine,
                "maximum": engine, "editions": ["en", "fr"], "encoding": "utf-8",
                "files": {"interface.tsv": hex::encode(Sha256::digest(table))}
            }))?)?;
        }
        let app = App::new(root.to_owned(), vec![], false);
        app.source.set(crate::source::Source::parse(crate::source::GITHUB_FIXTURE)?).unwrap();
        app.set(|v| v.ready = true);
        let mut ui = Controls::new(&app, Preferences {
            language: "en".into(),
            auto_play: false,
        });
        let mut prev = String::new();
        for (locale, selected, expected) in [
            ("ru", "ru", ru.join("\t")),
            ("uk", "uk", uk.join("\t")),
            ("en", "off", String::new()),
        ] {
            fs::write(packs.join("selected"), format!("{selected}\n"))?;
            app.prepare_packs(); // No upgrade phase or network, just validate/read installed TSV.
            assert!(ui.tick() == Next::Wait);
            assert_eq!(ui.prefs.language, locale);
            for (packs_open, feedback, picker, tab) in [
                (false, false, false, 0), (true, false, false, 2),
                (false, true, false, 1), (false, false, true, 3),
            ] {
                app.set(|v| {
                    v.pack.open = packs_open;
                    v.pack.picker_open = picker;
                });
                ui.feedback = feedback;
                assert!(ui.tick() == Next::Wait);
                let state = ui.renderer_state();
                let rows: Vec<_> = state.splitn(7, '\n').collect();
                let (legacy, labels) = rows[0].split_once("\tlabels-v1\t").unwrap_or((rows[0], ""));
                assert_eq!(legacy.split_ascii_whitespace().count(), 9);
                assert_eq!(legacy.split_ascii_whitespace().nth(5), Some(tab.to_string().as_str()));
                assert_eq!(labels, expected, "{locale}, page {tab}");
                assert!(legacy.split('|').next().unwrap().ends_with(" 0")); // RU/UK do not extend the numeric locale.
                assert_eq!(rows[4], ui.view.play_label(locale));
                if tab == 0 {
                    assert_ne!(prev, state); // Changes to the labels alone reach the normal writer.
                    prev = state;
                }
            }
            assert_eq!(fs::read_to_string(packs.join("selected"))?, format!("{selected}\n"));
        }
        Ok(())
    }

    #[test]
    fn renderer_label_fields_are_bounded_and_do_not_create_wire_lines() {
        let _labels = crate::TEST_LABELS.lock().unwrap();
        let max = "Я".repeat(LABEL_LIMIT / 2);
        crate::text::set_labels("ru", "en", std::collections::HashMap::from([
            ("News".to_owned(), max.clone()),
            ("Feedbacks".to_owned(), format!("{max}Я")),
            ("Remove".to_owned(), "Убрать\nвыбор".into()),
            ("Refresh".to_owned(), "Обновить\tвыбор".into()),
        ]));
        let labels = renderer_labels("ru");
        let fields: Vec<_> = labels.strip_prefix("\tlabels-v1\t").unwrap().split('\t').collect();
        assert_eq!(fields.len(), CHROME_LABELS.len());
        assert_eq!(fields[0], max);
        assert!(fields[1..4].iter().all(|field| field.is_empty()));
        assert!(!labels.contains(['\n', '\r', '\0']));
        assert!(renderer_labels("uk").is_empty());
        for locale in ["en", "fr", "es"] {
            crate::text::set_labels(locale, "en", std::collections::HashMap::from([
                ("News".to_owned(), "Fixture".to_owned()),
            ]));
            assert!(renderer_labels(locale).is_empty(), "{locale}");
        }
        crate::text::set_labels("en", "en", std::collections::HashMap::new());
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn launcher_renderer_crash_fallback() -> Result<()> {
        use std::os::unix::fs::PermissionsExt;
        for mode in ["crash", "error", "explicit", "both"] {
            let tmp = tempfile::tempdir()?;
            let root = tmp.path();
            let renderer = root.join(RENDERER);
            fs::create_dir_all(renderer.parent().unwrap())?;
            fs::write(
                &renderer,
                format!(
                    r#"#!/bin/sh
ulimit -c 0
printf '%s\n' "$SDL_RENDER_DRIVER" >> attempts
echo 'renderer diagnostic' >&2
if [ "$SDL_RENDER_DRIVER" = software ] && [ "{mode}" != both ]; then exit 0; fi
if [ "{mode}" = error ]; then exit 1; fi
kill -SEGV $$
"#
                ),
            )?;
            fs::set_permissions(renderer, fs::Permissions::from_mode(0o755))?;
            let a = App::new(root.to_owned(), vec![], true);
            let driver = if mode == "explicit" { "vulkan" } else { "" };
            let result = show(&a, crate::load_preferences(root), driver, false);
            assert_eq!(result.is_ok(), mode == "crash", "{mode}: {result:?}");
            let attempts = fs::read_to_string(root.join("attempts"))?;
            let want = if matches!(mode, "crash" | "both") {
                2
            } else {
                1
            };
            assert_eq!(attempts.lines().count(), want);
            let log = fs::read_to_string(root.join("ArcanumModern/launcher-ui.log"))?;
            for entry in [
                "process_start",
                "renderer diagnostic",
                "process_exit",
                "elapsed_ms=",
            ] {
                assert!(log.contains(entry), "missing {entry} in {log}");
            }
        }
        Ok(())
    }
}
