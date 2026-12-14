# Arcanum Renaissance en español

Necesitas una instalación inglesa compatible de Arcanum. El lanzador ofrece
la traducción con cualquier variante regional del español, tanto de España como
de América. También puedes pulsar **EN/ES/FR** hasta ver el lanzador en español.
Si ya tienes el UAP de Renaissance, vuelve a abrir el lanzador tras cambiar el
idioma. En macOS la preparación automática requiere la versión 13 o posterior.

## Instalación

Elige **Instalar en español** para descargar la [traducción V3 de Clan DLAN
adaptada por L@Zar0](https://www.mediafire.com/file/u1tj13ftm347o04/Traduccion_ArcanumV3_UAPv91225.rar/file).
Renaissance comprueba la descarga, lee los textos sin ejecutar el instalador
antiguo y los adapta a [UAP 2.0.2 Base y Race Mod](https://terra-arcanum.com/drog/uap.html)
con las [correcciones 1.2.0 de Dergash](https://github.com/Dergash/arcanum-uap-hotfixes/releases/tag/1.2.0).
Incluye textos de la campaña Arcanum, los menús de Renaissance, el tutorial,
la vivienda y las descripciones de objetos AID. Las voces se conservan.

- Sin UAP, la descarga completa ocupa unos 527 MB. Reserva 2 GB libres más
  el espacio para la copia de tus partidas. El UAP modifica misiones, objetos,
  razas y reglas. Algunas partidas en curso pueden presentar incompatibilidades.
  Tendrás que volver a preparar los mapas HD.
- Con la versión inglesa de Renaissance del UAP y las correcciones 1.2.0,
  solo se descarga la V3, unos 42 MB. Si se ofrecen primero las correcciones,
  instálalas y vuelve a abrir el lanzador.
- Una instalación manual del UAP, la traducción antigua ya instalada u otros
  archivos incompatibles pueden impedir la preparación. Usa una copia inglesa
  limpia en una carpeta separada.

**Seguir en inglés** guarda tu decisión sin descargar el paquete español.
Para volver a ver la propuesta, cierra el juego y el lanzador, elimina solo
`modern-ui/uap-es/choice` y abre el lanzador en español.

## Recuperación

Antes de activar el paquete, Renaissance crea y verifica una copia de las
partidas en `save-backups`. Conserva las partidas más recientes por separado
antes de restaurar una copia. Consulta las instrucciones del ZIP.

Para volver al inglés sin quitar el UAP, cierra el juego y cambia el nombre de
`modern-ui/uap-en/active/hotfix/spanish` a `spanish.off`. Si se vuelve a ofrecer
la traducción, elige **Seguir en inglés**. Para reactivarla, recupera el nombre
`spanish` con el juego cerrado y la misma versión del UAP y sus correcciones.

Si falla la preparación, se conserva la instalación anterior. Consulta
`modern-ui/uap-probe.log` y `modern-ui/uap-es/preparation.log`.
Si ya tienes el RAR original, puedes usar desde la carpeta del juego
`ArcanumModern/uap/uap-helper --game . --mode install --language es --spanish-archive "ruta/al/archivo.rar"`.
En Windows, añade `.exe` a `uap-helper`. El resto de los componentes se
descargarán si hacen falta.
