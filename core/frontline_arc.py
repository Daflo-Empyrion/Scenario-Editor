# Empyrion Scenario Editor
# Copyright (C) 2026  Daflo
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Arc narratif « La Ligne de Front » : six missions ecrites par une passe
idempotente, meme contrat que `core/mission_arc.py` (chapitres PDA + CSV
EN/FR) auquel s'ajoute l'ecriture des dialogues de `Dialogues.ecf`.

Le joueur devient correspondant de terrain du GIN (reseau d'information
neutre du lore) pendant la guerre de factions ajoutee par
`core/conflict_warfare.py`. Chaque mission se termine par un CHOIX qui ouvre
un chapitre de branche (reputation, credits, texte de fin).

Ancrages : uniquement des groupes de POI que la passe conflit garantit —
`ConflictStarterMine` (tous les playfields planetaires sauf Akua, exemptee)
et la base Zirax (`ConflictZiraxBases` ou un groupe natif du playfield).
Zirax est toujours dans le roster : ces ancrages ne peuvent pas tomber sur
un monde sans cible.

Leviers moteur, tous verifies dans le corpus (voir docs/limites_moteur.md) :
`StartMessage: dlg;` (chapitre ET tache), `DialogOption` (Names = nom du
bloc de dialogue, Value = numero d'option), `NearPoi`, `SubjectKilled`,
`BlockDestroyed`+`CoreNPC`, `SetTimer`, `OnActivatePlayfieldOps:SpawnDrone`,
recompenses `XP`/`UP`/`Reputation`, `DropBox` (largage).

Pas d'objet-preuves : aucune recompense `Type: Item` n'existe dans le corpus
(seuls XP/UP/Reputation/ReputationTarget/LevelTarget/LevelIncrease/DropBox) ;
l'argent passe par `Player.Credit += n` dans un `OptionExecute` de dialogue.

Regle de tenue : jamais d'ecriture a la main dans PDA.yaml/Dialogues.ecf --
on modifie `MISSIONS`/`DIALOGUES` puis on relance la passe.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

from core.ai_realism import read_text_raw, write_text_raw
from core.mission_arc import (
    PDA_CSV, PDA_YAML, _chapter, _csv_ligne, _ensure_chapter, _rows,
    _strip_chapters, _yaml_parse_ok,
)

# Chaine DESACTIVEE le 23/11 (demande utilisateur) : trois structures
# essayees en jeu, aucune ne tient (activation par proximite rejouee,
# `WhenRewarded` qui masque le chapitre actif). Contenu conserve ; repasser
# a True reecrit les chapitres, a False les retire (PDA, CSV, dialogues).
FRONTLINE_ARC = False
PREFIX = "pda_FL"
GROUP = "pda_FLGroup"
DIALOGUES_ECF = "Content/Configuration/Dialogues.ecf"
DIALOGUES_CSV = "Content/Configuration/Dialogues.csv"

# --- Ancrages (groupes de POI ecrits par la passe conflit) ----------------
STARTER_MINE = ("ConflictStarterMine",)
# Zirax est toujours dans le roster ; le groupe natif depend du playfield.
ZIRAX_BASE = ("ConflictZiraxBases", "R2XenuMain", "R2XenuAuxT1")


def _ancres_manquantes(scenario: Path) -> list:
    """Groupes exiges par les missions et absents des playfields. Sans eux,
    `NearPoi` ne se declenche jamais : chapitres morts (vecu 03/12 : la
    passe conflit peut s'arreter sur un prefab manquant, pas celle-ci)."""
    texte = ""
    for path in (Path(scenario) / "Playfields").glob("*/*.yaml"):
        try:
            texte += read_text_raw(path)[0] + "\n"
        except OSError:
            continue
    manque = []
    if not any(re.search(r"GroupName:\s*" + g + r"\b", texte)
               for g in STARTER_MINE):
        manque.append(STARTER_MINE[0])
    if not any(re.search(r"GroupName:\s*" + g + r"\b", texte)
               for g in ZIRAX_BASE):
        manque.append(ZIRAX_BASE[0])
    return manque
FACTIONS = ("Zirax", "Kriel", "Warlord", "Pirates", "TheLegacy", "Polaris",
            "Talon", "Farr", "UCH", "Wastelanders", "Colonists", "ARC",
            "Xenu", "Rados", "Epsilon", "Ghyst", "Serdu", "Abyssal",
            "Alien", "Tesch", "Trader")
FACTION_MINES = tuple("Conflict" + f + "Mines" for f in FACTIONS)
# EClass reellement spawnees par nos ops (le nom doit correspondre exactement).
DRONE_KILLS = ("DroneSmallFast01Minigun", "DroneSmallFast01Rocket")

# --- Une mission = un chapitre. Champs reconnus par `_chapter()` ----------
MISSIONS: Tuple[Dict, ...] = (
    {
        "id": "FL1",
        "visibility": "Always",
        "group": GROUP,
        "group_text": ("[c][fbff00]The Frontline[-][/c]",
                       "[c][fbff00]La Ligne de Front[-][/c]"),
        "title": ("The Frontline I: First Despatch",
                  "La Ligne de Front I : premier despatch"),
        "desc": ("GIN needs eyes on the front. Activate this mission to take "
                 "Desk 7's call, then go look at the silent shaft.",
                 "Le GIN cherche des yeux sur le front. Activez cette mission "
                 "pour prendre l'appel du Desk 7, puis allez voir le puits "
                 "qui ne répond plus."),
        "start_dialogue": "FL1_Call",
        "tasks": (
            {"title": ("Answer the GIN call", "Répondre à l'appel du GIN"),
             "actions": ({"title": ("Listen to the message",
                                    "Écouter le message"),
                          "desc": ("Desk 7 opened a channel on your PDA.",
                                   "Le Desk 7 a ouvert un canal sur votre PDA."),
                          "check": "DialogOption", "names": ["FL1_Call"],
                          "value": 1, "manual": True},)},
            {"title": ("Reach the shaft", "Rejoindre le puits"),
             "actions": ({"title": ("Go down to the shaft",
                                    "Descendre au puits"),
                          "desc": ("The foremen call it old Tarn's shaft.",
                                   "Les foreurs l'appellent le puits du vieux "
                                   "Tarn."),
                          "check": "NearPoi", "names": STARTER_MINE,
                          "trigger_distance": 150},)},
            {"title": ("Clear the patrol", "Nettoyer la patrouille"),
             "ops": {"OnActivatePlayfieldOps": ("SpawnDrone: 2; DroneSmallFast01Minigun; NearPlayer", "SpawnDrone: 1; DroneSmallFast01Rocket; NearPlayer")},
             "actions": ({"title": ("Shoot down the Zirax drones",
                                    "Abattre les drones Zirax"),
                          "desc": ("They are circling the pit head, low and "
                                   "slow.",
                                   "Ils tournent au-dessus du carreau, bas et "
                                   "lents."),
                          "check": "SubjectKilled", "manual": True, "names": DRONE_KILLS,
                          "amount": 3},)},
            {"title": ("Destroy the jammer", "Détruire le brouilleur"),
             "actions": ({"title": ("Kill the shaft core",
                                    "Éteindre le noyau du puits"),
                          "desc": ("A Zirax emitter is welded to the core: it "
                                   "swallows the foremen's log.",
                                   "Un émetteur Zirax est soudé au noyau : il "
                                   "avale le journal des foreurs."),
                          "check": "BlockDestroyed", "manual": True, "names": STARTER_MINE,
                          "types": ["CoreNPC"], "amount": 1},)},
        ),
        "rewards": ({"type": "XP", "count": 60},
                    {"type": "UP", "count": 1}),
        "done": ("Old Tarn's shaft was not abandoned: the Zirax were testing "
                 "a jammer on the independents.",
                 "Le puits du vieux Tarn n'était pas abandonné : les Zirax y "
                 "testaient un brouilleur sur les indépendants."),
        "done_dialogue": "FL1_Filed",
        "prereq": "pda_FL2Title",
        "activate_next": "pda_FL2Title",
        "sound": "Sounds/Misc/DroneSignalBad",
    },
    {
        "id": "FL2",
        "visibility": "Always",
        "title": ("The Frontline II: The Witness",
                  "La Ligne de Front II : le témoin"),
        "desc": ("A Zirax quartermaster wants out. He says he holds the "
                 "forced-labour manifests. His base will not let him leave.",
                 "Un intendant Zirax veut passer à l'Ouest. Il dit détenir les "
                 "manifestes du travail forcé. Sa base ne le laissera pas "
                 "partir."),
        "activatable": "WhenRewarded",
        "start_dialogue": "FL2_Call",
        "tasks": (
            {"title": ("Take the call", "Prendre l'appel"),
             "actions": ({"title": ("Listen to the defector's contact",
                                    "Écouter le contact du déserteur"),
                          "desc": ("The frequency is in your PDA.",
                                   "La fréquence est dans votre PDA."),
                          "check": "DialogOption", "names": ["FL2_Call"],
                          "value": 1, "manual": True},)},
            {"title": ("Reach the base", "Rejoindre la base"),
             "actions": ({"title": ("Approach the Zirax compound",
                                    "Approcher du complexe Zirax"),
                          "desc": ("The hangar is on the north side.",
                                   "Le hangar est sur la face nord."),
                          "check": "NearPoi", "names": ZIRAX_BASE,
                          "trigger_distance": 200},)},
            {"title": ("Cut the hangar power", "Couper le hangar"),
             "actions": ({"title": ("Destroy the hangar core",
                                    "Détruire le noyau du hangar"),
                          "desc": ("No core, no doors. That is his only "
                                   "window.",
                                   "Pas de noyau, pas de portes. C'est sa "
                                   "seule fenêtre."),
                          "check": "BlockDestroyed", "manual": True, "names": ZIRAX_BASE,
                          "types": ["CoreNPC"], "amount": 1},)},
            {"title": ("Wait for the extraction",
                      "Attendre l'extraction"),
             "actions": ({"title": ("Hold the north road",
                                    "Tenir la route nord"),
                          "desc": ("He is slow and he is scared. Four "
                                   "minutes.",
                                   "Il est lent et il a peur. Quatre minutes."),
                          "check": "SetTimer", "set_timer": 240,
                          "timer_rate": 1},)},
        ),
        "rewards": ({"type": "XP", "count": 100},
                    {"type": "UP", "count": 1}),
        "done": ("The quartermaster is outside, the manifest is in your bag, "
                 "and his base is already looking for him.",
                 "L'intendant est dehors, le manifeste est dans votre sac, et "
                 "sa base le cherche déjà."),
        "done_dialogue": "FL2_Choice",
        "prereq": "pda_FL3Title",
        "activate_next": "pda_FL3Title",
    },
    {
        "id": "FL3",
        "visibility": "Always",
        "title": ("The Frontline III: The Bleeding Seam",
                  "La Ligne de Front III : la mine qui saigne"),
        "desc": ("A collapsed seam under a border. Two crews, two stories, no "
                 "official survivor. One shift boss will talk if you get him "
                 "out.",
                 "Un filon effondré sous une frontière. Deux équipes, deux "
                 "versions, aucun survivant officiel. Un chef d'équipe parle "
                 "si on le sort de là."),
        "activatable": "WhenRewarded",
        "start_dialogue": "FL3_Call",
        "tasks": (
            {"title": ("Take the call", "Prendre l'appel"),
             "actions": ({"title": ("Listen to the GIN brief",
                                    "Écouter le briefing du GIN"),
                          "desc": ("Desk 7 wants the survey, not the official "
                                   "story.",
                                   "Le Desk 7 veut la coupe, pas la version "
                                   "officielle."),
                          "check": "DialogOption", "names": ["FL3_Call"],
                          "value": 1, "manual": True},)},
            {"title": ("Reach the seam", "Rejoindre le filon"),
             "actions": ({"title": ("Go to the mine", "Aller à la mine"),
                          "desc": ("Any faction mine will do: they all dig the "
                                   "same belt.",
                                   "N'importe quelle mine de faction fera "
                                   "l'affaire : elles creusent toutes la même "
                                   "veine."),
                          "check": "NearPoi", "names": FACTION_MINES,
                          "trigger_distance": 150},)},
            {"title": ("Clear the pit head", "Dégager le carreau"),
             "ops": {"OnActivatePlayfieldOps": ("SpawnDrone: 2; DroneSmallFast01Minigun; NearPlayer",)},
             "actions": ({"title": ("Drive off the drones",
                                    "Repousser les drones"),
                          "desc": ("Somebody does not want the seam "
                                   "measured.",
                                   "Quelqu'un ne veut pas qu'on mesure ce "
                                   "filon."),
                          "check": "SubjectKilled", "manual": True, "names": DRONE_KILLS,
                          "amount": 2},)},
            {"title": ("Run the survey", "Relever la coupe"),
             "actions": ({"title": ("Take the reading",
                                    "Prendre la mesure"),
                          "desc": ("The rock does not lie, but it takes "
                                   "ninety seconds.",
                                   "La roche ne ment pas, mais elle demande "
                                   "quatre-vingt-dix secondes."),
                          "check": "SetTimer", "set_timer": 90,
                          "timer_rate": 1},)},
        ),
        "rewards": ({"type": "XP", "count": 120},
                    {"type": "UP", "count": 1}),
        "done": ("The seam dives under Zirax ground, not the neighbour's. The "
                 "shift boss is waiting for your call.",
                 "Le filon plonge sous le sol zirax, pas sous celui du voisin. "
                 "Le chef d'équipe attend votre décision."),
        "done_dialogue": "FL3_Choice",
        "prereq": "pda_FL4Title",
        "activate_next": "pda_FL4Title",
    },
    {
        "id": "FL4",
        "visibility": "Always",
        "title": ("The Frontline IV: Siege Night",
                  "La Ligne de Front IV : nuit de siège"),
        "desc": ("Because of your article the Zirax have decided old Tarn's "
                 "shaft is an intelligence post. They are coming to level it. "
                 "The foremen are still inside.",
                 "À cause de votre article, les Zirax ont décidé que le puits "
                 "du vieux Tarn était un poste de renseignement. Ils viennent "
                 "le raser. Les foreurs sont encore dedans."),
        "activatable": "WhenRewarded",
        "start_dialogue": "FL4_Call",
        "tasks": (
            {"title": ("Take the call", "Prendre l'appel"),
             "actions": ({"title": ("Answer Desk 7", "Répondre au Desk 7"),
                          "desc": ("They are already in the air.",
                                   "Ils sont déjà en l'air."),
                          "check": "DialogOption", "names": ["FL4_Call"],
                          "value": 1, "manual": True},)},
            {"title": ("Prepare the shaft", "Préparer le puits"),
             "actions": ({"title": ("Two minutes", "Deux minutes"),
                          "desc": ("Get the foremen under cover.",
                                   "Mettez les foreurs à couvert."),
                          "check": "SetTimer", "set_timer": 120,
                          "timer_rate": 1},)},
            {"title": ("Wave one", "Première vague"),
             "ops": {"OnActivatePlayfieldOps": (
                 "SpawnDrone: 3; DroneSmallFast01Minigun; NearPlayer",)},
             "actions": ({"title": ("Hold the pit head",
                                    "Tenir le carreau"),
                          "desc": ("Three of them, low and fast.",
                                   "Trois, bas et rapides."),
                          "check": "SubjectKilled", "manual": True, "names": DRONE_KILLS,
                          "amount": 3},)},
            {"title": ("Resupply", "Ravitailler"),
             "rewards": ({"type": "DropBox", "air_drop": True,
                          "drop_range": 100,
                          "drop_box": ("5.8mmBullet:60", "EnergyCell:10",
                                       "Bandages:5")},),
             "actions": ({"title": ("Pick up the drop",
                                    "Récupérer le largage"),
                          "desc": ("Somebody upstairs is still awake.",
                                   "Quelqu'un en haut veille encore."),
                          "check": "WaitAction", "amount": 1,
                          "manual": True},)},
            {"title": ("Hold until dawn", "Tenir jusqu'à l'aube"),
             "ops": {"OnActivatePlayfieldOps": (
                 "SpawnDrone: 3; DroneSmallFast01Minigun; NearPlayer",
                 "SpawnDrone: 2; DroneSmallFast01Rocket; NearPlayer")},
             "actions": ({"title": ("Break the last wave",
                                    "Briser la dernière vague"),
                          "desc": ("The rest of the night is noise.",
                                   "Le reste de la nuit n'est que du bruit."),
                          "check": "SubjectKilled", "manual": True, "names": DRONE_KILLS,
                          "amount": 3},)},
        ),
        "rewards": ({"type": "XP", "count": 160},
                    {"type": "UP", "count": 2}),
        "done": ("Dawn on a ploughed pit head that is still standing.",
                 "L'aube sur un carreau labouré qui tient encore debout."),
        "done_dialogue": "FL4_Hold",
        "prereq": "pda_FL5Title",
        "activate_next": "pda_FL5Title",
        "sound": "Sounds/Misc/DroneSignalGood",
    },
    {
        "id": "FL5",
        "visibility": "Always",
        "title": ("The Frontline V: The Massacre",
                  "La Ligne de Front V : le massacre"),
        "desc": ("A colonist convoy was destroyed inside Zirax ground. Three "
                 "stories, no proof. The recorder is still in the wreck, and "
                 "the officer who gave the order is on site.",
                 "Un convoi de colons a été détruit en zone zirax. Trois "
                 "versions, aucune preuve. L'enregistreur est encore dans "
                 "l'épave, et l'officier qui a donné l'ordre est sur place."),
        "activatable": "WhenRewarded",
        "start_dialogue": "FL5_Call",
        "tasks": (
            {"title": ("Take the call", "Prendre l'appel"),
             "actions": ({"title": ("Listen to Desk 7",
                                    "Écouter le Desk 7"),
                          "desc": ("Three versions, one recorder.",
                                   "Trois versions, un enregistreur."),
                          "check": "DialogOption", "names": ["FL5_Call"],
                          "value": 1, "manual": True},)},
            {"title": ("Reach the wreck", "Rejoindre l'épave"),
             "actions": ({"title": ("Go to the compound",
                                    "Aller au complexe"),
                          "desc": ("The convoy died on its doorstep.",
                                   "Le convoi est mort sur son seuil."),
                          "check": "NearPoi", "names": ZIRAX_BASE,
                          "trigger_distance": 200},)},
            {"title": ("Silence the officer", "Faire taire l'officier"),
             "actions": ({"title": ("Kill the Zirax commander",
                                    "Abattre le commandant Zirax"),
                          "desc": ("He is the only one who can order the "
                                   "recorder wiped.",
                                   "Lui seul peut ordonner l'effacement de "
                                   "l'enregistreur."),
                          "check": "SubjectKilled", "manual": True,
                          "names": ("ZiraxCommander",), "amount": 1},)},
            {"title": ("Pull the recorder", "Extraire l'enregistreur"),
             "actions": ({"title": ("One minute of black box",
                                    "Une minute de boîte noire"),
                          "desc": ("It is still warm.",
                                   "Il est encore tiède."),
                          "check": "SetTimer", "set_timer": 60,
                          "timer_rate": 1},)},
        ),
        "rewards": ({"type": "XP", "count": 150},
                    {"type": "UP", "count": 2}),
        "done": ("No doubt left: the order came from the officer. Publish, "
                 "and it is open war with the Zirax. Bury it, and it is a "
                 "cheque and a silence.",
                 "Plus aucun doute : l'ordre vient de l'officier. Publier, "
                 "c'est la guerre ouverte avec les Zirax. Enterrer, c'est un "
                 "chèque et un silence."),
        "done_dialogue": "FL5_Choice",
        "prereq": "pda_FL6Title",
        "activate_next": "pda_FL6Title",
    },
    {
        "id": "FL6",
        "visibility": "Always",
        "title": ("The Frontline VI: The Ceasefire",
                  "La Ligne de Front VI : le cessez-le-feu"),
        "desc": ("The dossier is complete. It can stop the war, if nobody "
                 "jams it. The Zirax relay covering the sector is still "
                 "running.",
                 "Le dossier est complet. Il peut arrêter la guerre, si "
                 "personne ne le brouille. Le relais zirax qui couvre le "
                 "secteur tourne encore."),
        "activatable": "WhenRewarded",
        "start_dialogue": "FL6_Call",
        "tasks": (
            {"title": ("Take the call", "Prendre l'appel"),
             "actions": ({"title": ("Answer Desk 7", "Répondre au Desk 7"),
                          "desc": ("Last despatch.",
                                   "Dernier despatch."),
                          "check": "DialogOption", "names": ["FL6_Call"],
                          "value": 1, "manual": True},)},
            {"title": ("Reach the relay", "Rejoindre le relais"),
             "actions": ({"title": ("Go to the compound",
                                    "Aller au complexe"),
                          "desc": ("The relay sits on the roof.",
                                   "Le relais est sur le toit."),
                          "check": "NearPoi", "names": ZIRAX_BASE,
                          "trigger_distance": 200},)},
            {"title": ("Kill the relay", "Éteindre le relais"),
             "ops": {"OnActivatePlayfieldOps": ("SpawnDrone: 2; DroneSmallFast01Minigun; NearPlayer", "SpawnDrone: 1; DroneSmallFast01Rocket; NearPlayer")},
             "actions": ({"title": ("Destroy the relay core",
                                    "Détruire le noyau du relais"),
                          "desc": ("No core, no jamming.",
                                   "Pas de noyau, pas de brouillage."),
                          "check": "BlockDestroyed", "manual": True, "names": ZIRAX_BASE,
                          "types": ["CoreNPC"], "amount": 1},)},
            {"title": ("Open the window", "Ouvrir la fenêtre"),
             "actions": ({"title": ("Two minutes of clean air",
                                    "Deux minutes de ciel clair"),
                          "desc": ("The antenna needs a clear band.",
                                   "L'antenne a besoin d'une bande libre."),
                          "check": "SetTimer", "set_timer": 120,
                          "timer_rate": 1},)},
        ),
        "rewards": ({"type": "XP", "count": 200},
                    {"type": "UP", "count": 3}),
        "done": ("The relay is dead. The dossier is on the antenna.",
                 "Le relais est mort. Le dossier est sur l'antenne."),
        "done_dialogue": "FL6_Choice",
    },
)


# --- Consignes radio par tache ------------------------------------------
# Une ligne au demarrage de chaque tache : sans elle, le joueur valide le
# dialogue et ne sait pas quoi faire ensuite (retour en jeu du 23/11).
CUES = {
    ("FL1", 2): ("The shaft is marked on your HUD. Follow the marker.",
                 "Le puits est marqué sur votre HUD. Suivez le marqueur."),
    ("FL1", 3): ("Three Zirax drones are circling the pit head. Shoot them "
                 "down.",
                 "Trois drones Zirax tournent au-dessus du carreau. "
                 "Abattez-les."),
    ("FL1", 4): ("The core is the central block of the shaft. Destroy it to "
                 "free the foremen's log.",
                 "Le noyau est le bloc central du puits. Détruisez-le pour "
                 "libérer le journal des foreurs."),
    ("FL2", 1): ("The defector's contact is waiting on your frequency.",
                 "Le contact du déserteur attend sur votre fréquence."),
    ("FL2", 2): ("The Zirax compound is marked. Approach within 200 m.",
                 "Le complexe Zirax est marqué. Approchez à moins de 200 m."),
    ("FL2", 3): ("The hangar core is on the north face. Destroy it.",
                 "Le noyau du hangar est sur la face nord. Détruisez-le."),
    ("FL2", 4): ("Hold the north road for four minutes: the extraction is "
                 "coming.",
                 "Tenez la route nord quatre minutes : l'extraction arrive."),
    ("FL3", 1): ("Desk 7 sent the brief. Read it and go.",
                 "Le Desk 7 a envoyé le briefing. Lisez-le et partez."),
    ("FL3", 2): ("Any faction mine will do: the seam runs under all of them.",
                 "N'importe quelle mine de faction fera l'affaire : la veine "
                 "passe sous toutes."),
    ("FL3", 3): ("Drones are guarding the pit head. Clear them.",
                 "Des drones gardent le carreau. Dégagez-le."),
    ("FL3", 4): ("Take the survey: ninety seconds without moving.",
                 "Relevez la coupe : quatre-vingt-dix secondes sans bouger."),
    ("FL4", 1): ("Answer Desk 7.", "Répondez au Desk 7."),
    ("FL4", 2): ("Two minutes: get the foremen under cover.",
                 "Deux minutes : mettez les foreurs à couvert."),
    ("FL4", 3): ("First wave: three drones. Hold the pit head.",
                 "Première vague : trois drones. Tenez le carreau."),
    ("FL4", 4): ("A supply drop is coming. Pick it up.",
                 "Un largage arrive. Récupérez-le."),
    ("FL4", 5): ("Last wave: five contacts. Hold until dawn.",
                 "Dernière vague : cinq contacts. Tenez jusqu'à l'aube."),
    ("FL5", 1): ("The convoy recorder is still in the wreck.",
                 "L'enregistreur du convoi est encore dans l'épave."),
    ("FL5", 2): ("The compound is marked. Approach within 200 m.",
                 "Le complexe est marqué. Approchez à moins de 200 m."),
    ("FL5", 3): ("Kill the Zirax commander before he wipes the recorder.",
                 "Abattez le commandant Zirax avant qu'il efface "
                 "l'enregistreur."),
    ("FL5", 4): ("Pull the recorder: one minute.",
                 "Extraire l'enregistreur : une minute."),
    ("FL6", 1): ("The dossier is ready. Answer Desk 7.",
                 "Le dossier est prêt. Répondez au Desk 7."),
    ("FL6", 2): ("The relay sits on the roof of the compound.",
                 "Le relais est sur le toit du complexe."),
    ("FL6", 3): ("Destroy the relay core.",
                 "Détruisez le noyau du relais."),
    ("FL6", 4): ("Two minutes of clear band: stay in place.",
                 "Deux minutes de bande libre : restez sur place."),
}
# Tache dont la premiere action est un `NearPoi` : on y ajoute un marqueur
# HUD (`GuidingDistance`, idiome des activations de RE2).
GUIDED = (("FL1A", 1), ("FL1", 2), ("FL2", 2), ("FL3", 2), ("FL5", 2),
          ("FL6", 2))
_CLOTURE = ("Close the despatch in your PDA.",
            "Clôturez le papier dans votre PDA.")
for _ms in MISSIONS:
    if _ms["id"][-1].isalpha():                 # FL2A, FL3B, FL5A, FL6B...
        _ms["tasks"][0]["start_text"] = _CLOTURE
    for _i, _tache in enumerate(_ms.get("tasks") or (), 1):
        _cue = CUES.get((_ms["id"], _i))
        if _cue:
            _tache["start_text"] = _cue
        if (_ms["id"], _i) in GUIDED:
            _tache["actions"][0]["guiding_distance"] = 149

# --- Dialogues (Dialogues.ecf + Dialogues.csv) ----------------------------
# Un bloc = un ecran de dialogue. `text` et les `label` sont des JETONS CSV :
# le texte francais/anglais vit uniquement dans DIALOGUE_TEXTS.
_D = "dialogue_FL"

DIALOGUES: Tuple[Dict, ...] = (
    # ---- FL1 ----
    {"name": "FL1_Call", "speaker": _D + "Voice",
     "text": _D + "1CallOut",
     "options": ({"label": _D + "1CallOpt1", "next": "FL1_Brief"},
                 {"label": _D + "1CallOpt2", "next": "FL1_Pay"})},
    {"name": "FL1_Brief", "speaker": _D + "Voice",
     "text": _D + "1BriefOut",
     "options": ({"label": _D + "1BriefOpt1", "next": "End"},)},
    {"name": "FL1_Pay", "speaker": _D + "Voice",
     "text": _D + "1PayOut",
     "options": ({"label": _D + "1PayOpt1", "next": "FL1_Brief"},
                 {"label": _D + "1PayOpt2", "next": "End"})},
    {"name": "FL1_Filed", "speaker": _D + "Voice",
     "text": _D + "1FiledOut",
     "options": ({"label": _D + "1FiledOpt1", "next": "End"},)},
    # ---- FL2 ----
    {"name": "FL2_Call", "speaker": _D + "Voice",
     "text": _D + "2CallOut",
     "options": ({"label": _D + "2CallOpt1", "next": "End"},)},
    {"name": "FL2_Choice", "speaker": _D + "Voice",
     "text": _D + "2ChoiceOut",
     "options": ({"label": _D + "2ChoiceOpt1", "next": "FL2A_Open",
                  "execute": "AddReputation(Faction.Colonists, 200); AddReputation(Faction.Zirax, -300)"},
                 {"label": _D + "2ChoiceOpt2", "next": "FL2B_Open",
                  "execute": "AddItem('AncientRelics', 4); Player.Credit += 3000; AddReputation(Faction.Zirax, 200); AddReputation(Faction.Colonists, -150)"})},
    {"name": "FL2A_Open", "speaker": _D + "Voice",
     "text": _D + "2AOpenOut",
     "options": ({"label": _D + "2AOpenOpt1", "next": "End"},)},
    {"name": "FL2B_Open", "speaker": _D + "Voice",
     "text": _D + "2BOpenOut",
     "options": ({"label": _D + "2BOpenOpt1", "next": "End"},)},
    # ---- FL3 ----
    {"name": "FL3_Call", "speaker": _D + "Voice",
     "text": _D + "3CallOut",
     "options": ({"label": _D + "3CallOpt1", "next": "End"},)},
    {"name": "FL3_Choice", "speaker": _D + "Voice",
     "text": _D + "3ChoiceOut",
     "options": ({"label": _D + "3ChoiceOpt1", "next": "FL3A_Open",
                  "execute": "AddReputation(Faction.Zirax, 150); AddReputation(Faction.Colonists, -150)"},
                 {"label": _D + "3ChoiceOpt2", "next": "FL3B_Open"})},
    {"name": "FL3A_Open", "speaker": _D + "Voice",
     "text": _D + "3AOpenOut",
     "options": ({"label": _D + "3AOpenOpt1", "next": "End"},)},
    {"name": "FL3B_Open", "speaker": _D + "Voice",
     "text": _D + "3BOpenOut",
     "options": ({"label": _D + "3BOpt1", "next": "End"},)},
    # ---- FL4 ----
    {"name": "FL4_Call", "speaker": _D + "Voice",
     "text": _D + "4CallOut",
     "options": ({"label": _D + "4CallOpt1", "next": "End"},)},
    {"name": "FL4_Hold", "speaker": _D + "Voice",
     "text": _D + "4HoldOut",
     "options": ({"label": _D + "4HoldOpt1", "next": "End"},)},
    # ---- FL5 ----
    {"name": "FL5_Call", "speaker": _D + "Voice",
     "text": _D + "5CallOut",
     "options": ({"label": _D + "5CallOpt1", "next": "End"},)},
    {"name": "FL5_Choice", "speaker": _D + "Voice",
     "text": _D + "5ChoiceOut",
     "options": ({"label": _D + "5ChoiceOpt1", "next": "FL5A_Open",
                  "execute": "AddReputation(Faction.Colonists, 300); AddReputation(Faction.Zirax, -400)"},
                 {"label": _D + "5ChoiceOpt2", "next": "FL5B_Open",
                  "execute": "AddItem('AncientRelics', 10); Player.Credit += 8000; AddReputation(Faction.Zirax, 250); AddReputation(Faction.Colonists, -250)"})},
    {"name": "FL5A_Open", "speaker": _D + "Voice",
     "text": _D + "5AOpenOut",
     "options": ({"label": _D + "5AOpenOpt1", "next": "End"},)},
    {"name": "FL5B_Open", "speaker": _D + "Voice",
     "text": _D + "5BOpenOut",
     "options": ({"label": _D + "5BOpenOpt1", "next": "End"},)},
    # ---- FL6 ----
    {"name": "FL6_Call", "speaker": _D + "Voice",
     "text": _D + "6CallOut",
     "options": ({"label": _D + "6CallOpt1", "next": "End"},)},
    {"name": "FL6_Choice", "speaker": _D + "Voice",
     "text": _D + "6ChoiceOut",
     "options": ({"label": _D + "6ChoiceOpt1", "next": "FL6A_Open",
                  "execute": "AddReputation(Faction.Colonists, 300); AddReputation(Faction.Talon, 300); AddReputation(Faction.UCH, 300)"},
                 {"label": _D + "6ChoiceOpt2", "next": "FL6B_Open",
                  "execute": "AddItem('AncientRelics', 20); AddReputation(Faction.Zirax, 100)"})},
    {"name": "FL6A_Open", "speaker": _D + "Voice",
     "text": _D + "6AOpenOut",
     "options": ({"label": _D + "6AOpenOpt1", "next": "End"},)},
    {"name": "FL6B_Open", "speaker": _D + "Voice",
     "text": _D + "6BOpenOut",
     "options": ({"label": _D + "6BOpt1", "next": "End"},)},
)

# Textes des dialogues : (anglais, francais) par jeton.
DIALOGUE_TEXTS: Dict[str, Tuple[str, str]] = {
    _D + "Voice": ("Vera Sarn - GIN Desk 7", "Véra Sarn — GIN Desk 7"),
    _D + "1CallOut": (
        "GIN Desk 7, Vera Sarn. You are the only freelancer within three "
        "jumps of a shaft that stopped answering. I need a despatch, not a "
        "rescue: land, look, and tell me what the Zirax are doing to the "
        "independents.",
        "GIN Desk 7, Véra Sarn. Vous êtes le seul indépendant à trois sauts "
        "d'un puits qui ne répond plus. Je veux un papier, pas un sauvetage : "
        "posez-vous, regardez, et dites-moi ce que les Zirax font aux "
        "indépendants."),
    _D + "1CallOpt1": ("I am listening.", "J'écoute."),
    _D + "1CallOpt2": ("Who is paying?", "Qui paie ?"),
    _D + "1BriefOut": (
        "Old Tarn's shaft. The foremen went off the air six hours ago. The "
        "pit head is occupied and I do not know by whom. Come back with "
        "enough to write a piece.",
        "Le puits du vieux Tarn. Les foreurs se sont tus il y a six heures. "
        "Le carreau est occupé et je ne sais pas par qui. Revenez avec de "
        "quoi écrire un article."),
    _D + "1BriefOpt1": ("On my way.", "J'y vais."),
    _D + "1PayOut": (
        "GIN pays for paper, not for bodies. Bring me a true story and you "
        "get paid. Bring me a corpse and I write the obituary.",
        "Le GIN paie au papier, pas au corps. Ramenez-moi une histoire vraie "
        "et vous serez payé. Ramenez-moi un cadavre et j'écris la nécrologie."),
    _D + "1PayOpt1": ("Understood. I am listening.",
                      "Compris. J'écoute."),
    _D + "1PayOpt2": ("Not today.", "Pas aujourd'hui."),
    _D + "1FiledOut": (
        "First despatch received. Old Tarn's shaft was not abandoned: the "
        "Zirax were testing a jammer on the independents. It is small, but it "
        "is a start - and it tastes of powder.",
        "Premier despatch reçu. Le puits du vieux Tarn n'était pas "
        "abandonné : les Zirax y testaient un brouilleur sur les "
        "indépendants. C'est petit, mais c'est un début — et ça a un goût de "
        "poudre."),
    _D + "1FiledOpt1": ("Done.", "Terminé."),
    _D + "2CallOut": (
        "A Zirax quartermaster wants to cross over. He says he holds the "
        "forced-labour manifests, and he wants to be walked out of his own "
        "base. The hangar core runs the doors. Cut it, he leaves. After that, "
        "you decide what he is worth.",
        "Un intendant Zirax veut passer. Il dit détenir les manifestes du "
        "travail forcé, et il veut qu'on le sorte de sa propre base. Le noyau "
        "du hangar alimente les portes. Coupez-le, il sort. Après, c'est vous "
        "qui décidez ce qu'il vaut."),
    _D + "2CallOpt1": ("Understood.", "Compris."),
    _D + "2ChoiceOut": (
        "The quartermaster is outside, the manifest is in your bag, and his "
        "base is already looking for him. GIN can protect him - or you can "
        "hand him and the manifest back for Zirax silence. Your call.",
        "L'intendant est dehors, le manifeste est dans votre sac, et sa base "
        "le cherche déjà. Le GIN peut le protéger — ou vous pouvez le rendre, "
        "lui et le manifeste, contre le silence zirax. À vous de voir."),
    _D + "2ChoiceOpt1": ("Protect him.", "Le protéger."),
    _D + "2ChoiceOpt2": ("Hand him back.", "Le livrer."),
    _D + "2AOpenOut": (
        "You walked him out through the north face. He talked for two hours: "
        "names, quotas, graves. The manifest is published. The Colonists know "
        "a name; the Zirax know yours.",
        "Vous l'avez fait passer par la face nord. Il a parlé deux heures : "
        "des noms, des quotas, des tombes. Le manifeste est publié. Les Colons "
        "connaissent un nom ; les Zirax connaissent le vôtre."),
    _D + "2AOpenOpt1": ("Close the file.", "Classer le dossier."),
    _D + "2BOpenOut": (
        "The Zirax commander took the manifest and the deserter. He paid "
        "without a word - and he looked at you the way one looks at a "
        "witness.",
        "Le commandant zirax a pris le manifeste et le déserteur. Il a payé "
        "sans un mot — et il vous a regardé comme on regarde un témoin."),
    _D + "2BOpenOpt1": ("Close the file.", "Classer le dossier."),
    _D + "3CallOut": (
        "A collapsed seam under a border. Two crews, two stories, no "
        "official survivor. There is a shift boss who will talk if you get "
        "him out alive. GIN wants the survey - not the official truth.",
        "Un filon effondré sous une frontière. Deux équipes, deux versions, "
        "aucun survivant officiel. Il reste un chef d'équipe qui parlera si "
        "vous le sortez vivant. Le GIN veut la coupe — pas la vérité "
        "officielle."),
    _D + "3CallOpt1": ("I am going.", "J'y vais."),
    _D + "3ChoiceOut": (
        "The survey is clean: the seam dives under Zirax ground, not the "
        "neighbour's. The shift boss is waiting for your call. Publish for the "
        "strongest, or archive it with us.",
        "La coupe est nette : le filon plonge sous le sol zirax, pas sous "
        "celui du voisin. Le chef d'équipe attend votre décision. Publier pour "
        "le plus fort, ou archiver chez nous."),
    _D + "3ChoiceOpt1": ("Publish for the strongest.",
                         "Publier pour le plus fort."),
    _D + "3ChoiceOpt2": ("Archive it at GIN.", "Archiver au GIN."),
    _D + "3AOpenOut": (
        "The report went to the strongest claimant. The neighbour lost a "
        "seam and will never know why. The shift boss vanished before dawn.",
        "Le rapport est parti chez le plus fort. Le voisin a perdu un filon "
        "et ne saura jamais pourquoi. Le chef d'équipe a disparu avant "
        "l'aube."),
    _D + "3AOpenOpt1": ("Close the file.", "Classer le dossier."),
    _D + "3BOpenOut": (
        "GIN archived everything. Nobody will touch the seam as long as "
        "someone, somewhere, can read the survey. The shift boss has a bed "
        "and a name.",
        "Le GIN a tout archivé. Personne ne touchera au filon tant que "
        "quelqu'un, quelque part, pourra relire la coupe. Le chef d'équipe a "
        "un lit et un nom."),
    _D + "3BOpt1": ("Close the file.", "Classer le dossier."),
    _D + "4CallOut": (
        "Because of your article the Zirax have decided old Tarn's shaft is "
        "an intelligence post. They are coming to level it and the foremen "
        "are still inside. Hold until morning.",
        "À cause de votre article, les Zirax ont décidé que le puits du vieux "
        "Tarn était un poste de renseignement. Ils viennent le raser et les "
        "foreurs sont encore dedans. Tenez jusqu'au matin."),
    _D + "4CallOpt1": ("I will hold.", "Je tiens."),
    _D + "4HoldOut": (
        "Dawn on a ploughed pit head that is still standing. Eleven foremen, "
        "no losses. GIN has a story, and you have a debt with the "
        "independents.",
        "L'aube sur un carreau labouré qui tient encore debout. Onze foreurs, "
        "aucune perte. Le GIN a une histoire, et vous avez une dette chez les "
        "indépendants."),
    _D + "4HoldOpt1": ("Done.", "Terminé."),
    _D + "5CallOut": (
        "A colonist convoy was destroyed inside Zirax ground. Three stories, "
        "no proof. The recorder is still in the wreck, and the officer who "
        "gave the order is on site.",
        "Un convoi de colons a été détruit en zone zirax. Trois versions, "
        "aucune preuve. L'enregistreur est encore dans l'épave, et l'officier "
        "qui a donné l'ordre est sur place."),
    _D + "5CallOpt1": ("I am going.", "J'y vais."),
    _D + "5ChoiceOut": (
        "The recorder leaves no room for doubt: the order came from the "
        "officer. Publish it and it is open war with the Zirax. Bury it and "
        "it is a cheque and a silence.",
        "L'enregistreur ne laisse aucune place au doute : l'ordre vient de "
        "l'officier. Publier, c'est la guerre ouverte avec les Zirax. "
        "Enterrer, c'est un chèque et un silence."),
    _D + "5ChoiceOpt1": ("Publish it.", "Publier."),
    _D + "5ChoiceOpt2": ("Bury it.", "Enterrer."),
    _D + "5AOpenOut": (
        "The article went round three systems. The convoy has names now. The "
        "Colonists owe you; the Zirax put you on a list.",
        "L'article a fait le tour de trois systèmes. Le convoi a des noms, "
        "désormais. Les Colons vous doivent une dette ; les Zirax vous ont "
        "mis sur une liste."),
    _D + "5AOpenOpt1": ("Close the file.", "Classer le dossier."),
    _D + "5BOpenOut": (
        "The cheque arrived before nightfall. On the GIN route sheet there is "
        "one blank line left at the date of the massacre. Nobody will ever "
        "read the recorder.",
        "Le chèque est arrivé avant la nuit. Sur le carnet de route du GIN, "
        "il reste une ligne blanche à la date du massacre. Personne ne lira "
        "jamais l'enregistreur."),
    _D + "5BOpenOpt1": ("Close the file.", "Classer le dossier."),
    _D + "6CallOut": (
        "The dossier is complete. It can stop the war, if nobody jams it. The "
        "Zirax relay covering the sector is still running. Kill it, and GIN "
        "broadcasts. After that the decision is yours.",
        "Le dossier est complet. Il peut arrêter la guerre, si personne ne le "
        "brouille. Le relais zirax qui couvre le secteur tourne encore. "
        "Éteignez-le, et le GIN diffuse. Après, la décision vous revient."),
    _D + "6CallOpt1": ("I am going.", "J'y vais."),
    _D + "6ChoiceOut": (
        "The relay is dead and the dossier is on the antenna. Publish it and "
        "you get an armed ceasefire and your name everywhere. Sell it and you "
        "get a hundred and fifty thousand credits and one more desert.",
        "Le relais est mort et le dossier est sur l'antenne. Publier, c'est "
        "un cessez-le-feu armé et votre nom partout. Vendre, c'est cent "
        "cinquante mille crédits et un désert de plus."),
    _D + "6ChoiceOpt1": ("Publish it.", "Publier."),
    _D + "6ChoiceOpt2": ("Sell it.", "Vendre."),
    _D + "6AOpenOut": (
        "The dossier went out at dawn. Three factions signed a thirty-day "
        "truce - long enough to bury the dead. GIN keeps a desk for you; the "
        "front keeps a line.",
        "Le dossier est passé à l'antenne à l'aube. Trois factions ont signé "
        "une trêve de trente jours — assez pour enterrer les morts. Le GIN "
        "vous garde un bureau ; le front, une ligne."),
    _D + "6AOpenOpt1": ("Done.", "Terminé."),
    _D + "6BOpenOut": (
        "The money was on your account before noon. The dossier never "
        "existed. The war goes on, and nobody will know what was on the "
        "antenna.",
        "L'argent était sur votre compte avant midi. Le dossier n'a jamais "
        "existé. La guerre continue, et personne ne saura ce qu'il y avait "
        "sur l'antenne."),
    _D + "6BOpt1": ("Done.", "Terminé."),
}


def _dialogue_block(d: Dict) -> str:
    out = ["{ +Dialogue Name: " + d["name"],
           "  NPCName: " + d["speaker"],
           "  Output: " + d["text"]]
    for i, o in enumerate(d.get("options") or (), 1):
        out.append("  Option_%d: %s" % (i, o["label"]))
        if o.get("if"):
            out.append('  OptionIf_%d: "%s"' % (i, o["if"]))
        out.append("  OptionNext_%d: %s" % (i, o.get("next", "End")))
        if o.get("execute"):
            out.append('  OptionExecute_%d: "%s"' % (i, o["execute"]))
    return "\n".join(out) + "\n}\n"


def _strip_dialogues(texte: str) -> Tuple[str, int]:
    """Retire nos blocs `FL*` de Dialogues.ecf (idempotent)."""
    n = 0
    while True:
        m = re.search(r"(?m)^\{ \+Dialogue Name: FL\w+[ \t]*$.*?^\}[ \t]*\n?",
                      texte, re.S)
        if m is None:
            return texte, n
        texte = (texte[:m.start()] + texte[m.end():]).replace("\n\n\n", "\n\n")
        n += 1


def _dialogue_rows() -> List[Tuple[str, str, str]]:
    return [(cle, en, fr) for cle, (en, fr) in DIALOGUE_TEXTS.items()]


def pass_frontline_dialogues(scenario: Path, apply: bool = False,
                             store=None) -> dict:
    """Insere (ou retire) les dialogues de l'arc dans Dialogues.ecf/.csv."""
    rep = {"id": "frontline_dialogues", "edits": 0, "files": 0, "details": []}
    ecf = Path(scenario) / DIALOGUES_ECF
    csv_path = Path(scenario) / DIALOGUES_CSV
    if not ecf.is_file() or not csv_path.is_file():
        rep["details"].append("Dialogues.ecf/.csv absents")
        return rep
    texte, eol = read_text_raw(ecf)
    csv_texte, csv_eol = read_text_raw(csv_path)
    if not FRONTLINE_ARC or not DIALOGUES:
        nouveau, n_ecf = _strip_dialogues(texte)
        lignes = [l for l in csv_texte.split("\n") if not l.startswith(_D)]
        n_csv = len(csv_texte.split("\n")) - len(lignes)
        if not (n_ecf or n_csv):
            rep["details"].append("arc desactive : rien a retirer")
            return rep
        if apply:
            if store:
                store.snapshot(ecf)
                store.snapshot(csv_path)
            write_text_raw(ecf, nouveau, eol)
            write_text_raw(csv_path, "\n".join(lignes), csv_eol)
            rep["files"] = 2
        rep["edits"] = n_ecf + n_csv
        rep["details"].append("arc desactive : %d bloc(s), %d ligne(s) retires"
                              % (n_ecf, n_csv))
        return rep
    # remplacement : on retire nos blocs puis on les reinsere (mise a jour
    # automatique quand DIALOGUES change), ce qui evite tout doublon.
    base, _ = _strip_dialogues(texte)
    ajout = "\n".join(_dialogue_block(d) for d in DIALOGUES)
    nouveau = base.rstrip("\n") + "\n\n" + ajout
    deja = {ligne.split(",", 1)[0] for ligne in csv_texte.split("\n") if ligne}
    manquantes = [(c, en, fr) for c, en, fr in _dialogue_rows()
                  if c not in deja]
    n_ecf = 1 if nouveau != texte else 0
    if not (n_ecf or manquantes):
        return rep
    if apply:
        if store:
            store.snapshot(ecf)
            store.snapshot(csv_path)
        if n_ecf:
            write_text_raw(ecf, nouveau, eol)
            rep["files"] += 1
        if manquantes:
            final = csv_texte.rstrip("\n") + "\n"
            final += "\n".join(_csv_ligne(c, en, fr)
                               for c, en, fr in manquantes) + "\n"
            write_text_raw(csv_path, final, csv_eol)
            rep["files"] += 1
    rep["edits"] = n_ecf + len(manquantes)
    rep["details"].append("dialogues %d bloc(s), lignes CSV %d"
                          % (len(DIALOGUES), len(manquantes)))
    return rep


def pass_frontline_arc(scenario: Path, apply: bool = False, store=None) -> dict:
    """Insere / met a jour les chapitres de « La Ligne de Front » ; les retire
    quand l'arc est desactive. Idempotent : 2e passage = 0 edition."""
    rep = {"id": "frontline_arc", "edits": 0, "files": 0, "details": []}
    yaml_path = Path(scenario) / PDA_YAML
    csv_path = Path(scenario) / PDA_CSV
    if not yaml_path.is_file() or not csv_path.is_file():
        rep["details"].append("PDA.yaml ou PDA.csv absent")
        return rep
    texte, eol = read_text_raw(yaml_path)
    csv_texte, csv_eol = read_text_raw(csv_path)
    if not FRONTLINE_ARC or not MISSIONS:
        nouveau, n_yaml = _strip_chapters(texte, PREFIX)
        lignes = [l for l in csv_texte.split("\n")
                  if not l.startswith(PREFIX)]
        n_csv = len(csv_texte.split("\n")) - len(lignes)
        if not (n_yaml or n_csv):
            rep["details"].append("arc desactive : rien a retirer")
            return rep
        if apply:
            if store:
                store.snapshot(yaml_path)
                store.snapshot(csv_path)
            write_text_raw(yaml_path, nouveau, eol)
            write_text_raw(csv_path, "\n".join(lignes), csv_eol)
            rep["files"] = 2
        rep["edits"] = n_yaml + n_csv
        rep["details"].append("arc desactive : %d chapitre(s), %d ligne(s) CSV "
                              "retires" % (n_yaml, n_csv))
        return rep
    manque = _ancres_manquantes(scenario)
    if manque:
        rep["details"].append(
            "ancrages absents des playfields : " + ", ".join(manque)
            + " — chapitres non ecrits (NearPoi ne pourrait pas se declencher)")
        return rep
    nouveau, n_yaml = texte, 0
    for ms in MISSIONS:
        nouveau, k = _ensure_chapter(nouveau, ms)
        n_yaml += k
    if n_yaml and not _yaml_parse_ok(nouveau):
        rep["details"].append("YAML invalide apres ajout : abandon")
        return rep
    deja = {ligne.split(",", 1)[0] for ligne in csv_texte.split("\n") if ligne}
    manquantes = [(c, en, fr) for ms in MISSIONS for c, en, fr in _rows(ms)
                  if c not in deja]
    if not (n_yaml or manquantes):
        return rep
    if apply:
        if store:
            store.snapshot(yaml_path)
            store.snapshot(csv_path)
        if n_yaml:
            write_text_raw(yaml_path, nouveau, eol)
            rep["files"] += 1
        if manquantes:
            final = csv_texte.rstrip("\n") + "\n"
            final += "\n".join(_csv_ligne(c, en, fr)
                               for c, en, fr in manquantes) + "\n"
            write_text_raw(csv_path, final, csv_eol)
            rep["files"] += 1
    rep["edits"] = n_yaml + len(manquantes)
    rep["details"].append("chapitres %d, lignes CSV %d"
                          % (n_yaml, len(manquantes)))
    return rep
