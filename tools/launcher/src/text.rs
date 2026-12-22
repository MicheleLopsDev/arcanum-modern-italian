use crate::{Phase, View};
use std::collections::HashMap;
use std::sync::RwLock;

#[derive(Default)]
struct Labels {
    locale: String,
    base: String,
    entries: HashMap<String, String>,
}

// The pack worker publishes a complete catalogue in a single operation.
static LABELS: RwLock<Option<Labels>> = RwLock::new(None);

pub fn set_labels(locale: &str, base: &str, entries: HashMap<String, String>) {
    *LABELS.write().unwrap() = Some(Labels {
        locale: locale.into(),
        base: base.into(),
        entries,
    });
}

#[cfg(not(windows))]
pub(crate) fn pack_labels<const N: usize>(language: &str, keys: [&str; N]) -> [Option<String>; N] {
    let labels = LABELS.read().unwrap();
    let pack = labels.as_ref().filter(|l| l.locale == language);
    keys.map(|key| pack.and_then(|l| l.entries.get(key).cloned()))
}

pub fn localized(language: &str, fr: &str, en: &str) -> String {
    let labels = LABELS.read().unwrap();
    let mut lang = language;
    if let Some(labels) = labels.as_ref().filter(|l| l.locale == lang) {
        if let Some(translated) = labels.entries.get(en) {
            return translated.clone();
        }
        // A previously released pack need not contain the new picker keys.
        // Its own translations still win once those keys are present.
        if let Some(label) = picker_fallback(lang, en) {
            return label.into();
        }
        if !matches!(lang, "es" | "fr") && !labels.base.is_empty() {
            lang = &labels.base;
        }
    }
    if let Some(label) = picker_fallback(lang, en) {
        return label.into();
    }
    match lang {
        "fr" => fr,
        "es" => spanish(en),
        _ => en,
    }
    .to_owned()
}

fn picker_fallback(language: &str, en: &str) -> Option<&'static str> {
    let labels = match en {
        "Selected" => ["Выбран", "Вибрано"],
        "Original edition" => ["Язык оригинала", "Мова оригіналу"],
        "Spanish (existing installation)" => ["Испанский (прежняя установка)", "Іспанська (попередня інсталяція)"],
        "Download" => ["Скачать", "Завантажити"],
        "Installed" => ["Установлен", "Встановлено"],
        "Unavailable" => ["Недоступен", "Недоступно"],
        _ => return None,
    };
    match language {
        "ru" => Some(labels[0]),
        "uk" => Some(labels[1]),
        _ => None,
    }
}

#[cfg(any(not(windows), test))]
pub fn ui_language(locale: &str) -> String {
    match locale
        .to_ascii_lowercase()
        .split(['_', '-', '.', '@', ':'])
        .find(|s| !s.is_empty())
    {
        Some(lang @ ("es" | "fr")) => lang.into(),
        _ => "en".into(),
    }
}

fn spanish(en: &str) -> &str {
    match en {
        "Languages" => "Idiomas",
        "Game language" => "Idioma del juego",
        "fallback" => "alternativo",
        "Saved language unavailable" => "El idioma guardado no está disponible",
        "Environment override" => "Configurado por el entorno",
        "ARCANUM_UI_LANGUAGE controls the language." => "ARCANUM_UI_LANGUAGE controla el idioma.",
        "Download & select" => "Descargar y elegir",
        "Download" => "Descargar",
        "Selected" => "Seleccionado",
        "Original edition" => "Edición original",
        "Spanish (existing installation)" => "Español (instalación existente)",
        "Already installed" => "Ya está instalado",
        "The installed pack is invalid or incompatible. See Manage languages." => {
            "El paquete instalado no es válido o es incompatible. Consulta Gestionar idiomas."
        }
        "Manage languages…" => "Gestionar idiomas…",
        "Downloading language…" => "Descargando el idioma…",
        "Cancelling language change…" => "Cancelando el cambio de idioma…",
        "Language selected" => "Idioma seleccionado",
        "Language change cancelled" => "Cambio de idioma cancelado",
        "Language change failed" => "Error al cambiar el idioma",
        "Cancel" => "Cancelar",
        "Select" => "Elegir",
        "Automatic" => "Automático",
        "Disabled" => "Desactivado",
        "Available" => "Disponible",
        "Unavailable" => "No disponible",
        "Changes unavailable" => "Cambios no disponibles",
        "List changed. Please select again." => "La lista ha cambiado. Vuelve a elegir.",
        "Active" => "Activo",
        "Installed" => "Instalado",
        "Update" => "Actualizar",
        "Import" => "Importar",
        "Refresh" => "Actualizar lista",
        "Remove" => "Quitar",
        "Done" => "Listo",
        "Failed" => "Error",
        "ZIP import: place the file in modern-ui/language-packs/" => {
            "Para importar, coloca el ZIP en modern-ui/language-packs/"
        }
        "Follow the installed game language." => "Usar el idioma del juego instalado.",
        "Keep the packs on disk." => "Conservar los paquetes en el disco.",
        "Checking languages…" => "Comprobando idiomas…",
        "Local archive" => "Archivo local",
        "Invalid pack" => "Paquete no válido",
        "Click Remove again to confirm." => "Pulsa Quitar de nuevo para confirmar.",
        "No installed pack" => "No hay ningún paquete instalado",
        "Imported. Select the language to activate it." => {
            "Importado. Elige el idioma para activarlo."
        }
        "English" => "inglés",
        "French" => "francés",
        "Continue without installing" => "Continuar sin instalar",
        "Play without updating" => "Jugar sin actualizar",
        "Play" => "Jugar",
        "Install" => "Instalar",
        "Launch the game automatically" => "Iniciar el juego automáticamente",
        "RELEASE NOTES" => "NOTAS DE LA VERSIÓN",
        "The latest release notes will appear here." => {
            "Aquí aparecerán las notas de la última versión."
        }
        "Checking UAP and Hotfixes…" => "Comprobando el UAP y sus correcciones…",
        "Optional installation: choose an option." => "Instalación opcional. Elige una opción.",
        "Preparation incomplete. Please check the log." => {
            "Preparación incompleta. Consulta el registro."
        }
        "Checking game files" => "Comprobando los archivos del juego",
        "Downloading UAP" => "Descargando el UAP",
        "Verifying download" => "Verificando la descarga",
        "Extracting UAP" => "Extrayendo el UAP",
        "Installing UAP data" => "Instalando los datos del UAP",
        "Preparing French text" => "Preparando los textos en francés",
        "Backing up and verifying saved games" => "Copiando y verificando las partidas",
        "Preparation complete" => "Preparación completada",
        "Downloading UAP Hotfixes" => "Descargando las correcciones del UAP",
        "Checking for updates…" => "Buscando actualizaciones…",
        "Downloading %s · %d%%" => "Descargando %s · %d%%",
        "Verifying downloaded files…" => "Verificando los archivos descargados…",
        "Installing the update…" => "Instalando la actualización…",
        "Your game is up to date." => "El juego está actualizado.",
        "Update installed. Enjoy your journey!" => "Actualización instalada. ¡Buen viaje!",
        "Ready to play the installed version." => "Ya puedes jugar con la versión instalada.",
        "Update check unavailable. You can still play." => {
            "No se pudo buscar actualizaciones. Puedes jugar."
        }
        "Update unavailable. Your previous version is preserved." => {
            "Actualización no disponible. Se conserva la versión anterior."
        }
        "Close the game before updating." => "Cierra el juego antes de actualizar.",
        "Recovery incomplete. Please check launcher.log." => {
            "Recuperación incompleta. Consulta launcher.log."
        }
        "Installed version: %s" => "Versión instalada %s",
        "Installed version: " => "Versión instalada ",
        "Starting in %d s" => "Inicio en %d s",
        "News" => "Noticias",
        "Feedbacks" => "Opiniones",
        "Send" => "Enviar",
        "Email for replies (optional)" => {
            "Correo para respuestas (opcional)"
        }
        "Enter a valid email address or leave it blank." => {
            "Escribe un correo válido o deja el campo vacío."
        }
        "Clicking Send emails your message and launcher version to the Arcanum Renaissance developer through Amazon Web Services. If you enter an email address, the developer can reply to it. Your message and any address you provide are kept only in the developer’s mailbox." => {
            "Al pulsar Enviar, se envían tu mensaje y la versión del lanzador al desarrollador de Arcanum Renaissance a través de Amazon Web Services. Si indicas tu correo, el desarrollador podrá responderte. El mensaje y la dirección que facilites se conservan solo en su buzón."
        }
        "Keep personal information out of the message. No logs, saves or computer identifiers are attached. The connection requires your IP address, but the feedback service does not record it in application logs." => {
            "No incluyas datos personales en el mensaje. No se adjuntan registros, partidas ni identificadores del equipo. La conexión requiere tu dirección IP, pero el servicio no la guarda en sus registros de aplicación."
        }
        "Privacy" => "Privacidad",
        "You like it? Star it on GitHub!" => "¿Te gusta? ¡Dale una estrella en GitHub!",
        "Older releases on GitHub" => "Versiones anteriores en GitHub",
        "10–2000 characters. Message and version sent to the developer." => {
            "De 10 a 2000 caracteres. Se enviarán el mensaje y la versión al desarrollador."
        }
        "Service not configured: no sending or collection." => {
            "Servicio sin configurar. No se envían ni recogen datos."
        }
        "Service not configured: sending unavailable." => {
            "Servicio sin configurar. No se puede enviar."
        }
        "Sending…" => "Enviando…",
        "Thank you, your feedback was sent." => "Gracias, se ha enviado tu opinión.",
        "Could not send. Check connection and text (10–2000 characters)." => {
            "Error al enviar. Comprueba la conexión y el texto (10–2000 caracteres)."
        }
        _ => en,
    }
}

pub fn status_text(v: &View, language: &str) -> String {
    let tr = |fr: &str, en: &str| localized(language, fr, en);
    match v.phase {
        Phase::CheckingPacks => tr("Vérification des langues…", "Checking languages…"),
        Phase::Probing => tr(
            "Vérification de l'UAP et des Hotfixes…",
            "Checking UAP and Hotfixes…",
        ),
        Phase::FrenchPackChoice(true) => "Installation du pack français…".into(),
        Phase::FrenchPackChoice(false) => "Enregistrement du choix…".into(),
        Phase::FrenchPackFailed => "Le jeu reste en anglais.".into(),
        Phase::OfferFrenchPack | Phase::Awaiting(_) => tr(
            "Installation facultative : choisissez une option.",
            "Optional installation: choose an option.",
        ),
        Phase::PreparationFailed => tr(
            "Préparation incomplète. Consultez le journal.",
            "Preparation incomplete. Please check the log.",
        ),
        Phase::Checking => tr("Recherche de mises à jour…", "Checking for updates…"),
        Phase::Verifying => tr("Vérification des fichiers…", "Verifying downloaded files…"),
        Phase::Installing => tr("Installation de la mise à jour…", "Installing the update…"),
        Phase::Current => tr("Votre jeu est à jour.", "Your game is up to date."),
        Phase::Updated | Phase::RestartPending => tr(
            "Mise à jour installée. Bon voyage !",
            "Update installed. Enjoy your journey!",
        ),
        Phase::Skipped => tr(
            "Prêt à jouer avec la version installée.",
            "Ready to play the installed version.",
        ),
        Phase::Offline => tr(
            "Vérification indisponible. Vous pouvez jouer.",
            "Update check unavailable. You can still play.",
        ),
        Phase::UpdateFailed => tr(
            "Mise à jour impossible. Version précédente conservée.",
            "Update unavailable. Your previous version is preserved.",
        ),
        Phase::GameRunning => tr(
            "Fermez le jeu avant de le mettre à jour.",
            "Close the game before updating.",
        ),
        Phase::RecoveryFailed => tr(
            "Restauration incomplète. Consultez launcher.log.",
            "Recovery incomplete. Please check launcher.log.",
        ),
        Phase::Downloading => tr("Téléchargement de %s · %d %%", "Downloading %s · %d%%")
            .replace("%s", &v.tag)
            .replace("%d", &v.percent.to_string())
            .replace("%%", "%"),
        Phase::Preparing(_) => {
            let label = match v.stage.as_str() {
                "download" => tr("Téléchargement de l'UAP", "Downloading UAP"),
                "verify" => tr("Vérification du téléchargement", "Verifying download"),
                "extract" => tr("Extraction de l'UAP", "Extracting UAP"),
                "files" => tr("Installation des données UAP", "Installing UAP data"),
                "translate" => tr("Adaptation française", "Preparing French text"),
                "backup" => tr(
                    "Sauvegarde et vérification de vos parties",
                    "Backing up and verifying saved games",
                ),
                "ready" => tr("Préparation terminée", "Preparation complete"),
                "hotfix" => tr(
                    "Téléchargement des Hotfixes UAP",
                    "Downloading UAP Hotfixes",
                ),
                _ => tr("Vérification du jeu", "Checking game files"),
            };
            format!("{label} · {} %", v.percent)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn spanish_pack_menu_fallbacks() {
        let _labels = crate::TEST_LABELS.lock().unwrap();
        let lang = "es";
        set_labels(lang, "en", HashMap::from([("Play".into(), "Jugar".into())]));
        for (en, expected) in [
            ("Unavailable", "No disponible"),
            ("Changes unavailable", "Cambios no disponibles"),
            (
                "List changed. Please select again.",
                "La lista ha cambiado. Vuelve a elegir.",
            ),
        ] {
            assert_eq!(localized(lang, "", en), expected);
        }
        set_labels(
            lang,
            "en",
            HashMap::from([("Unavailable".into(), "Sin acceso".into())]),
        );
        assert_eq!(localized(lang, "", "Unavailable"), "Sin acceso");
        set_labels("", "", HashMap::new());
    }

    #[test]
    fn spanish_locales() {
        for (locale, want) in [
            ("es-ES", "es"),
            ("es-MX", "es"),
            ("es_AR.UTF-8", "es"),
            ("es-419", "es"),
            ("es-US", "es"),
            ("ES", "es"),
            ("es_CO:en", "es"),
            ("en_ES", "en"),
            ("et", "en"),
            ("fr_CA", "fr"),
            ("fr-BE", "fr"),
            ("fr_CH.UTF-8", "fr"),
            ("fr-FR", "fr"),
            ("fr-SN", "fr"),
            ("en-FR", "en"),
            ("C", "en"),
        ] {
            assert_eq!(ui_language(locale), want, "{locale}");
        }
        let root = tempfile::tempdir().unwrap();
        let dir = root.path().join("modern-ui");
        std::fs::create_dir(&dir).unwrap();
        std::fs::write(dir.join("launcher.json"), r#"{"language":"es"}"#).unwrap();
        assert_eq!(crate::load_preferences(root.path()).language, "es");
    }
}
