//! Shared controls for the native Windows window and the SDL renderer.
use crate::{
    community_notice, save_preferences, send_feedback,
    text::{localized, status_text},
    App, Phase, Preferences, View, COMMUNITY_URL, RELEASES_URL, REPOSITORY_URL,
};
use anyhow::Result;
use std::{
    sync::{mpsc, Arc},
    thread,
    time::Instant,
};

#[cfg_attr(windows, path = "ui_windows.rs")]
#[cfg_attr(unix, path = "ui_unix.rs")]
mod native;
pub use native::show_launcher;

const COUNTDOWN: u64 = 4;
const TICK_MS: u32 = 100;
const DISCORD_URL: &str = "https://discord.gg/QNAjr6fHVf";

#[derive(PartialEq, Eq)]
enum Next {
    Wait,
    Close,
    Launch,
}

struct Controls {
    app: Arc<App>,
    prefs: Preferences,
    view: View,
    ready_at: Option<Instant>,
    play: bool,
    closing: bool,
    feedback: bool,
    feedback_status: String,
    sending: Option<mpsc::Receiver<String>>,
}
impl Controls {
    fn new(app: &Arc<App>, prefs: Preferences) -> Self {
        Self {
            app: app.clone(),
            prefs,
            view: app.snapshot(),
            ready_at: None,
            play: false,
            closing: false,
            feedback: false,
            feedback_status: String::new(),
            sending: None,
        }
    }

    fn tr(&self, fr: &str, en: &str) -> String {
        localized(&self.prefs.language, fr, en)
    }

    fn seconds_left(&self) -> u64 {
        COUNTDOWN.saturating_sub(self.ready_at.map_or(0, |t| t.elapsed().as_secs()))
    }

    fn auto_start(&self) -> bool {
        !self.feedback && self.view.auto_start() && self.prefs.auto_play
    }

    fn can_send(&self) -> bool {
        self.sending.is_none() && !COMMUNITY_URL.is_empty() && !self.app.preview
    }

    fn feedback_label(&self) -> String {
        if self.sending.is_some() {
            self.tr("Envoi…", "Sending…")
        } else if COMMUNITY_URL.is_empty() {
            if cfg!(windows) {
                self.tr(
                    "Service non configuré : aucun envoi.",
                    "Service not configured: sending unavailable.",
                )
            } else {
                self.tr(
                    "Service non configuré : aucun envoi ni collecte.",
                    "Service not configured: no sending or collection.",
                )
            }
        } else if self.feedback_status.is_empty() {
            self.tr(
                "10–2000 caractères. Message et version envoyés au développeur.",
                "10–2000 characters. Message and version sent to the developer.",
            )
        } else {
            self.feedback_status.clone()
        }
    }

    fn email_label(&self) -> String {
        self.tr("E-mail pour la réponse (facultatif)", "Email for replies (optional)")
    }

    fn send(&mut self, body: String, email: String) {
        if !self.can_send() {
            return;
        }
        if !crate::valid_feedback_email(&email) {
            self.feedback_status = self.tr(
                "Saisissez une adresse e-mail valide ou laissez le champ vide.",
                "Enter a valid email address or leave it blank.",
            );
            return;
        }
        let (tx, rx) = mpsc::channel();
        self.sending = Some(rx);
        let lang = self.prefs.language.clone();
        thread::spawn(move || {
            let status = if send_feedback(&body, &email).is_ok() {
                localized(
                    &lang,
                    "Merci, votre retour a été envoyé.",
                    "Thank you, your feedback was sent.",
                )
            } else {
                localized(
                    &lang,
                    "Envoi impossible. Vérifiez la connexion et le texte (10–2000 caractères).",
                    "Could not send. Check connection and text (10–2000 characters).",
                )
            };
            let _ = tx.send(status);
        });
    }

    fn action(&mut self, action: &str) {
        let v = self.app.snapshot();
        if v.phase == Phase::OfferFrenchPack && self.view.phase != v.phase && action != "quit" {
            return;
        }
        match action {
            "game-language" | "cancel-picker" | "close-picker" => {
                self.app.game_language_command(action);
                self.feedback = false;
                self.play = false;
                self.ready_at = Some(Instant::now());
                return;
            }
            command if command.starts_with("pick:") => {
                self.app.game_language_command(command);
                self.play = false;
                self.ready_at = Some(Instant::now());
                return;
            }
            "news" | "feedback" | "language" if !v.pack.working => {
                self.app.pack_command(if action == "language" {
                    "open"
                } else {
                    "close"
                });
                self.feedback = action == "feedback";
                self.play = false;
                self.ready_at = Some(Instant::now());
            }
            "play" | "auto" | "install" if v.phase.has_offer() => {
                self.play = false;
                self.app.respond(action != "play");
            }
            "play" if !v.busy() && !v.phase.fatal() => {
                self.play = true;
                self.app.cancel();
            }
            "quit" if !v.busy() => {
                self.closing = true;
                self.app.stop();
            }
            "auto" => {
                self.prefs.auto_play = !self.prefs.auto_play;
                self.ready_at = Some(Instant::now());
            }
            "previous" | "next" | "apply" | "remove" | "refresh" if v.pack.open => {
                self.app.pack_command(action);
                self.play = false;
            }
            _ => {}
        }
        if !self.app.preview && (cfg!(unix) || action == "auto") {
            save_preferences(&self.app.root, &self.prefs);
        }
    }

    // Snapshot once per tick, never hold the application lock while calling
    // the window system (which may dispatch more messages synchronously).
    fn tick(&mut self) -> Next {
        let v = self.app.snapshot();
        if !v.pack.language.is_empty() && self.prefs.language != v.pack.language {
            self.prefs.language.clone_from(&v.pack.language);
            if cfg!(windows) {
                self.feedback_status.clear();
            }
        }
        if v.pack.open || v.pack.picker_open || v.phase == Phase::OfferFrenchPack {
            self.feedback = false;
        }
        if let Some(rx) = &self.sending {
            if let Ok(status) = rx.try_recv() {
                self.feedback_status = status;
                self.sending = None;
            }
        }
        if v.phase.has_offer()
            || (v.phase.preparation_failed() && self.view.phase != v.phase)
        {
            self.play = false;
        }
        if v.ready {
            if self.view.pack.picker_pending && !v.pack.picker_pending {
                self.ready_at = Some(Instant::now());
            }
            self.ready_at.get_or_insert_with(Instant::now);
        } else {
            self.ready_at = None;
        }
        self.view = v;
        if (self.view.phase == Phase::RestartPending && self.sending.is_none())
            || (self.closing && (self.view.ready || self.app.preview))
        {
            return Next::Close;
        }
        if self.view.ready
            && !self.view.phase.fatal()
            && self.sending.is_none()
            && (self.play || (self.auto_start() && self.seconds_left() == 0))
        {
            return Next::Launch;
        }
        Next::Wait
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Mode, Offer};
    use std::time::Duration;

    fn controls(root: &std::path::Path) -> Controls {
        let app = App::new(root.to_owned(), vec![], false);
        Controls::new(
            &app,
            Preferences {
                language: "en".into(),
                auto_play: true,
            },
        )
    }

    #[test]
    fn auto_play_is_opt_in_and_survives_restart() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        let root = tmp.path();
        assert!(!crate::load_preferences(root).auto_play);
        std::fs::create_dir(root.join("modern-ui"))?;
        std::fs::write(
            root.join("modern-ui/launcher.json"),
            br#"{"language":"fr"}"#,
        )?;
        for enabled in [false, true, false] {
            let app = App::new(root.to_owned(), vec![], false);
            let mut ui = Controls::new(&app, crate::load_preferences(root));
            assert_eq!(ui.prefs.language, "fr");
            assert_eq!(ui.prefs.auto_play, enabled);
            app.set(|v| v.ready = true);
            ui.tick();
            ui.ready_at = Some(Instant::now() - Duration::from_secs(8));
            assert_eq!(ui.tick() == Next::Launch, enabled);
            ui.action("auto");
        }
        Ok(())
    }

    #[test]
    fn main_game_language_picker_and_advanced_management() -> Result<()> {
        let _labels = crate::TEST_LABELS.lock().unwrap();
        let tmp = tempfile::tempdir()?;
        let root = tmp.path();
        std::fs::create_dir(root.join("modern-ui"))?;
        let preferences = root.join("modern-ui/launcher.json");
        let unchanged = br#"{ "language": "en", "auto_play": true }"#;
        std::fs::write(&preferences, unchanged)?;
        let mut ui = controls(root);
        ui.app.set(|v| v.ready = true);
        let wait = |ui: &mut Controls| {
            let start = Instant::now();
            while ui.app.snapshot().pack.working {
                assert!(start.elapsed() < Duration::from_secs(3));
                thread::sleep(Duration::from_millis(10));
            }
            assert!(ui.tick() == Next::Wait);
        };

        ui.action("game-language");
        wait(&mut ui);
        assert!(ui.view.pack.picker_open && !ui.view.pack.open);
        assert!(ui.view.pack.picker_choices.iter().any(|entry| entry.command() == "language"));
        ui.ready_at = Some(Instant::now() - Duration::from_secs(8));
        assert!(ui.tick() == Next::Wait);

        ui.action("pick:download:off"); // not the advertised action
        assert!(ui.view.pack.picker_open);
        ui.action("pick:local:off");
        wait(&mut ui);
        assert!(!ui.view.pack.picker_open);
        assert_eq!(std::fs::read(root.join("modern-ui/language-packs/selected"))?, b"off\n");
        assert_eq!(std::fs::read(&preferences)?, unchanged);
        assert!(ui.seconds_left() > 0);

        ui.action("language");
        wait(&mut ui);
        assert!(ui.view.pack.open && !ui.view.pack.picker_open);
        ui.action("news");
        assert!(ui.tick() == Next::Wait && !ui.view.pack.open);
        Ok(())
    }

    #[test]
    fn countdown_pauses_on_tabs_and_restarts_on_return() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        let mut ui = controls(tmp.path());
        ui.app.set(|v| v.ready = true);
        assert!(ui.tick() == Next::Wait);
        assert_eq!(ui.seconds_left(), 4);
        ui.action("feedback");
        ui.ready_at = Some(Instant::now() - Duration::from_secs(5));
        assert!(ui.tick() == Next::Wait);
        ui.action("news");
        assert!(ui.tick() == Next::Wait);
        assert_eq!(ui.seconds_left(), 4);
        ui.ready_at = Some(Instant::now() - Duration::from_secs(5));
        ui.app.set(|v| v.pack.open = true);
        assert!(ui.tick() == Next::Wait);
        ui.app.set(|v| v.pack.open = false);
        assert!(ui.tick() == Next::Launch);
        Ok(())
    }

    #[test]
    fn explicit_choices_and_irreversible_steps() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        for (action, choice) in [("play", false), ("auto", true), ("install", true)] {
            let mut ui = controls(tmp.path());
            ui.app.set_phase(Phase::Awaiting(Offer::French));
            ui.action(action);
            assert_eq!(
                ui.app.phase(),
                Phase::Preparing(Offer::French.response(choice))
            );
            assert!(ui.tick() == Next::Wait);
            assert!(!ui.play);
            assert!(ui.prefs.auto_play);
            ui.action("quit");
            assert!(!ui.closing);
            assert!(!ui.app.stopped());
        }
        let mut ui = controls(tmp.path());
        ui.app.set_phase(Phase::Awaiting(Offer::EnglishHotfix));
        ui.action("quit");
        assert_eq!(ui.app.phase(), Phase::Awaiting(Offer::EnglishHotfix));
        assert!(ui.app.stopped());
        Ok(())
    }

    #[test]
    fn skip_is_cleared_by_an_offer_and_does_not_change_auto_play() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        std::fs::create_dir(tmp.path().join("modern-ui"))?;
        let mut ui = controls(tmp.path());
        ui.action("auto");
        assert!(!crate::load_preferences(tmp.path()).auto_play);
        ui.action("play");
        assert!(ui.play && ui.app.cancelled() && !ui.app.stopped());
        ui.app.set_phase(Phase::Awaiting(Offer::English));
        assert!(ui.tick() == Next::Wait && !ui.play);
        assert_eq!(ui.app.phase(), Phase::Awaiting(Offer::English));
        ui.action("play");
        assert_eq!(ui.app.phase(), Phase::Preparing(Mode::Decline));
        ui.app.set(|v| {
            v.phase = Phase::Skipped;
            v.ready = true;
        });
        ui.ready_at = Some(Instant::now() - Duration::from_secs(5));
        assert!(ui.tick() == Next::Wait);
        assert!(!crate::load_preferences(tmp.path()).auto_play);
        ui.action("play");
        assert!(ui.tick() == Next::Launch);
        Ok(())
    }

    #[test]
    fn failed_preparation_needs_a_fresh_play_click() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        let mut ui = controls(tmp.path());
        ui.action("play");
        assert!(ui.app.cancelled() && !ui.app.stopped());
        ui.app.set(|v| {
            v.ready = true;
            v.phase = Phase::PreparationFailed
        });
        assert!(ui.tick() == Next::Wait);
        ui.ready_at = Some(Instant::now() - Duration::from_secs(5));
        assert!(ui.tick() == Next::Wait);
        ui.action("play");
        assert!(ui.tick() == Next::Launch);
        ui.app.set(|v| v.phase = Phase::RecoveryFailed);
        assert!(ui.tick() == Next::Wait);
        Ok(())
    }

    #[test]
    fn restart_waits_for_pending_feedback() -> Result<()> {
        let tmp = tempfile::tempdir()?;
        let mut ui = controls(tmp.path());
        let (tx, rx) = mpsc::channel();
        ui.sending = Some(rx);
        ui.app.set(|v| v.phase = Phase::RestartPending);
        assert!(ui.tick() == Next::Wait);
        tx.send("sent".into())?;
        assert!(ui.tick() == Next::Close);
        assert_eq!(ui.feedback_status, "sent");
        Ok(())
    }
}
