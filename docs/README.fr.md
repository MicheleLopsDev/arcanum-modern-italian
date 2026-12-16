# Arcanum Renaissance — Guide français

[English · Guide complet](../README.md) · **Français** · [Español](README.es.md) · [Русский](README.ru.md) · [Українська](README.uk.md)

Arcanum Renaissance modernise l’interface et les combats d’**Arcanum**. Vous pouvez diriger vos compagnons au tour par tour, comparer votre équipement, suivre une quête à l’écran et tracer un itinéraire sur la carte. Le didacticiel de l’île permet de découvrir ces commandes avant de commencer la campagne.

## Installer la version française

Utilisez votre exemplaire français d’**Arcanum 1.0.7.4**. Fermez le jeu et conservez une copie de vos sauvegardes. Choisissez un dossier dans lequel vous pouvez écrire.

| Système | Installation et lancement |
| --- | --- |
| Windows x64 | Ouvrez [l’installateur](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-windows-x64-setup.exe), sélectionnez le dossier contenant `Arcanum.exe`, puis utilisez le raccourci **Arcanum Renaissance**. |
| Linux x64 | Décompressez [l’archive Linux](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-linux-x64.zip) dans le dossier du jeu. Lancez `./"Play Arcanum Renaissance.sh"` depuis ce dossier. |
| Mac Apple Silicon | Décompressez [l’archive macOS](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-macos-arm64.zip) dans le dossier du jeu. Ouvrez **Arcanum Modern.app**. Le jeu nécessite macOS 11 ou une version ultérieure, la préparation automatique de l’UAP nécessite macOS 13. |

Dans **Langues**, le choix **Automatique** suit la langue du jeu installé. Utilisez les flèches pour parcourir les packs, **Actualiser** pour rechercher les mises à jour et **Désactivé** pour revenir au jeu de base. Les textes de la campagne proviennent de votre édition française. Changer la langue du lanceur ne traduit pas une édition anglaise en français. L’encodage par défaut convient aux accents français.

## Choisir les correctifs

Sur une installation française d’origine reconnue, le lanceur propose l’**Unofficial Arcanum Patch 2.0.2** avec **Base**, **Race Mod** et les correctifs **1.2.0 de Dergash**.

- **Installer** télécharge environ 485 Mo. Prévoyez 2 Go d’espace temporaire et la place pour la copie de vos sauvegardes. Renaissance reprend les textes français de votre jeu et conserve les conditions de dialogue, les scripts et les règles de l’UAP. Les voix d’origine sont conservées.
- **Continuer sans installer** mémorise votre choix. Pour revoir la proposition, fermez le lanceur puis supprimez uniquement `modern-ui/uap-fr/choice`.
- Si vous utilisez déjà l’UAP français de Renaissance, le lanceur peut proposer les correctifs 1.2.0 séparément. La préférence correspondante se trouve dans `modern-ui/uap-hotfix/fr/choice`.

**Partie en cours** — L’UAP peut modifier le déroulement des quêtes. Avant activation, Renaissance crée une copie vérifiée dans `save-backups`. Pour revenir aux données d’origine, fermez le jeu et renommez `modern-ui/uap-fr/active`. Pour retirer uniquement les correctifs supplémentaires, renommez le sous-dossier `hotfix`. Une partie enregistrée avec l’UAP peut en dépendre.

En cas d’échec, consultez `modern-ui/uap-probe.log` et `modern-ui/uap-fr/preparation.log`. [Détails techniques de l’adaptation française](uap-fr.md)

## Prendre le jeu en main

| Action | Raccourci par défaut |
| --- | --- |
| Déplacer le personnage ou la caméra sur un clavier AZERTY | Z Q S D |
| Inventaire, journal, fiche du personnage | I, L, C |
| Carte et zoom | G, puis molette |
| Sorts, compétences, schémas | M, K, T |
| Terminer le tour | E |
| Ouvrir le menu de pause | Échap |

Dans **Options → Graphismes**, réglez **Taille du texte** et **Texte des boutons** séparément, de 75 à 150 %. Les cartes HD sont facultatives et occupent environ 8 Go. Vous pouvez jouer avec les cartes d’origine et lancer la génération plus tard.

Dans les options de jeu, choisissez un **Niveau maximum** de 50, de 100 ou **Sans limite**, et des **Gains d’expérience** de 25, 50, 75 ou 100 %. Les nouvelles campagnes commencent par défaut avec une limite de 50 et des gains de 100 %. Les anciennes sauvegardes restent sans limite à 100 % jusqu’à votre prochaine modification.
