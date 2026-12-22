use crate::*;
use std::process::Command;

const HELPER: &str = if cfg!(windows) {
    "ArcanumModern/uap/uap-helper.exe"
} else {
    "ArcanumModern/uap/uap-helper"
};

impl View {
    pub fn busy(&self) -> bool {
        self.pack.working
            || matches!(
                self.phase,
                Phase::Installing | Phase::Probing | Phase::Preparing(_) | Phase::FrenchPackChoice(_)
            )
    }
    pub fn auto_start(&self) -> bool {
        !self.pack.open && !self.pack.picker_open && !self.pack.working
            && self.ready
            && !self.phase.fatal()
            && !self.phase.preparation_failed()
    }
    pub fn play_label(&self, language: &str) -> String {
        if self.phase.has_offer() {
            localized(
                language,
                "Continuer sans installer",
                "Continue without installing",
            )
        } else if !self.ready {
            localized(language, "Jouer sans mise à jour", "Play without updating")
        } else {
            localized(language, "Jouer", "Play")
        }
    }
    pub fn secondary_label(&self, language: &str) -> String {
        if self.phase.has_offer() {
            localized(language, "Installer", "Install")
        } else {
            localized(
                language,
                "Lancer le jeu automatiquement",
                "Launch the game automatically",
            )
        }
    }
    pub fn heading(&self, language: &str) -> String {
        if matches!(self.phase, Phase::OfferFrenchPack | Phase::FrenchPackChoice(_) | Phase::FrenchPackFailed) {
            return "Arcanum en français".into();
        }
        if matches!(
            self.phase,
            Phase::Probing | Phase::Preparing(_) | Phase::Awaiting(_) | Phase::PreparationFailed
        ) {
            return "UAP 2.0.2 / Hotfixes 1.2.0".into();
        }
        let mut s = localized(language, "NOTES DE VERSION", "RELEASE NOTES");
        if !self.tag.is_empty() {
            s.push_str(" · ");
            s.push_str(&self.tag);
        }
        s
    }
    pub fn notes(&self, language: &str) -> String {
        match self.phase {
            Phase::OfferFrenchPack => return "Votre jeu est en anglais. Voulez-vous installer les textes et les voix de la campagne en français ?\r\n\r\nLe téléchargement fait environ 256 Mo. Vous pourrez revenir à l’anglais dans le menu Langue du jeu.\r\n\r\nSi vous continuez sans installer, le lanceur retiendra votre choix.".into(),
            Phase::FrenchPackChoice(true) => return "Téléchargement et vérification du pack français…".into(),
            Phase::FrenchPackFailed => return "Le pack français n’a pas pu être activé. Vous pouvez jouer en anglais ou réessayer depuis le menu Game language.".into(),
            _ => {}
        }
        if let Phase::Awaiting(offer) = self.phase {
            let edition = if offer.language() == "fr" {
                localized(language, "français", "French")
            } else {
                localized(language, "anglais", "English")
            };
            let text=match (language,offer.hotfix()){
                ("es",true)=>"¿Instalar las correcciones 1.2.0 del UAP en %s? Se conservará tu UAP. Se descargarán 1,1 MB y se hará una copia verificada de tus partidas. Será necesario regenerar los mapas HD. Algunas correcciones solo afectan a partidas nuevas.\r\n\r\nSi continúas sin instalar, se recordará tu decisión.".into(),
                ("es",false)=>"¿Instalar el UAP 2.0.2 (Base y Race Mod) y los Hotfixes 1.2.0 en %s? El UAP modifica misiones, objetos y razas y puede causar incompatibilidades en partidas en curso.\r\n\r\nSe descargarán unos 485 MB. Reserva 2 GB más la copia verificada de tus partidas. Se conservarán los originales. Será necesario regenerar los mapas HD.\r\n\r\nSi continúas sin instalar, se recordará tu decisión.".into(),
                (_,true)=>localized(language,"Installer les UAP Hotfixes 1.2.0 en %s ?\r\n\r\nIls corrigent des dialogues, des objets et des zones. Votre installation UAP sera conservée.\r\n\r\nTéléchargement : environ 1,1 Mo. Vos sauvegardes seront copiées et vérifiées avant activation. Les cartes HD devront être préparées à nouveau. Certaines corrections peuvent ne pas être rétroactives dans une partie existante.\r\n\r\nContinuer sans installer : mémoriser le refus et conserver la version actuelle.","Install UAP Hotfixes 1.2.0 in %s?\r\n\r\nThey fix dialogues, items and areas. Your existing UAP installation will be preserved.\r\n\r\nDownload: about 1.1 MB. Saved games will be backed up and verified before activation. HD maps will need to be prepared again. Some fixes may not apply retroactively to existing saves.\r\n\r\nContinue without installing: remember this choice and keep the current installation."),
                (_,false)=>localized(language,"Installer l'UAP 2.0.2 (Base + Race Mod) et les Hotfixes 1.2.0 en %s ?\r\n\r\nL'UAP modifie les quêtes, scripts, caractéristiques, objets et races. Une partie existante peut présenter des blocages ou des incompatibilités.\r\n\r\nVos sauvegardes seront copiées et vérifiées avant activation. Les archives d'origine seront conservées.\r\n\r\nTéléchargement : environ 485 Mo. Prévoyez 2 Go libres, plus la sauvegarde de vos parties. Les cartes HD devront être préparées à nouveau.\r\n\r\nContinuer sans installer : mémoriser le refus et lancer le jeu sans UAP.","Install UAP 2.0.2 (Base + Race Mod) and Hotfixes 1.2.0 in %s?\r\n\r\nUAP changes quests, scripts, statistics, items and races. Existing campaigns may encounter blocked quests or incompatibilities.\r\n\r\nSaved games will be backed up and verified before activation. Original game archives are preserved.\r\n\r\nDownload: about 485 MB. Allow 2 GB of free space plus your save backup. HD maps will need to be prepared again.\r\n\r\nContinue without installing: remember this choice and play without UAP."),
            };
            return text.replace("%s", &edition);
        }
        if self.phase == Phase::PreparationFailed {
            if language == "es" {
                return "No se pudo completar la instalación. Puedes seguir jugando con los archivos anteriores. No se ha activado ningún parche parcial.\r\n\r\nConsulta ArcanumModern/launcher.log, modern-ui/uap-probe.log y preparation.log en la carpeta correspondiente de modern-ui (uap-en, uap-fr o uap-hotfix).".into();
            }
            return localized(language,"La préparation de l'UAP ou des Hotfixes n'a pas abouti. Aucun patch partiel n'est activé. Vous pouvez lancer le jeu avec les données déjà installées.\r\n\r\nConsultez ArcanumModern/launcher.log et le journal preparation.log dans modern-ui/uap-en, modern-ui/uap-fr ou modern-ui/uap-hotfix. Le contrôle initial est dans modern-ui/uap-probe.log.","UAP or Hotfix preparation did not finish. No partial patch is activated. You can play using the data already installed.\r\n\r\nSee ArcanumModern/launcher.log and preparation.log under modern-ui/uap-en, modern-ui/uap-fr or modern-ui/uap-hotfix. The initial check is logged in modern-ui/uap-probe.log.");
        }
        if self.notes.text.is_empty() {
            return localized(
                language,
                "Les notes de la dernière release s’afficheront ici.",
                "The latest release notes will appear here.",
            );
        }
        self.notes.text.clone()
    }
}

fn supported() -> bool {
    if !cfg!(target_os = "macos") {
        return true;
    }
    Command::new("/usr/bin/uname")
        .arg("-r")
        .output()
        .ok()
        .filter(|o| o.status.success())
        .and_then(|o| {
            String::from_utf8_lossy(&o.stdout)
                .split('.')
                .next()?
                .parse::<u32>()
                .ok()
        })
        .is_some_and(|major| major >= 22)
}

impl App {
    pub fn respond(&self, install: bool) {
        let mut view = self.state.lock().unwrap();
        if view.phase == Phase::OfferFrenchPack {
            view.phase = Phase::FrenchPackChoice(install);
            self.changed.notify_one();
        } else if let Phase::Awaiting(offer) = view.phase {
            view.phase = Phase::Preparing(offer.response(install));
            view.stage = "check".into();
            self.changed.notify_one();
        }
    }

    fn wait_for_choice(&self, offer: Offer) -> Option<Mode> {
        let mut view = self.state.lock().unwrap();
        view.pack.open = false;
        view.phase = Phase::Awaiting(offer);
        view.percent = 0;
        let view = self
            .changed
            .wait_while(view, |v| {
                v.phase == Phase::Awaiting(offer) && !self.stopped()
            })
            .unwrap();
        // Closing an unanswered offer must never record a refusal. Once accepted,
        // let the helper finish even if the UI exits unexpectedly.
        match view.phase {
            Phase::Preparing(mode) => Some(mode),
            _ => None,
        }
    }

    pub fn prepare_uap(&self) -> Result<()> {
        if !supported() {
            return Ok(());
        }
        ensure!(
            self.root.join(HELPER).exists(),
            "UAP helper missing: {HELPER}"
        );
        let previous = self.phase();
        self.set_phase(Phase::Probing);
        let probe = self.helper(Mode::Probe, "auto", None)?;
        if self.stopped() {
            return Ok(());
        }
        if probe == 0 {
            self.set_phase(previous);
            return Ok(());
        }
        let offer = Offer::try_from(probe)
            .map_err(|code| anyhow::anyhow!("UAP probe exited with {code}"))?;
        let Some(mode) = self.wait_for_choice(offer) else {
            self.set_phase(previous);
            return Ok(());
        };
        let lang = offer.language();
        let work = if offer.hotfix() {
            self.root.join("modern-ui/uap-hotfix").join(lang)
        } else {
            self.root.join(format!("modern-ui/uap-{lang}"))
        };
        let exit = self.helper(mode, lang, Some(&work))?;
        ensure!(exit == 0, "UAP {}: exit {exit}", mode.as_str());
        self.set_phase(previous);
        Ok(())
    }

    fn helper(&self, mode: Mode, lang: &str, work: Option<&Path>) -> Result<i32> {
        let log = work
            .map(|p| p.join("preparation.log"))
            .unwrap_or_else(|| self.root.join("modern-ui/uap-probe.log"));
        mkdir(log.parent().unwrap())?;
        let mut options = fs::OpenOptions::new();
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        let file = options.create(true).append(true).open(log)?;
        let mut cmd = Command::new(self.root.join(HELPER));
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        let mut child = cmd
            .current_dir(&self.root)
            .arg("--game")
            .arg(&self.root)
            .args(["--mode", mode.as_str(), "--language", lang])
            .stdout(file.try_clone()?)
            .stderr(file)
            .spawn()?;
        loop {
            if let Some(status) = child.try_wait()? {
                return Ok(status.code().unwrap_or(-1));
            }
            // Never interrupt an accepted backup or activation.
            if let Some(dir) = work {
                if let Ok(progress) = fs::read_to_string(dir.join("progress")) {
                    let mut fields = progress.split_whitespace();
                    if let (Some(stage), Some(p), None) = (
                        fields.next(),
                        fields.next().and_then(|s| s.parse::<i32>().ok()),
                        fields.next(),
                    ) {
                        if (0..=100).contains(&p) {
                            self.set(|v| {
                                v.stage = stage.into();
                                v.percent = p;
                            });
                        }
                    }
                }
            } else if self.stopped() {
                let _ = child.kill();
                child.wait()?;
                return Ok(-1);
            }
            thread::sleep(Duration::from_millis(100));
        }
    }
}

#[cfg(test)]
pub mod tests {
    use super::*;
    use tempfile::tempdir;

    #[cfg(windows)]
    #[used]
    #[link_section = ".CRT$XCU"]
    static CHILD: extern "C" fn() = fixture_child;

    #[cfg(windows)]
    extern "C" fn fixture_child() {
        if !std::env::current_exe().unwrap().ends_with("uap-helper.exe")
            || !Path::new("probe-code").exists()
        {
            return;
        }
        let args: Vec<_> = std::env::args().skip(1).collect();
        assert_eq!(&args[0], "--game");
        assert_eq!(Path::new(&args[1]), std::env::current_dir().unwrap());
        assert_eq!(&args[2], "--mode");
        assert_eq!(&args[4], "--language");
        let (mode, language) = (&args[3], &args[5]);
        writeln!(
            fs::OpenOptions::new()
                .create(true)
                .append(true)
                .open("uap-calls")
                .unwrap(),
            "{mode} {language}"
        )
        .unwrap();
        if mode == "probe" {
            std::process::exit(fs::read_to_string("probe-code").unwrap().parse().unwrap());
        }
        let work = if mode.ends_with("-hotfix") {
            format!("modern-ui/uap-hotfix/{language}")
        } else {
            format!("modern-ui/uap-{language}")
        };
        fs::write(format!("{work}/progress"), "backup 63").unwrap();
        thread::sleep(Duration::from_millis(250));
        println!("fixture helper log");
        std::process::exit(i32::from(Path::new("helper-fail").exists()));
    }

    pub fn fixture_helper(root: &Path, probe: i32, fail: bool) -> Result<()> {
        let path = root.join(HELPER);
        fs::create_dir_all(path.parent().unwrap())?;
        fs::write(root.join("probe-code"), probe.to_string())?;
        if fail {
            fs::write(root.join("helper-fail"), b"")?;
        }
        #[cfg(windows)]
        fs::copy(std::env::current_exe()?, path)?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::write(
                &path,
                r#"#!/bin/sh
[ "$1" = --game ] && [ "$2" -ef . ] && [ "$3" = --mode ] && [ "$5" = --language ] || exit 9
echo "$4 $6" >> uap-calls
[ "$4" != probe ] || exit "$(cat probe-code)"
case "$4" in
*-hotfix) dir="modern-ui/uap-hotfix/$6" ;;
*) dir="modern-ui/uap-$6" ;;
esac
echo 'backup 63' > "$dir/progress"
sleep 0.25
echo 'fixture helper log'
[ ! -f helper-fail ]
"#,
            )?;
            fs::set_permissions(path, fs::Permissions::from_mode(0o755))?;
        }
        Ok(())
    }

    #[test]
    fn edition_choice_progress_and_failure() -> Result<()> {
        if !supported() {
            return Ok(());
        }
        for probe in 20..=23 {
            for choice in [Some(false), Some(true), None] {
                let tmp = tempdir()?;
                let root = tmp.path();
                fixture_helper(root, probe, choice.is_none())?;
                let app = App::new(root.into(), vec![], false);
                app.set_phase(Phase::Offline);
                let worker = app.clone();
                let done = thread::spawn(move || worker.prepare_uap());
                let start = Instant::now();
                while app.phase().offer().is_none() {
                    assert!(start.elapsed() < Duration::from_secs(8) && !done.is_finished());
                    thread::sleep(Duration::from_millis(10));
                }
                let v = app.snapshot();
                let lang = if probe % 2 == 0 { "fr" } else { "en" };
                assert_eq!(v.phase.offer().unwrap().language(), lang);
                assert!(!v.ready && !v.auto_start());
                assert!(v
                    .notes("en")
                    .contains(if lang == "fr" { "French" } else { "English" }));
                assert!(v
                    .notes("fr")
                    .contains(if lang == "fr" { "français" } else { "anglais" }));
                assert!(v.notes("es").contains("¿Instalar"));
                let install = choice.unwrap_or(true);
                app.respond(install);
                app.respond(!install);
                assert_eq!(done.join().unwrap().is_ok(), choice.is_some());
                let v = app.snapshot();
                assert_eq!(
                    (v.phase.offer(), v.percent, v.stage.as_str()),
                    (None, 63, "backup")
                );
                if choice.is_some() {
                    assert_eq!(v.phase, Phase::Offline);
                }
                let mode = if install { "install" } else { "decline" };
                let suffix = if probe >= 22 { "-hotfix" } else { "" };
                assert_eq!(
                    fs::read_to_string(root.join("uap-calls"))?,
                    format!("probe auto\n{mode}{suffix} {lang}\n")
                );
                let work = if probe >= 22 {
                    format!("uap-hotfix/{lang}")
                } else {
                    format!("uap-{lang}")
                };
                assert!(fs::read_to_string(
                    root.join(format!("modern-ui/{work}/preparation.log"))
                )?
                .contains("fixture helper log"));
            }
        }
        Ok(())
    }

    #[test]
    fn skip_update_still_probes_close_is_not_decline() -> Result<()> {
        let _labels = TEST_LABELS.lock().unwrap();
        if !supported() {
            return Ok(());
        }
        for code in [0, 1, 21] {
            let tmp = tempdir()?;
            fixture_helper(tmp.path(), code, false)?;
            let app = App::new(tmp.path().into(), vec![], false);
            app.cancel();
            let worker = app.clone();
            let done = thread::spawn(move || worker.run());
            if code == 21 {
                let start = Instant::now();
                while app.phase().offer().is_none() {
                    assert!(start.elapsed() < Duration::from_secs(8) && !done.is_finished());
                    thread::sleep(Duration::from_millis(5));
                }
                assert!(!app.snapshot().ready);
                app.stop();
            }
            done.join().unwrap();
            let v = app.snapshot();
            assert!(v.ready && !v.phase.fatal());
            if code == 0 {
                assert_eq!(v.phase, Phase::Skipped);
            }
            if code == 1 {
                assert_eq!(v.phase, Phase::PreparationFailed);
                assert!(!v.auto_start());
            }
            assert_eq!(
                fs::read_to_string(tmp.path().join("uap-calls"))?,
                "probe auto\n"
            );
        }
        Ok(())
    }
}
