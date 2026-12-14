# Arcanum Renaissance — Guía en español

[English · Guía completa](../README.md) · [Français](README.fr.md) · **Español** · [Русский](README.ru.md) · [Українська](README.uk.md)

Arcanum Renaissance renueva la interfaz y el combate de **Arcanum**. Puedes controlar a tus compañeros por turnos, comparar equipo, seguir misiones en pantalla y trazar rutas en el mapa. El tutorial de la isla te permite practicar antes de empezar la campaña.

## Preparar el juego

Para instalar la traducción necesitas una copia **en inglés de Arcanum 1.0.7.4**. Si ya tienes la antigua traducción de Clan DLAN o un UAP instalado a mano, utiliza una copia inglesa limpia en otra carpeta. Cierra el juego y conserva una copia de tus partidas.

| Sistema | Instalación e inicio |
| --- | --- |
| Windows x64 | Abre [el instalador](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-windows-x64-setup.exe), selecciona la carpeta que contiene `Arcanum.exe` y usa el acceso directo **Arcanum Renaissance**. |
| Linux x64 | Descomprime [el ZIP de Linux](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-linux-x64.zip) en la carpeta del juego. Ejecuta `./"Play Arcanum Renaissance.sh"` desde esa carpeta. |
| Mac con Apple Silicon | Descomprime [el ZIP de macOS](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-macos-arm64.zip) en la carpeta del juego y abre **Arcanum Modern.app**. El juego requiere macOS 11 o posterior y la instalación automática de la traducción requiere macOS 13 o posterior. |

## Jugar en español

1. El lanzador reconoce todas las variantes regionales del español, tanto de España como de América. También puedes pulsar **EN/ES/FR** hasta que aparezca la interfaz en español. Si ya usas el UAP de Renaissance, vuelve a abrir el lanzador después de cambiar de idioma.
2. Elige **Instalar en español**. Renaissance descarga la V3 de **Clan DLAN y L@Zar0** desde MediaFire, verifica el archivo y adapta sus textos al **UAP 2.0.2 Base y Race Mod** con las **correcciones 1.2.0 de Dergash**. Si el lanzador ofrece primero las correcciones, instálalas y vuelve a abrirlo.
3. Espera a que termine la preparación. El paquete completo supone una descarga de unos 527 MB. Reserva 2 GB libres además del espacio para la copia de tus partidas. Si ya tienes la versión inglesa de Renaissance con esos parches, solo se descargarán unos 42 MB.

El paquete incluye la campaña Arcanum, los menús de Renaissance, el tutorial, la vivienda y las descripciones de objetos AID. Las voces se mantienen en su idioma original. La configuración de caracteres predeterminada admite tildes, la ñ y los signos ¿ y ¡.

**Seguir en inglés** guarda tu decisión. Si cambias de opinión, cierra el juego y el lanzador, elimina solo `modern-ui/uap-es/choice` y abre el lanzador en español.

El UAP puede afectar a las misiones de una partida en curso. Renaissance guarda una copia verificada en `save-backups` antes de activar el paquete. Para volver al inglés sin quitar el UAP, cierra el juego y cambia el nombre de `modern-ui/uap-en/active/hotfix/spanish` a `spanish.off`. [Recuperación, registros e instalación desde un archivo local](uap-es.md)

## Primeros pasos

| Acción | Tecla predeterminada |
| --- | --- |
| Mover el personaje o la cámara | W A S D |
| Inventario, diario, ficha del personaje | I, L, C |
| Mapa y zoom | G y rueda del ratón |
| Hechizos, habilidades, esquemas | M, K, T |
| Terminar el turno | E |
| Menú de pausa | Esc |

En **Opciones → Gráficos** puedes ajustar **Tamaño del texto** y **Texto de botones** por separado entre el 75 y el 150 %. Los mapas HD son opcionales y ocupan unos 8 GB. Puedes jugar con los mapas originales y generar los detallados más tarde.

En **Opciones → Partida**, elige **Nivel máximo** (50, 100 o sin límite) y **Ganancia de EXP** (25, 50, 75 o 100 %). Las campañas nuevas empiezan con un límite de 50 y el 100 % de experiencia. Las partidas antiguas mantienen la progresión sin límite al 100 % hasta que la cambies.
