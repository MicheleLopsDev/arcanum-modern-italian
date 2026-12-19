/* Each controller prompt has its own English narration. Bracketed face
 * buttons are visual cues and are omitted from the recording script. */
static const char* tutorial_pad_line(enum TutorialStep step,const char** voice)
{
    switch(step){
    case TUTORIAL_HELLO:
        *voice="TUTORIAL_PAD_HELLO";
        return tr("Bienvenue dans Arcanum Renaissance. Déplacez-vous avec le stick gauche et pointez avec le droit. Validez avec le bouton du bas [A] et revenez avec celui de droite [B]. La touche View permet de passer les étapes facultatives.",
                  "Welcome to Arcanum Renaissance. Move with the left stick and point with the right. Use the bottom button to confirm [A] and the right button to go back [B]. Use the View button to skip optional lessons.");
    case TUTORIAL_GUIDE:
        *voice="TUTORIAL_PAD_GUIDE";
        return tr("Placez-vous face au garde et parlez-lui [A]. Choisissez une réponse avec la croix directionnelle et validez [A] pour le recruter.",
                  "Face the guard and interact [A]. Choose a reply with the directional pad and confirm [A] to invite him along.");
    case TUTORIAL_MOVE:
        *voice="TUTORIAL_PAD_MOVE";
        return tr("Inclinez le stick gauche pour marcher avec le garde, à fond pour courir. Son portrait indique sa vie et sa fatigue.",
                  "Tilt the left stick to walk with the guard. Push it all the way to run. His portrait shows his health and fatigue.");
    case TUTORIAL_CAMERA:
        *voice="TUTORIAL_PAD_CAMERA";
        return tr("Zoomez avec la gâchette droite et dézoomez avec la gauche.",
                  "Zoom in with the right trigger and out with the left.");
    case TUTORIAL_BAG:
        *voice="TUTORIAL_PAD_BAG";
        return tr("Appuyez sur la croix directionnelle vers le bas pour ouvrir l’inventaire. Parcourez les objets avec la croix.",
                  "Press down on the directional pad to open your inventory. Use the directional pad to move between items.");
    case TUTORIAL_SEARCH:
        *voice="TUTORIAL_PAD_SEARCH";
        return tr("Sélectionnez la recherche [A]. Sur Steam Deck, appuyez sur Steam et X pour écrire. Effacez ensuite la recherche.",
                  "Select the search box [A]. On Steam Deck, press Steam and X together to type. Clear the search afterwards.");
    case TUTORIAL_FILTER:
        *voice="TUTORIAL_PAD_FILTER";
        return tr("Pointez sur Armes avec le stick droit et validez [A] pour filtrer le sac.",
                  "Point at Weapons with the right stick and confirm [A] to filter your pack.");
    case TUTORIAL_DETAILS:
        *voice="TUTORIAL_PAD_DETAILS";
        return tr("Sélectionnez Tous [A], puis pointez sur un objet avec le stick droit pour lire sa fiche.",
                  "Select All [A], then point at an item with the right stick to read its details.");
    case TUTORIAL_COMPARE:
        *voice="TUTORIAL_PAD_COMPARE";
        return tr("Une fois Comparer l’équipement activé [A], pointez sur l’épée du garde pour la comparer à votre arme.",
                  "With Compare equipment enabled [A], point at the guard’s sword to compare it with your weapon.");
    case TUTORIAL_EQUIP:
        *voice="TUTORIAL_PAD_EQUIP";
        return tr("Sélectionnez une arme ou une armure dans le sac. Équipez-la avec le bouton du haut [Y].",
                  "Select a weapon or armour in your pack. Use the top face button [Y] to equip it.");
    case TUTORIAL_TRANSFER:
        *voice="TUTORIAL_PAD_TRANSFER";
        return tr("Fermez le sac [B]. Pointez sur le portrait du garde et ouvrez ses ordres [Y]. Choisissez l’échange [A] et donnez-lui un peu d’or.",
                  "Close your pack [B]. Point at the guard’s portrait and open his orders [Y]. Choose trade [A] and give him some gold.");
    case TUTORIAL_HOTBAR:
        *voice="TUTORIAL_PAD_HOTBAR";
        return tr("Revenez à votre inventaire. Sélectionnez la potion, ouvrez les raccourcis [X] et validez la première case [A].",
                  "Return to your inventory. Highlight the potion, open the quick slots [X] and confirm the first slot [A].");
    case TUTORIAL_BANK:
        *voice="TUTORIAL_PAD_BANK";
        return tr("Fermez le sac [B]. Maintenez LB ou L1 puis appuyez sur la gâchette gauche pour voir la deuxième série de raccourcis.",
                  "Close your pack [B]. Hold the left bumper, then squeeze the left trigger to see the second set of quick slots.");
    case TUTORIAL_DETACH:
        *voice="TUTORIAL_PAD_DETACH";
        return tr("Pointez sur le petit lien du portrait du garde avec le stick droit et validez [A] pour le détacher.",
                  "Point at the small link on the guard’s portrait with the right stick and confirm [A] to detach him.");
    case TUTORIAL_POSITION:
        *voice="TUTORIAL_PAD_POSITION";
        return tr("Sélectionnez le portrait du garde [A] puis déplacez-le vers la cheminée avec le stick gauche.",
                  "Select the guard’s portrait [A], then move him towards the fireplace with the left stick.");
    case TUTORIAL_REGROUP:
        *voice="TUTORIAL_PAD_REGROUP";
        return tr("Sélectionnez de nouveau le lien du portrait [A] pour que le garde vous suive.",
                  "Select the link on the portrait again [A] so the guard follows you.");
    case TUTORIAL_MAP:
        *voice="TUTORIAL_PAD_MAP";
        return tr("Appuyez à droite sur la croix directionnelle pour ouvrir la carte de l’île.",
                  "Press right on the directional pad to open the island map.");
    case TUTORIAL_ZOOM:
        *voice="TUTORIAL_PAD_ZOOM";
        return tr("Zoomez sur la carte avec les gâchettes. Déplacez la carte avec le stick gauche et le pointeur avec le droit.",
                  "Use the triggers to zoom on the map. Pan with the left stick and point with the right.");
    case TUTORIAL_NOTE:
        *voice="TUTORIAL_PAD_NOTE";
        return tr("Choisissez Note puis Par clic. Marquez la maison [A]. Nommez la note au clavier virtuel et enregistrez-la.",
                  "Choose Note, then By click. Mark the house [A]. Use the on-screen keyboard to name the note and save it.");
    case TUTORIAL_JOURNAL:
        *voice="TUTORIAL_PAD_JOURNAL";
        return tr("Fermez la carte [B]. Appuyez en haut sur la croix directionnelle pour ouvrir le journal.",
                  "Close the map [B]. Press up on the directional pad to open the journal.");
    case TUTORIAL_JOURNAL_FILTER:
        *voice="TUTORIAL_PAD_JOURNAL_FILTER";
        return tr("Ouvrez Quêtes [A]. Pointez sur En cours avec le stick droit et validez [A] pour filtrer la liste.",
                  "Open Quests [A]. Point at In progress with the right stick and confirm [A] to filter the list.");
    case TUTORIAL_TRACK:
        *voice="TUTORIAL_PAD_TRACK";
        return tr("Affichez toutes les quêtes. Sélectionnez celle des loups, ajoutez une étoile [A] puis épinglez-la [A] pour la suivre à l’écran.",
                  "Show all quests. Select the wolf quest, mark it with a star [A] and pin it [A] to track it on screen.");
    case TUTORIAL_SHEET:
        *voice="TUTORIAL_PAD_SHEET";
        return tr("Fermez le journal [B]. Appuyez à gauche sur la croix directionnelle pour ouvrir la fiche. Changez de section avec LB et RB.",
                  "Close the journal [B]. Press left on the directional pad to open your character sheet. Switch sections with the bumpers.");
    case TUTORIAL_PORTRAIT:
        *voice="TUTORIAL_PAD_PORTRAIT";
        return tr("Sélectionnez votre portrait [A] pour voir les visages disponibles. Revenez en arrière [B] pour garder le vôtre.",
                  "Select your portrait [A] to see the available faces. Go back [B] to keep your current portrait.");
    case TUTORIAL_SPELLS:
        *voice="TUTORIAL_PAD_SPELLS";
        return tr("Fermez la fiche [B]. Maintenez RB ou R1, visez Magie et relâchez. Sur Agilité du Feu, ouvrez les raccourcis [X], choisissez la case 2 et validez [A].",
                  "Close your sheet [B]. Hold the right bumper, point at Magic and release. Highlight Agility of Fire, open quick slots [X], choose slot two and confirm [A].");
    case TUTORIAL_SKILLS:
        *voice="TUTORIAL_PAD_SKILLS";
        return tr("Revenez en arrière [B] et ouvrez Compétences avec la roue RB ou R1. Sur Vol à la tire, ouvrez les raccourcis [X] et validez la case 3 [A].",
                  "Go back [B] and open Skills with the right bumper wheel. Highlight Pick Pocket, open quick slots [X] and confirm slot three [A].");
    case TUTORIAL_SCHEMATICS:
        *voice="TUTORIAL_PAD_SCHEMATICS";
        return tr("Fermez le panneau [B]. Maintenez RB ou R1, pointez sur Schémas et relâchez pour voir les composants.",
                  "Close the panel [B]. Hold the right bumper, point at Schematics and release to see crafting components.");
    case TUTORIAL_REST:
        *voice="TUTORIAL_PAD_REST";
        return tr("Revenez en arrière [B] et choisissez Repos dans la roue RB ou R1 pour voir les durées possibles.",
                  "Go back [B] and choose Rest from the right bumper wheel to see how long you can rest.");
    case TUTORIAL_SERVICES:
        *voice="TUTORIAL_PAD_SERVICES";
        return tr("Fermez le panneau [B]. Appuyez sur Start et ouvrez les Options. Dans Graphismes, choisissez Libre ou Vue suivie sous Mode de caméra, puis revenez au jeu [B].",
                  "Close the panel [B]. Press Start and open Options. Under Graphics, set Camera mode to Free or Follow Camera, then return to the game [B].");
    case TUTORIAL_ROUTE:
        *voice="TUTORIAL_PAD_ROUTE";
        return tr("Les sorties sont ouvertes. Appuyez à droite sur la croix. Tracez une route vers l’est avec le stick droit et validez [A]. Sélectionnez Suivre le chemin tracé [A].",
                  "The exits are open. Press right on the directional pad. Mark a route east with the right stick and confirm [A]. Select Follow the plotted route [A].");
    case TUTORIAL_FIGHT:
        *voice="TUTORIAL_PAD_FIGHT";
        return tr("Allez à l’est avec le stick gauche pour trouver les trois loups. Entrez en combat avec le bouton du haut [Y]. Restez en tour par tour.",
                  "Move east with the left stick to find the three wolves. Use the top face button [Y] to enter combat. Stay in turn-based mode.");
    case TUTORIAL_TURN:
        *voice="TUTORIAL_PAD_TURN";
        return tr("Appuyez sur le stick droit pour changer de cible. Attaquez [A] puis appuyez sur le stick gauche pour terminer le tour.",
                  "Click the right stick to cycle targets. Attack [A], then click the left stick to end your turn.");
    case TUTORIAL_AI:
        *voice="TUTORIAL_PAD_AI";
        return tr("Pointez sur la commande du compagnon en surbrillance avec le stick droit et validez [A] pour alterner entre contrôle manuel et automatique.",
                  "Point at the highlighted companion control with the right stick and confirm [A] to switch between manual and automatic turns.");
    case TUTORIAL_LOG:
        *voice="TUTORIAL_PAD_LOG";
        return tr("Pointez sur le journal de combat avec le stick droit et ouvrez-le [A] pour lire les attaques. Battez les trois loups.",
                  "Point at the combat log with the right stick and open it [A] to review attacks. Defeat all three wolves.");
    default:return NULL; /* The closing narration is shared. */
    }
}

static const char* tutorial_pad_return_line(const char** voice)
{
    *voice="TUTORIAL_PAD_RETURN";
    return tr("Sous le portrait du garde, sélectionnez Personnage [A] pour reprendre le contrôle de votre héros.",
              "Select Player [A] below the guard’s portrait to control your hero again.");
}

static void tutorial_pad_prompt(char* out,size_t size,const char* line)
{
    const SDL_GamepadButton faces[]={modern_pad_confirm(&gamepad),modern_pad_back(&gamepad),
        SDL_GAMEPAD_BUTTON_WEST,SDL_GAMEPAD_BUTTON_NORTH};
    const char* letters="ABXY";
    while(*line && size>1){
        const char* face=*line=='[' && line[1] && line[2]==']'?strchr(letters,line[1]):NULL;
        if(face){
            const char* name=modern_pad_button_name(&gamepad,faces[face-letters]);
            int n=snprintf(out,size,"[%s]",name);
            if(n<0 || (size_t)n>=size)break;
            out+=n;size-=n;line+=3;
        }else{
            *out++=*line++;size--;
        }
    }
    *out=0;
}
