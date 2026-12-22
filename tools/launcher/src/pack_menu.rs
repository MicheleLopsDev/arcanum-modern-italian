use super::*;
use std::sync::atomic::Ordering;

const PENDING: u8 = 0;
const CANCELLED: u8 = 1;
const SELECTING: u8 = 2;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct LanguageChoice {
    pub id: String,
    pub title: String,
    pub state: String,
    pub download: bool,
    unavailable: Option<String>,
}

impl LanguageChoice {
    #[cfg(any(windows, test))]
    pub fn native_menu_caption(&self) -> String {
        if self.state.is_empty() {
            self.title.clone()
        } else {
            // Reserve the first visible part of a narrow native menu for the
            // action, not the user-controlled name. Escape accelerators in Win32.
            format!("{} · {}", self.state, self.title)
        }
    }

    pub fn command(&self) -> String {
        if self.id.is_empty() {
            "language".into()
        } else {
            let kind = if self.unavailable.is_some() { "info" } else if self.download { "download" } else { "local" };
            format!("pick:{kind}:{}", self.id)
        }
    }
}


#[derive(Clone, Debug, Default, PartialEq)]
pub struct PackPage {
    pub open: bool,
    pub working: bool,
    pub confirm: bool,
    pub index: usize,
    pub id: String,
    pub command: String,
    pub text: String,
    pub action: String,
    pub language: String,
    pub picker_open: bool,
    pub picker_pending: bool,
    pub picker_choices: Vec<LanguageChoice>,
    pub picker_title: String,
    pub picker_status: String,
    pub picker_selected: String,
}

#[derive(Clone, Default)]
pub(super) struct Entry {
    pub(super) id: String,
    title: String,
    pub(super) detail: String,
    action: String,
    pub command: &'static str,
}

impl Store {
    pub(super) fn options(&self) -> Vec<Entry> {
        let lang = self.language();
        let tr = |fr: &str, en: &str| localized(&lang, fr, en);
        let select = tr("Choisir", "Select");
        let mut options = Vec::new();
        let files = names(&self.dir);
        let mut seen = std::collections::HashSet::new();
        let published = self.catalogue.packs.iter().map(|p| &p.meta.locale)
            .filter(move |id| seen.insert(*id));
        let local = files
            .iter()
            .filter(|id| valid_locale(id) && self.releases(id).next().is_none());
        for id in published.chain(local) {
            if id == "fr" && self.edition == "fr" && !self.dir.join(id).exists()
                && self.catalogue.packs.iter().any(|p| p.meta.locale != "fr")
            {
                continue;
            }
            let mut item = Entry {
                id: id.clone(),
                title: id.clone(),
                ..Entry::default()
            };
            let installed = self.local(id);
            let mut installed_problem = None;
            if let Ok(pack) = &installed {
                item.title = pack.meta.name.clone();
                item.detail = format!("{} {}", tr("Installé", "Installed"), pack.meta.version);
                if let Err(e) = self.compatible(&pack.meta) {
                    let reason = e.to_string();
                    item.detail += &format!(" · {reason}");
                    installed_problem = Some(reason);
                } else {
                    item.action = select.clone();
                    item.command = "select";
                }
            } else if !installed.as_ref().is_err_and(|e| {
                e.downcast_ref::<io::Error>()
                    .is_some_and(|e| e.kind() == io::ErrorKind::NotFound)
            }) && self.dir.join(id).exists()
            {
                item.detail = tr("Pack invalide", "Invalid pack");
            }
            if let Some((p, requirements)) = self.release_choice(id) {
                item.title = p.meta.name.clone();
                if !item.detail.is_empty() {
                    item.detail += " · ";
                }
                item.detail += &format!("{} {}", tr("Disponible", "Available"), p.meta.version);
                if let Err(e) = requirements {
                    let reason = e.to_string();
                    if installed_problem.as_deref() != Some(&reason) {
                        item.detail += &format!(" · {reason}");
                    }
                } else if let Ok(pack) = installed {
                    if newer(&pack.meta.version, &p.meta.version) {
                        // Keep the installed version selectable offline.
                        if item.command == "select" {
                            options.push(item.clone());
                        }
                        item.action = tr("Mettre à jour", "Update");
                        item.command = "download";
                    }
                } else {
                    item.action = tr("Installer", "Install");
                    item.command = "download";
                }
            }
            options.push(item);
        }
        for file in files {
            if file.to_ascii_lowercase().ends_with(".zip") && !file.contains(['\r', '\n']) {
                options.push(Entry {
                    id: file.clone(),
                    title: file,
                    detail: tr("Archive locale", "Local archive"),
                    action: tr("Importer", "Import"),
                    command: "import",
                });
            }
        }
        options
    }
}

impl App {
    pub fn pack_command(self: &Arc<Self>, cmd: &str) {
        // The UI can open Languages just as startup finishes. Claim the
        // worker in the same critical section that checks readiness.
        let mut start = None;
        self.set(|view| {
            let page = &mut view.pack;
            if page.working {
                return;
            }
            if cmd == "close" {
                page.open = false;
                page.picker_open = false;
                page.confirm = false;
                return;
            }
            if view.phase.has_offer() || view.phase.fatal() {
                return;
            }
            page.open = true;
            page.picker_open = false;
            if !view.ready && !self.preview {
                return;
            }
            page.working = true;
            page.action.clear();
            if cmd == "open" {
                page.index = 0;
            }
            let lang = if page.language.is_empty() {
                &self.language
            } else {
                &page.language
            };
            page.text = localized(lang, "Vérification des langues…", "Checking languages…");
            start = Some((page.clone(), view.installed.clone()));
        });
        let Some((mut page, engine)) = start else {
            return;
        };
        let app = self.clone();
        let command = cmd.to_owned();
        std::thread::spawn(move || {
            match Store::open(&app.root, &engine) {
                Ok(mut store) => page.render(&app, &mut store, &command),
                Err(err) => page.text = err.to_string(),
            }
            page.working = false;
            app.set(|v| v.pack = page);
        });
    }
}

impl PackPage {
    fn render(&mut self, app: &App, s: &mut Store, cmd: &str) {
        s.cache();
        let lang = s.load_labels();
        let mut options = s.options();
        let len = options.len();
        self.index = match cmd {
            "next" => self.index + 1,
            "previous" => self.index + len - 1,
            _ => self.index,
        } % len;
        let item = &options[self.index];
        let mut status = String::new();
        let confirmed = std::mem::take(&mut self.confirm);
        if !matches!(cmd, "open" | "next" | "previous")
            && (self.id != item.id || self.command != item.command)
        {
            status = localized(
                &lang,
                "Liste modifiée, choisissez à nouveau.",
                "List changed. Please select again.",
            );
        } else if matches!(cmd, "apply" | "remove" | "refresh") {
            s.checked = None;
            status = if app.preview || game_running(&s.root) {
                localized(&lang, "Modification indisponible", "Changes unavailable")
            } else {
                self.language = lang.clone();
                self.change(s, item, cmd, confirmed)
                    .unwrap_or_else(|e| {
                        app.record(format!("language pack: {e:#}"));
                        format!("{}: {e:#}", localized(&lang, "Échec", "Failed"))
                    })
            };
            s.cache();
            s.load_labels();
            let updated = s.options();
            self.index = updated
                .iter()
                .position(|o| o.id == item.id)
                .unwrap_or_default();
            options = updated;
        }
        let item = &options[self.index];
        self.id = item.id.clone();
        self.command = item.command.to_owned();
        self.language = s.language();
        self.update_picker(s, false);
        self.action = if item.command == "select" {
            localized(&lang, "Installé", "Installed")
        } else if item.action.is_empty() {
            localized(&lang, "Indisponible", "Unavailable")
        } else {
            item.action.clone()
        };
        let active = localized(&self.language, "Actif", "Active");
        let hint = localized(
            &self.language,
            "Import ZIP : déposez le fichier dans modern-ui/language-packs/",
            "ZIP import: place the file in modern-ui/language-packs/",
        );
        self.text = format!(
            "{} / {}    {}    ·    {active}: {}\r\n{}\r\n{hint}\r\n{status}",
            self.index + 1,
            options.len(),
            item.title,
            self.language,
            item.detail
        );
    }

    fn change(
        &mut self,
        s: &mut Store,
        item: &Entry,
        cmd: &str,
        confirmed: bool,
    ) -> Result<String> {
        let tr = |fr: &str, en: &str| localized(&self.language, fr, en);
        let id = &item.id;
        match cmd {
            "refresh" => s.refresh(10, &|| false)?,
            "remove" => {
                if s.local(id).is_err() {
                    return Ok(tr("Aucun pack à retirer", "No installed pack"));
                }
                if !confirmed {
                    self.confirm = true;
                    return Ok(tr(
                        "Cliquez à nouveau sur Retirer pour confirmer.",
                        "Click Remove again to confirm.",
                    ));
                }
                s.remove(id)?;
            }
            _ => {
                match item.command {
                    "select" => return Ok(tr("Déjà installé", "Already installed")),
                    "download" => s.download(id, &|| false)?,
                    "import" => {
                        let data = regular(&s.dir.join(id), PACK_LIMIT)?;
                        s.install(&data, None)?;
                        return Ok(tr(
                            "Importé. Choisissez la langue pour l’activer.",
                            "Imported. Select the language to activate it.",
                        ));
                    }
                    _ => return Ok(tr("Indisponible", "Unavailable")),
                }
            }
        }
        Ok(tr("Terminé", "Done"))
    }
}

impl PackPage {
    pub(super) fn update_picker(&mut self, store: &Store, with_choices: bool) {
        let lang = &self.language;
        let tr = |fr: &str, en: &str| localized(lang, fr, en);
        let requested = store.choice();
        let active = store.active();
        let base = if store.edition == "fr" { "Français" } else { "English" };
        let effective = match active.as_str() {
            "" => base.to_owned(),
            "legacy" => "Español".into(),
            id => store.local(id).map_or_else(
                |_| id.to_owned(),
                |pack| pack.meta.name.clone(),
            ),
        };
        let override_active = store.language_override.is_some();
        let local_spanish = !override_active && store.legacy_spanish_available();
        let saved_unavailable = !matches!(requested.as_str(), "auto" | "off")
            && active != requested;
        self.picker_selected = if override_active {
            String::new()
        } else {
            // Keep the shipped "off" token as an explicit return to the
            // original edition (not Automatic's legacy-Spanish fallback).
            match active.as_str() {
                "" => "off".into(),
                // The local Spanish choice uses the existing "auto" token,
                // never the managed catalogue row's "es" token.
                "legacy" if local_spanish => "auto".into(),
                "legacy" => String::new(),
                id => id.to_owned(),
            }
        };
        if !override_active && saved_unavailable && self.picker_status.is_empty() {
            let unavailable = tr("Langue enregistrée indisponible", "Saved language unavailable");
            self.picker_status = format!("{requested}: {unavailable}");
        }
        let name = if override_active {
            format!("{effective} ({})", tr("Variable d’environnement", "Environment override"))
        } else {
            effective
        };
        self.picker_title = format!("{}: {}", tr("Langue du jeu", "Game language"), name);
        if !with_choices {
            return;
        }
        self.picker_choices.clear();
        if override_active {
            self.picker_status = tr(
                "ARCANUM_UI_LANGUAGE définit la langue.",
                "ARCANUM_UI_LANGUAGE controls the language.",
            );
        } else {
            self.picker_choices.push(LanguageChoice {
                id: "off".into(),
                title: base.into(),
                state: if self.picker_selected == "off" {
                    tr("Sélectionné", "Selected")
                } else {
                    tr("Version d’origine", "Original edition")
                },
                ..Default::default()
            });
            if local_spanish {
                self.picker_choices.push(LanguageChoice {
                    id: "auto".into(),
                    title: tr("Espagnol (installation existante)", "Spanish (existing installation)"),
                    state: if self.picker_selected == "auto" {
                        tr("Sélectionné", "Selected")
                    } else {
                        tr("Installé", "Installed")
                    },
                    ..Default::default()
                });
            }
            for option in store.options() {
                if option.command == "import"
                    || (option.id == store.edition
                        && option.command != "select"
                        && !store.dir.join(&option.id).exists())
                    || self.picker_choices.iter().any(|entry| entry.id == option.id)
                {
                    continue;
                }
                let (download, unavailable) = match option.command {
                    "select" => (false, None),
                    "download" if !store.dir.join(&option.id).exists() => (true, None),
                    "download" => (false, Some(tr(
                        "Le pack installé est invalide ou incompatible. Consultez Gérer les langues.",
                        "The installed pack is invalid or incompatible. See Manage languages.",
                    ))),
                    _ => (false, Some(option.detail)),
                };
                let state = if option.id == self.picker_selected {
                    tr("Sélectionné", "Selected")
                } else if download {
                    tr("Télécharger", "Download")
                } else if unavailable.is_some() {
                    tr("Indisponible", "Unavailable")
                } else {
                    tr("Installé", "Installed")
                };
                self.picker_choices.push(LanguageChoice {
                    id: option.id,
                    title: option.title,
                    state,
                    download,
                    unavailable,
                });
            }
        }
        self.picker_choices.push(LanguageChoice {
            title: tr("Gérer les langues…", "Manage languages…"),
            ..Default::default()
        });
    }
}

impl App {
    pub(super) fn game_language_cancelled(&self) -> bool {
        self.stopped() || self.language_selection.load(Ordering::Acquire) == CANCELLED
    }

    pub(super) fn begin_game_language_selection(&self) -> bool {
        self.language_selection
            .compare_exchange(PENDING, SELECTING, Ordering::AcqRel, Ordering::Acquire)
            .is_ok()
    }

    pub fn game_language_command(self: &Arc<Self>, command: &str) {
        self.game_language_command_with_store(command, Store::open);
    }

    pub(super) fn game_language_command_with_store(
        self: &Arc<Self>,
        command: &str,
        open_store: impl FnOnce(&Path, &str) -> Result<Store> + Send + 'static,
    ) {
        let mut start = None;
        let choice = command.strip_prefix("pick:").and_then(|s| s.split_once(':'));
        self.set(|v| {
            let page = &mut v.pack;
            if command == "cancel-picker" && page.picker_pending {
                if self.language_selection.compare_exchange(
                    PENDING, CANCELLED, Ordering::AcqRel, Ordering::Acquire,
                ).is_ok() {
                    page.picker_status = localized(
                        &page.language, "Annulation…", "Cancelling language change…",
                    );
                }
                return;
            }
            if command == "close-picker" && !page.picker_pending {
                page.picker_open = false;
                page.picker_choices.clear();
                page.picker_status.clear();
                return;
            }
            if page.working {
                return;
            }
            if !v.ready || v.phase.has_offer() || v.phase.fatal() || self.preview {
                return;
            }
            if choice.is_some() {
                let Some(row) = page.picker_open.then(|| page.picker_choices.iter().find(|row| row.command() == command)).flatten() else {
                    return;
                };
                if let Some(reason) = row.unavailable.clone() {
                    // This is an explanation, not a selection or download.
                    page.picker_open = false;
                    page.picker_choices.clear();
                    page.picker_status = reason;
                    return;
                }
            } else if command != "game-language" {
                return;
            }
            page.open = false;
            page.confirm = false;
            page.picker_open = choice.is_none();
            page.picker_pending = choice.is_some();
            if choice.is_none() {
                page.picker_choices.clear();
            }
            page.working = true;
            page.picker_status = localized(
                &page.language, "Vérification des langues…", "Checking languages…",
            );
            if let Some(("download", _)) = choice {
                page.picker_status = localized(
                    &page.language, "Téléchargement de la langue…", "Downloading language…",
                );
            }
            self.language_selection.store(PENDING, Ordering::Release);
            start = Some((page.clone(), v.installed.clone()));
        });
        let Some((mut page, engine)) = start else { return; };
        let app = self.clone();
        let choice = choice.map(|(kind, id)| (kind == "download", id.to_owned()));
        let opening = choice.is_none();
        std::thread::spawn(move || {
            match open_store(&app.root, &engine) {
                Ok(mut store) => {
                    let cancelled = || app.game_language_cancelled();
                    let result = choice.map(|(download, id)| {
                        let result = store.choose_game_language(&id, download, &cancelled, || {
                            app.begin_game_language_selection()
                        });
                        if result.is_ok() && id == "es" && store.legacy_marker {
                            if let Err(e) = store.migrate_spanish(&|| app.stopped()) {
                                app.record(format!("Spanish cleanup: {e:#}"));
                            }
                        }
                        result
                    });
                    store.cache();
                    page.language = store.load_labels();
                    page.picker_status = match result {
                        None => String::new(),
                        Some(Ok(())) => localized(&page.language, "Langue sélectionnée", "Language selected"),
                        Some(Err(_)) if app.language_selection.load(Ordering::Acquire) != SELECTING && cancelled() => {
                            localized(&page.language, "Téléchargement annulé", "Language change cancelled")
                        }
                        Some(Err(e)) => {
                            app.record(format!("language choice: {e:#}"));
                            format!("{}: {e:#}", localized(&page.language, "Échec", "Language change failed"))
                        }
                    };
                    page.update_picker(&store, page.picker_open);
                }
                Err(e) => {
                    page.picker_open = false;
                    page.picker_status = e.to_string();
                }
            }
            app.finish_game_language_picker(page, opening);
        });
    }

    pub(super) fn finish_game_language_picker(&self, mut page: PackPage, opening: bool) {
        page.picker_pending = false;
        page.working = false;
        self.set(|v| {
            // Escape or an outside click can dismiss the list while its
            // worker is validating packs. Do not reopen from its snapshot.
            if opening && !v.pack.picker_open {
                page.picker_open = false;
                page.picker_choices.clear();
                page.picker_status.clear();
            }
            v.pack = page;
        });
    }
}
