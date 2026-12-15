package main

import "strings"

func uiLanguage(locale string) string {
	parts := strings.FieldsFunc(strings.ToLower(locale), func(r rune) bool { return strings.ContainsRune("_-.@:", r) })
	if len(parts) > 0 && (parts[0] == "es" || parts[0] == "fr") {
		return parts[0]
	}
	return "en"
}

func nextLanguage(lang string) string {
	switch lang {
	case "en":
		return "es"
	case "es":
		return "fr"
	default:
		return "en"
	}
}

// Only switch between the two valid offers for a clean English game.
// Changing language never confirms an offer or changes an active installation.
func (a *application) selectLanguage(lang string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.language = lang
	a.updateOffer()
}
func (a *application) updateOffer() {
	if a.state.Offer == 21 || a.state.Offer == 24 {
		if a.language == "es" {
			a.state.Offer = 24
			a.state.GameLanguage = "es"
		} else {
			a.state.Offer = 21
			a.state.GameLanguage = "en"
		}
	}
}

func (v view) spanishOffer() string {
	if v.Offer == 25 {
		return "¿Jugar en español? Descarga de 42 MB desde MediaFire.\r\nLa traducción V3 de Clan DLAN y L@Zar0 se adaptará a tu UAP 2.0.2 con Hotfixes 1.2.0 y a Renaissance. Se conservan las voces y se verificará una copia de tus partidas.\r\nSi sigues en inglés, se recordará tu decisión."
	}
	return "¿Jugar en español? Descarga de 527 MB. Reserva 2 GB más la copia de tus partidas.\r\nSe instalarán la V3 de Clan DLAN y L@Zar0 desde MediaFire, el UAP 2.0.2 (Base y Race Mod) y los Hotfixes 1.2.0. Se conservan los originales y las voces.\r\nEl UAP puede afectar a partidas en curso. Se hará una copia verificada de tus partidas.\r\nSi sigues en inglés, se recordará tu decisión."
}

var spanishLabels = map[string]string{
	"English": "inglés", "French": "francés",
	"Continue without installing": "Continuar sin instalar",
	"Play without updating":       "Jugar sin actualizar",
	"Play":                        "Jugar", "Install": "Instalar",
	"Launch the game automatically":                           "Iniciar el juego automáticamente",
	"RELEASE NOTES":                                           "NOTAS DE LA VERSIÓN",
	"The latest release notes will appear here.":              "Aquí aparecerán las notas de la última versión.",
	"Checking UAP and Hotfixes…":                              "Comprobando el UAP y sus correcciones…",
	"Optional installation: choose an option.":                "Instalación opcional. Elige una opción.",
	"Preparation incomplete. Please check the log.":           "Preparación incompleta. Consulta el registro.",
	"Checking game files":                                     "Comprobando los archivos del juego",
	"Downloading UAP":                                         "Descargando el UAP",
	"Verifying download":                                      "Verificando la descarga",
	"Extracting UAP":                                          "Extrayendo el UAP",
	"Installing UAP data":                                     "Instalando los datos del UAP",
	"Preparing French text":                                   "Preparando los textos en francés",
	"Backing up and verifying saved games":                    "Copiando y verificando las partidas",
	"Preparation complete":                                    "Preparación completada",
	"Downloading UAP Hotfixes":                                "Descargando las correcciones del UAP",
	"Downloading Clan DLAN V3":                                "Descargando la V3 de Clan DLAN",
	"Preparing Spanish text":                                  "Adaptando los textos al español",
	"Checking for updates…":                                   "Buscando actualizaciones…",
	"Downloading %s · %d%%":                                   "Descargando %s · %d%%",
	"Verifying downloaded files…":                             "Verificando los archivos descargados…",
	"Installing the update…":                                  "Instalando la actualización…",
	"Your game is up to date.":                                "El juego está actualizado.",
	"Update installed. Enjoy your journey!":                   "Actualización instalada. ¡Buen viaje!",
	"Ready to play the installed version.":                    "Ya puedes jugar con la versión instalada.",
	"Update check unavailable. You can still play.":           "No se pudo buscar actualizaciones. Puedes jugar.",
	"Update unavailable. Your previous version is preserved.": "Actualización no disponible. Se conserva la versión anterior.",
	"Close the game before updating.":                         "Cierra el juego antes de actualizar.",
	"Recovery incomplete. Please check launcher.log.":         "Recuperación incompleta. Consulta launcher.log.",
	"Installed version: %s":                                   "Versión instalada %s",
	"Installed version: ":                                     "Versión instalada ",
	"Starting in %d s":                                        "Inicio en %d s",
	"News":                                                    "Noticias",
	"Feedbacks":                                               "Opiniones",
	"Send":                                                    "Enviar", "Privacy": "Privacidad",
	"You like it? Star it on GitHub!":                                "¿Te gusta? ¡Dale una estrella en GitHub!",
	"Older releases on GitHub":                                       "Versiones anteriores en GitHub",
	"10–2000 characters. Message and version sent to the developer.": "De 10 a 2000 caracteres. Se enviarán el mensaje y la versión al desarrollador.",
	"Service not configured: no sending or collection.":              "Servicio sin configurar. No se envían ni recogen datos.",
	"Service not configured: sending unavailable.":                   "Servicio sin configurar. No se puede enviar.",
	"Sending…":                           "Enviando…",
	"Thank you, your feedback was sent.": "Gracias, se ha enviado tu opinión.",
	"Could not send. Check connection and text (10–2000 characters).": "Error al enviar. Comprueba la conexión y el texto (10–2000 caracteres).",
}
