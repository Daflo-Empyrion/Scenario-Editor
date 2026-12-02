# -*- coding: utf-8 -*-
"""PHASES 5, 6 et 7 du plan de retention -- donjons, evenements rares et
offensive finale (PDA du scenario).

Ce que le joueur voit -- trois groupes PDA, tous actives a la main :
  - « Donjons — expeditions » (phase 5) : trois expeditions sur un POI
    existant : aller sur place, atteindre le site, puis des VAGUES (spawn a
    l'activation de la tache, check SubjectKilled) et un gardien ; butin :
    1 epique + 1 arme T2 (+ ressources rares pour la forteresse). Reprenable
    une fois par semaine (Delay 10080).
  - « Evenements rares » (phase 6) : quatre alertes radio : se rendre sur
    place et repousser les gardes (SpawnDrone), butin de ressources rares ou
    de materiel Frontier. Reprenable apres 24 h a 3 jours de jeu.
  - « Offensive finale » (phase 7) : trois capitales ennemies a prendre
    (guide -> noyau -> contre-offensive), DEBLOQUEES L'UNE APRES L'AUTRE
    (`RewardedChapters`, sans auto-demarrage : activation manuelle), puis le
    chapitre final « Protocole Phenix : le Moteur » et sa recompense.

shortcut: pas d'instance moteur (bloc Instance + portail dans un prefab
  binaire, non verifiable hors jeu) -- les donjons sont des expeditions
  scenarisees sur POI existant ; passer a l'instance quand un prefab-portail
  pourra etre teste en jeu.
shortcut: les evenements ne font pas apparaitre/disparaitre de contenu dans
  le monde (aucune op PDA ne pose un POI) -- ce sont des alertes rares et
  repetables ; la rarete vient du delai de reprise.

Faits moteur (corpus vanilla + limites_moteur.md) :
  - `SpawnEnemy: <n>;<classe>;<distance m>;<faction>` : soldat au sol pres du
    joueur, dans `OnActivatePlayfieldOps` (9 usages vanille, toujours avec un
    SubjectKilled sur les memes classes) ;
  - `RewardedChapters` (niveau chapitre) debloque un chapitre WhenRewarded :
    213 usages vanille, dont 2 seulement avec auto-demarrage ;
  - toute op doit etre COTEE (`- 'Op: ...'`), sinon le jeu rejette tout le
    PDA (controle : scan_pda_ops_unquoted).

Usage :
    python tools/_frontier_endgame.py                 # apercu (dry-run)
    python tools/_frontier_endgame.py --apply         # ecrit dev + verifie
    python tools/_frontier_endgame.py --apply --force # remplace (iteration)
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import _frontier_front as ff  # noqa: E402

from core.csv_handler import parse_csv_text, render_csv  # noqa: E402
from core.yamllite.parser import parse_yaml_text  # noqa: E402

GROUPE_DONJON = "pda_FrontDonjon_Groupe"
GROUPE_EVENT = "pda_FrontEvent_Groupe"
GROUPE_FIN = "pda_FrontFin_Groupe"
PREFIXES = ("pda_FrontDonjon_", "pda_FrontEvent_", "pda_FrontFin_",
            "pda_FrontSol_")

# Le 4e champ de SpawnEnemy impose la FACTION ; la classe ne donne que
# l'allure et l'arme (EClassConfig.ecf).
ALIENS = ("ZiraxMinigun", "ZiraxShotgun", "ZiraxLaser", "ZiraxRocket")
HUMAINS = ("SoldierHumanMaleAssaultRifle", "SoldierHumanMaleShotgun",
           "SoldierHumanMale2AssaultRifle")
CYBORGS = ("AssaultCyborg", "AssaultCyborgSentinel")
MECA = "Mechanoid"
DRONE = ff.DRONE                      # classe prouvee en jeu (front, 29/11)
DIST_VAGUE = 45                       # metres
HEBDO = 10080                         # minutes de jeu = 7 jours

# Vague = (faction, classes, kills) : on spawn le DOUBLE de ce qu'il faut
# abattre (des tiers peuvent en tuer une partie, vecu 29/11 sur le front).
# id | playfield affiche (Sectors.yaml) + son dossier | groupe POI du site
DONJONS = (
    {"id": "Relais", "titre": ("The Cut Relay", "Le Relais coupé"),
     "niveau": ("medium", "moyen"), "pf": "Nomad Moon",
     "dossier": "MoonIce2", "site": "ProgenitorArray",
     "site_nom": ("the Progenitor relay array", "le réseau-relais des Progéniteurs"),
     "butin": ("1 epic rifle + 1 T2 assault rifle and its ammo",
               "1 fusil épique + 1 fusil d'assaut T2 et ses munitions"),
     "pitch": ("A Progenitor relay has been cut. Rados picked the site clean, "
               "then Warlord moved in. Clear both, put the guardian down.",
               "Un relais des Progéniteurs a été coupé. Rados a pillé le site, "
               "puis Warlord s'y est installé. Dégage les deux, abats le gardien."),
     "vagues": (
         ("Rados", ALIENS, 4, ("the Rados salvage team", "l'équipe de récupération Rados")),
         ("Warlord", ("AssaultCyborgDamaged",), 4, ("the Warlord cyborgs", "les cyborgs Warlord"))),
     "boss": ("Warlord", (MECA,), 1, ("the mechanoid guardian", "le gardien mécanoïde")),
     "loot": (("PulseRifleEpic", 1), ("AssaultRifleT2", 1), ("15mmBulletT2", 200)),
     "credits": 2500, "rep": 150},
    {"id": "Convoi", "titre": ("The Downed Convoy", "Le Convoi abattu"),
     "niveau": ("medium", "moyen"), "pf": "Sunrise",
     "dossier": "GS_ConflictArid_Planet1", "site": "CrashedShip",
     "site_nom": ("the crashed freighter", "le cargo abattu"),
     "butin": ("rare ingots: zascosium, erestrum, gold",
               "lingots rares : zascosium, erestrum, or"),
     "pitch": ("A convoy went down in the snow with three containers aboard. "
               "Pirates got there first: hold the wreck, container by container.",
               "Un convoi s'est crashé dans la neige avec trois conteneurs à "
               "bord. Les pirates sont arrivés les premiers : tiens l'épave, "
               "conteneur par conteneur."),
     "vagues": tuple(("Pirates", HUMAINS, 4 + i,
                      (f"container {i + 1} of 3", f"conteneur {i + 1} sur 3"))
                     for i in range(3)),
     # Audit 01/12 : seul donjon sans gardien, et le plus riche en or
     # vendable -> vagues relevees (4/5/6) et un gardien.
     "boss": ("Warlord", (MECA,), 1,
              ("the wreck guardian", "le gardien de l'épave")),
     "loot": (("ZascosiumIngot", 40), ("ErestrumIngot", 40), ("GoldIngot", 40)),
     "credits": 3000, "rep": 150},
    {"id": "Forteresse", "titre": ("The Border Fortress", "La Forteresse frontalière"),
     "niveau": ("hard", "difficile"), "pf": "Mote",
     "dossier": "GS_ConflictArid_Planet2", "site": "KrielMain",
     "site_nom": ("the Kriel fortress", "la forteresse Kriel"),
     "butin": ("1 epic plasma cannon + rare ingots (guaranteed)",
               "1 canon à plasma épique + lingots rares (garantis)"),
     "pitch": ("The Kriel fortress on Mote holds floor after floor of troops "
               "-- and its own war machine.",
               "La forteresse Kriel de Mote aligne étage après étage de "
               "troupes -- et sa propre machine de guerre."),
     "vagues": (
         ("Kriel", HUMAINS, 6, ("the Kriel first floor", "le premier étage Kriel")),
         ("Zirax", ALIENS, 6, ("the Zirax garrison", "la garnison Zirax"))),
     "boss": ("Kriel", CYBORGS + (MECA,), 2, ("the fortress war machine",
                                              "la machine de guerre de la forteresse")),
     "loot": (("ScifiCannonEpic", 1), ("SciFiCannonPlasmaCharge", 100),
              ("SathiumIngot", 60), ("NeodymiumIngot", 60), ("AluminiumCoil", 30)),
     "credits": 6000, "rep": 300},
)

# id | playfield + dossier | groupe POI (None : la vague vient au joueur des
# l'arrivee) | delai de reprise, minutes de jeu
EVENEMENTS = (
    {"id": "Comete", "titre": ("Mineral Comet", "Comète minérale"),
     "pf": "Mote Orbit", "dossier": "NitrogenIce_Orbit", "site": None,
     "delai": 2880,
     "pitch": ("A comet is crossing Mote Orbit, trailed by sathium and "
               "neodymium debris. Zirax drones guard the fragments.",
               "Une comète traverse l'orbite de Mote, traînant des débris de "
               "sathium et de néodyme. Des drones Zirax gardent les fragments."),
     "radio": ("Radio GIN -- comet K-7 entering Mote Orbit. Zirax drones on "
               "the debris field.",
               "Radio GIN -- la comète K-7 entre dans l'orbite de Mote. Drones "
               "Zirax sur le champ de débris."),
     "vagues": (("Zirax", (DRONE, "DroneSmallFast01Rocket"), 3),),
     "loot": (("SathiumOre", 60), ("NeodymiumOre", 60), ("PentaxidCrystal", 30)),
     "credits": 1500, "rep": 100},
    {"id": "Cargo", "titre": ("Rare Trader Cargo", "Cargo marchand rare"),
     "pf": "Contact Alpha Orbit", "dossier": "GS_ConflictArid_Orbit", "site": None,
     "delai": 1440,
     "pitch": ("A trader cargo is braking into Contact Alpha Orbit, hold full "
               "of Frontier gear. Pirates are already on it.",
               "Un cargo marchand se freine dans l'orbite de Contact Alpha, "
               "cales pleines de matériel Frontier. Les pirates sont déjà dessus."),
     "radio": ("Radio GIN -- trader cargo under pirate attack, Contact Alpha "
               "Orbit. Cargo intact, for now.",
               "Radio GIN -- cargo marchand attaqué par des pirates, orbite de "
               "Contact Alpha. Cargaison intacte, pour l'instant."),
     "vagues": (("Pirates", (DRONE,), 3),),
     "loot": (("FrontierCombatArmorMedium", 1), ("15mmBulletT2", 300),
              ("MechanicalComponents", 10)),
     "credits": 1200, "rep": 80},
    {"id": "Mega", "titre": ("Mega-Offensive", "Méga-offensive"),
     "pf": "New Terra", "dossier": "HomeworldUCH", "site": None,
     "delai": 4320,
     "pitch": ("An allied capital is under attack. Zirax and Pirates strike "
               "New Terra together: hold the line.",
               "Une capitale alliée est attaquée. Zirax et les Pirates "
               "frappent New Terra ensemble : tiens la ligne."),
     "radio": ("Radio GIN -- MEGA-OFFENSIVE on New Terra. Zirax and Pirate "
               "columns converging on your position.",
               "Radio GIN -- MÉGA-OFFENSIVE sur New Terra. Colonnes Zirax et "
               "Pirates convergent vers votre position."),
     "vagues": (("Zirax", (DRONE, "DroneSmallFast01Rocket"), 4),
                ("Pirates", (DRONE,), 4)),
     "loot": (("ArmorHeavyEpic", 1), ("HighTemperatureComponentsT1", 15)),
     "credits": 5000, "rep": 350},
    {"id": "Naufrage", "titre": ("Signalled Wreck", "Naufrage signalé"),
     "pf": "Nomad Moon", "dossier": "MoonIce2", "site": "CrashedShipLargeSnow",
     "site_nom": ("the signalled wreck", "le naufrage signalé"),
     "delai": 2880,
     "pitch": ("A rich wreck has been signalled on Nomad Moon -- gold, "
               "relics, high-grade parts. Rados drones circle the debris.",
               "Un naufrage riche a été signalé sur Nomad Moon -- or, "
               "reliques, composants haute température. Des drones Rados "
               "côtoient les débris."),
     "radio": ("Radio GIN -- rich wreck located on Nomad Moon. Rados drones "
               "on site. Move fast.",
               "Radio GIN -- naufrage riche localisé sur Nomad Moon. Drones "
               "Rados sur place. Fais vite."),
     "vagues": (("Rados", (DRONE,), 3),),
     "loot": (("GoldIngot", 30), ("AncientRelics", 10),
              ("HighTemperatureComponentsT1", 10)),
     "credits": 2000, "rep": 120},
)

# id | playfield + dossier | groupe POI de la capitale | detenteur
CAPITALES = (
    {"id": "Mivoi", "pf": "Mivoi", "dossier": "HomeworldLegacy",
     # LegacyFloatingT2 = BAF_LegacyArtifactT2 : noyau `CoreNPC` destructible
     # et AUCUN bouclier (verifie sur le prefab). L'Infecteur (LegacyInfector)
     # est ecarte : noyau `CoreNPCAdmin` invulnerable ET bouclier de 50 000 PV
     # qui recharge a 150/s -- infaisable a pied (vecu 29/11, deux retours).
     "site": "LegacyFloatingT2", "tenu": "TheLegacy",
     # Audit 01/12 : capitales progressives (4k/6k/9k ; contre 8/12/16).
     "credits": 4000, "contre": 2,
     "titre": ("Mivoi: the Legacy Archive", "Mivoi : l'Archive de l'Héritage"),
     "site_nom": ("the Legacy Archive", "l'Archive de l'Héritage"),
     "enjeu": ("the Legacy machine that corrupts worlds",
               "la machine de l'Héritage qui corrompt les mondes"),
     "types": ("Core", "CoreNPC"),
     "cible_t": ("Crack the Legacy Archive", "Briser l'Archive de l'Héritage"),
     "cible_a": ("Destroy the core of the Legacy Archive",
                 "Détruire le noyau de l'Archive de l'Héritage"),
     "cible_d": ("No shield, no invulnerable core: the Archive is a normal "
                 "Legacy site, four guardian turrets and one core. Break in "
                 "and blow it. They will not take it well -- be ready to hold "
                 "what you take.",
                 "Pas de bouclier, pas de noyau invulnérable : l'Archive est "
                 "un site de l'Héritage ordinaire, quatre tourelles de garde "
                 "et un noyau. Franchis les murs et fais-le sauter. Ils ne "
                 "l'entendront pas de cette oreille -- sois prêt à tenir ce "
                 "que tu prends.")},
    {"id": "Botarokk", "pf": "Botarokk", "dossier": "HomeworldPirates",
     "site": "PiratesMain", "tenu": "Pirates",
     "credits": 6000, "contre": 3,
     "titre": ("Botarokk: the Pirates' den", "Botarokk : le repaire des Pirates"),
     "site_nom": ("the Pirates' main base", "la base principale des Pirates"),
     "enjeu": ("the nest every raid on the frontier sets out from",
               "le nid d'où partent tous les raids de la frontière"),
     "types": ("Core", "CoreNPC"),
     "cible_t": ("Take the Pirates' den", "Prendre le repaire des Pirates"),
     "cible_a": ("Destroy the core of the Pirates' main base",
                 "Détruire le noyau de la base principale des Pirates"),
     "cible_d": ("No shield, no tricks: break in and blow the core. They will "
                 "not take it well -- be ready to hold what you take.",
                 "Pas de bouclier, pas de ruse : franchis les murs et fais "
                 "sauter le noyau. Ils ne l'entendront pas de cette oreille "
                 "-- sois prêt à tenir ce que tu prends.")},
    {"id": "Zeyhines", "pf": "Zeyhines", "dossier": "HomeworldZirax",
     # Cible : `SerduMain`, dont les tours auxiliaires `SerduDefense`
     # ("Apostate Defense", noyau `CoreNPC`, sans bouclier) sont REELLEMENT
     # posees (save du 30/11 : 3 tours). `ZiraxDefense` est ecarte : POI
     # auxiliaire qu'AUCUN POI ne liste dans `AuxiliaryPOIs` -> jamais pose,
     # aucune graine ne le fera apparaitre (vecu 30/11, pas de marqueur).
     # Le Palais et le Conseil sont ecartes : `CoreNPCAdmin` + bouclier qui
     # recharge, infaisable a pied.
     "site": "SerduMain", "tenu": "Serdu",
     "credits": 9000, "contre": 4,
     "titre": ("Zeyhines: the Serdu guard", "Zeyhines : la garde serdu"),
     "site_nom": ("the Serdu guard towers", "les tours de la garde serdu"),
     "enjeu": ("the seat of the empire that wants the galaxy",
               "le trône de l'empire qui veut la galaxie"),
     "types": ("Core", "CoreNPC"),
     "cible_t": ("Break the Serdu guard", "Briser la garde serdu"),
     "cible_a": ("Destroy the core of the Serdu defence towers",
                 "Détruire le noyau des tours de défense serdu"),
     "cible_d": ("The Palace itself is a fortress no fleet has cracked. But "
                 "the Serdu -- its temple guard -- ring it with ordinary "
                 "defence towers: turrets and one core each. Take them down "
                 "and the Palace loses its eyes. They will come for you.",
                 "Le Palais lui-même est une forteresse qu'aucune flotte n'a "
                 "brisée. Mais les Serdu -- sa garde templière -- l'encerclent "
                 "de tours de défense ordinaires : des tourelles et un noyau "
                 "chacune. Abats-les et le Palais perd ses yeux. Ils viendront "
                 "te chercher.")},
)
FINALE = {"id": "Retour",
          "titre": ("Protocol Phoenix: the Engine", "Protocole Phénix : le Moteur"),
          # Phase 9 : le Moteur warp Frontier (bloc du scenario). Le portail
          # est retire du loot : il exige un appareil+structure d'arrivee dans
          # le playfield cible (« aucune destination » sinon), donc il ne peut
          # pas ouvrir un systeme neuf -- le Sol s'atteint au warp (30/11).
          "loot": (("Frontier_Moteur_Warp", 1), ("ArmorHeavyEpic", 1)),
          "credits": 10000, "rep": 500}
CONTRE = 4            # drones a abattre apres une prise (meme regle que le front)
# ... et on en spawn 4x plus : des vaisseaux TIERS descendent les drones et la
# tache ne compte que les kills du joueur (2 retours en jeu, 29 et 30/11).
CONTRE_MULT = 4
# Noyaux invulnerables (BlocksConfig : IsDestructible: false). Un objectif de
# chapitre qui ne vise QUE ceux-la ne peut JAMAIS se valider en jeu, sans un
# mot au log : vecu 29/11 sur l'Infecteur de Mivoi (noyau admin, bouclier de
# 50 000 PV -- le joueur a passe une heure dessus pour rien).
NOYAUX_ADMIN = {"CoreNPCAdmin", "CorePlayerAdmin"}

# ---------------------------------------------------------------------------
# PHASE 9, etape 5 : l'arc « Reconstruction de la Terre » (5 chapitres).
# La finale donne le Moteur et le Portail ; l'arc se joue dans le systeme Sol
# cache, ou il n'y a AUCUN POI : les preuves sont les playfields, un bloc pose
# (module de propriete) et des livraisons (idiome du contrat de Livraison).
COEUR = "CoeurPhenix"
CLE_SOL = ["pda_FrontSol_Etablir", "pda_FrontSol_Recolter",
           "pda_FrontSol_Purifier", "pda_FrontSol_Ramener",
           "pda_FrontSol_Epilogue"]
SOL_PFS = (("Sol-Lune", "Sol_Lune"), ("Sol-Hub", "Sol_Hub"),
           ("Sol-Terre", "Sol_Terre"))
APPORT = (("IronIngot", 200), ("SiliconIngot", 200), ("PentaxidCrystal", 50))


def cle_donjon(d: dict) -> str:
    return "pda_FrontDonjon_" + d["id"]


def cle_event(ev: dict) -> str:
    return "pda_FrontEvent_" + ev["id"]


def cle_capitale(cap: dict) -> str:
    return "pda_FrontFin_" + cap["id"]


CLE_FINALE = "pda_FrontFin_" + FINALE["id"]


def _vagues_de(d: dict) -> list:
    """Vagues + gardien d'un donjon : [(faction, classes, kills, (EN, FR))]."""
    out = list(d["vagues"])
    return out + [d["boss"]] if d["boss"] is not None else out


def _spawn(faction, classes, kills, op="SpawnEnemy", mult=2) -> list:
    """Lignes de spawn d'une vague : `mult` fois les kills, une ligne par
    classe. `mult=2` par defaut ; la contre-offensive d'une capitale passe a
    4 (16 drones pour 4 a abattre) : des vaisseaux TIERS les descendent et la
    tache ne compte que les kills du joueur (vecu 29/11, 30/11)."""
    n = -(-(mult * kills) // len(classes))
    if op == "SpawnDrone":
        return [f"SpawnDrone: {n}; {c}; NearPlayer; dummy; {faction};false;false"
                for c in classes]
    return [f"SpawnEnemy: {n}; {c}; {DIST_VAGUE}; {faction}" for c in classes]


def _tache_vague(e, cle, vagues, op="SpawnEnemy", start=None):
    """La vague : spawn a l'ACTIVATION de la tache, fin quand le total des
    kills de toutes les factions est atteint (coche manuelle de secours)."""
    classes, lignes, total = [], [], 0
    for faction, cs, n in vagues:
        classes += [c for c in cs if c not in classes]
        lignes += _spawn(faction, cs, n, op)
        total += n
    return ff._tache(e, cle + "_T", [ff._action(
        e, cle + "_A", cle + "_D", "SubjectKilled", [("Names", classes)],
        total, "norm;20|" + cle + "_OK")],
        start=start, ops=("OnActivatePlayfieldOps", lignes))


def _recompenses(e, loot, credits, rep):
    """Butin (items) + credits (MoneyCard, 1 carte = 1 credit) + reputation UCH."""
    rew = e("Rewards", "", "    ")
    for nom, n in list(loot) + [("MoneyCard", credits)]:
        item = e("Item", nom, "      ", seq=True)
        item.children.append(e("Count", str(n), "        "))
        rew.children.append(item)
    rang = e("Type", "Reputation", "      ", seq=True)
    rang.children.append(ff._liste(e, "Faction", ["UCH"], "        "))
    rang.children.append(e("Count", str(rep), "        "))
    rew.children.append(rang)
    return rew


def _chapitre(e, cle, groupe, restriction="Always", suivant=None):
    """En-tete commun. `suivant` = chapitre debloque a la recompense (chaine
    sans auto-demarrage : il apparait, le joueur l'active quand il veut)."""
    c = e("ChapterTitle", cle, "  ", seq=True)
    c.children += [e("Category", "SoloMission", "    "),
                   e("NoSkip", "false", "    "),
                   e("Activatable", restriction, "    "),
                   e("Visibility", restriction, "    "),
                   e("PlayerLevel", "1", "    "),
                   e("Group", groupe, "    "),
                   e("Description", cle + "_D", "    ")]
    if suivant:
        c.children.append(ff._liste(e, "RewardedChapters", [suivant], "    "))
    return c


def _finir(c, e, cle, loot, credits, rep, delai=None):
    c.children.append(_recompenses(e, loot, credits, rep))
    if delai:
        repeat = e("RepeatConditions", "", "    ")
        repeat.children += [e("NumRepeats", "999", "      "),
                            e("Delay", str(delai), "      "),
                            e("DelayAdd", "0", "      "),
                            e("NoReminder", "'true'", "      ")]
        c.children.append(repeat)
    c.children.append(e("CompletedMessage", "norm;30|" + cle + "_OK", "    "))
    return c


def _tache_voyage(e, cle, pf):
    """T0 : le voyage, seul check sans ambiguite de playfield (front, 29/11)."""
    return ff._tache(e, cle + "_T0", [ff._action(
        e, cle + "_A0", cle + "_D0", "PlayfieldEntered", [("Names", [pf])], 1,
        "norm;20|" + cle + "_OK0")])


def _tache_site(e, cle, poi):
    return ff._tache(e, cle + "_T1", [ff._action(
        e, cle + "_A1", cle + "_D1", "NearPoi",
        [("Names", [poi]), ("GuidingDistance", str(ff.GUIDE_KM)),
         ("TriggerDistance", "400")], 1, "norm;20|" + cle + "_OK1")])


def build_donjon(d: dict, e):
    """Expedition donjon : voyage -> site -> vagues -> gardien."""
    cle = cle_donjon(d)
    c = _chapitre(e, cle, GROUPE_DONJON)
    taches = e("Tasks", "", "    ")
    taches.children.append(_tache_voyage(e, cle, d["pf"]))
    taches.children.append(_tache_site(e, cle, d["site"]))
    for i, (faction, cs, n, _lab) in enumerate(_vagues_de(d), 1):
        taches.children.append(_tache_vague(e, cle + f"_V{i}", [(faction, cs, n)]))
    c.children.append(taches)
    return _finir(c, e, cle, d["loot"], d["credits"], d["rep"], HEBDO)


def build_evenement(ev: dict, e):
    """Alerte radio rare : voyage -> (site) -> vague de drones -> butin."""
    cle = cle_event(ev)
    c = _chapitre(e, cle, GROUPE_EVENT)
    taches = e("Tasks", "", "    ")
    taches.children.append(_tache_voyage(e, cle, ev["pf"]))
    if ev["site"]:
        taches.children.append(_tache_site(e, cle, ev["site"]))
    taches.children.append(_tache_vague(e, cle + "_V", ev["vagues"],
                                         op="SpawnDrone", start="high;15|" + cle + "_R"))
    c.children.append(taches)
    return _finir(c, e, cle, ev["loot"], ev["credits"], ev["rep"], ev["delai"])


def build_capitale(cap: dict, suivant: str, rang: str, e):
    """Une capitale : voyage -> guide -> cible destructible -> contre-offensive.
    La cible vient de `cap["types"]` : deux des trois capitales ont un noyau
    `CoreNPCAdmin` (invulnerable), leur objectif reel est le generateur de
    bouclier. La recompense debloque la suivante (ou la finale)."""
    cle, tenu = cle_capitale(cap), cap["tenu"]
    c = _chapitre(e, cle, GROUPE_FIN, "Always" if rang == "1" else "WhenRewarded",
                  suivant)
    taches = e("Tasks", "", "    ")
    taches.children += [
        _tache_voyage(e, cle, cap["pf"]),
        _tache_site(e, cle, cap["site"]),
        ff._tache(e, cle + "_T2", [ff._action(
            e, cle + "_A2", cle + "_D2", "BlockDestroyed",
            [("Types", list(cap["types"]))], 1,
            "norm;20|" + cle + "_OK2")]),
        ff._tache(e, cle + "_T3", [ff._action(
            e, cle + "_A3", cle + "_D3", "SubjectKilled", [("Names", [DRONE])],
            CONTRE, "norm;20|" + cle + "_OK3")],
            ops=("OnActivatePlayfieldOps",
                 _spawn(tenu, (DRONE,), CONTRE, op="SpawnDrone",
                        mult=cap.get("contre", CONTRE_MULT)))),
    ]
    c.children.append(taches)
    return _finir(c, e, cle, (), cap.get("credits", 5000), 300)


def build_finale(e):
    cle = CLE_FINALE
    c = _chapitre(e, cle, GROUPE_FIN, "WhenRewarded", CLE_SOL[0])
    taches = e("Tasks", "", "    ")
    taches.children.append(ff._tache(e, cle + "_T1", [ff._action(
        e, cle + "_A1", cle + "_D1", "WaitAction", [], 1,
        "norm;20|" + cle + "_OK1")]))
    c.children.append(taches)
    return _finir(c, e, cle, FINALE["loot"], FINALE["credits"], FINALE["rep"])


def _tache_livraison(e, cle, rang, item, n):
    """Posseder N puis les PRELEVER (idiome du contrat de Livraison : le
    check regarde l'inventaire, l'op negative le vide a la fin de la tache)."""
    return ff._tache(e, cle + "_T" + rang, [ff._action(
        e, cle + "_A" + rang, cle + "_D" + rang, "InventoryContainsCountOfItem",
        [("Names", ["Player"]), ("Types", [item])], n,
        "norm;20|" + cle + "_OK" + rang)],
        ops=("OnCompletePlayerOps", ["InventoryOp: %s#-%d#0#0" % (item, n)]))


def build_sol_arc(e) -> list:
    """Les 5 chapitres de l'arc, chaines de la finale a l'epilogue."""
    c1, c2, c3, c4, c5 = CLE_SOL
    out = []
    c = _chapitre(e, c1, GROUPE_FIN, "WhenRewarded", c2)
    t = e("Tasks", "", "    ")
    t.children += [
        _tache_voyage(e, c1, "Sol-Lune"),
        ff._tache(e, c1 + "_T1", [ff._action(
            e, c1 + "_A1", c1 + "_D1", "BlocksPlaced",
            [("Types", ["LandClaimDevice"])], 1, "norm;20|" + c1 + "_OK1")]),
    ]
    c.children.append(t)
    out.append(_finir(c, e, c1, (), 3000, 100))

    c = _chapitre(e, c2, GROUPE_FIN, "WhenRewarded", c3)
    t = e("Tasks", "", "    ")
    t.children.append(_tache_voyage(e, c2, "Sol-Hub"))
    t.children += [_tache_livraison(e, c2, str(i + 1), item, n)
                   for i, (item, n) in enumerate(APPORT)]
    c.children.append(t)
    out.append(_finir(c, e, c2, (), 4000, 150))

    c = _chapitre(e, c3, GROUPE_FIN, "WhenRewarded", c4)
    t = e("Tasks", "", "    ")
    t.children.append(ff._tache(e, c3 + "_T1", [ff._action(
        e, c3 + "_A1", c3 + "_D1", "ItemsCrafted",
        [("Names", ["ConstructorT2"]), ("Types", [COEUR])], 1,
        "norm;20|" + c3 + "_OK1")]))
    c.children.append(t)
    out.append(_finir(c, e, c3, (), 2000, 50))

    c = _chapitre(e, c4, GROUPE_FIN, "WhenRewarded", c5)
    t = e("Tasks", "", "    ")
    t.children += [_tache_voyage(e, c4, "Sol-Terre"),
                   _tache_livraison(e, c4, "1", COEUR, 1)]
    c.children.append(t)
    out.append(_finir(c, e, c4, (), 8000, 300))

    c = _chapitre(e, c5, GROUPE_FIN, "WhenRewarded")
    t = e("Tasks", "", "    ")
    t.children.append(ff._tache(e, c5 + "_T1", [ff._action(
        e, c5 + "_A1", c5 + "_D1", "WaitAction", [], 120,
        "norm;20|" + c5 + "_OK1")]))
    c.children.append(t)
    out.append(_finir(c, e, c5, (), 15000, 1000))
    return out


def textes() -> list:
    """[(cle, EN, FR)] des trois groupes et de leurs chapitres."""
    t = [(GROUPE_DONJON, "Dungeons — expeditions", "Donjons — expéditions"),
         (GROUPE_EVENT, "Rare events", "Événements rares"),
         (GROUPE_FIN, "Final offensive", "Offensive finale")]

    def voyage(cle, pf):
        return [
            (cle + "_T0", f"Go to {pf}", f"Aller sur {pf}"),
            (cle + "_A0", f"Travel to {pf} (tick it if already there)",
             f"Te rendre sur {pf} (coche-le si tu y es déjà)"),
            (cle + "_D0", "It happens there: the fights only start once you "
                          "have arrived.",
             "C'est là-bas que ça se passe : les combats ne démarrent qu'une "
             "fois arrivé."),
            (cle + "_OK0", f"Arrived on {pf}.", f"Arrivé sur {pf}.")]

    for d in DONJONS:
        cle, pf = cle_donjon(d), d["pf"]
        titre_en, titre_fr = d["titre"]
        niv_en, niv_fr = d["niveau"]
        site_en, site_fr = d["site_nom"]
        but_en, but_fr = d["butin"]
        pitch_en, pitch_fr = d["pitch"]
        vagues = _vagues_de(d)
        t += [(cle, f"Dungeon: {titre_en} ({niv_en})",
               f"Donjon : {titre_fr} ({niv_fr})"),
              (cle + "_D",
               f"{pitch_en}\n\n[b]What to do[/b]\n"
               f"- Fly to {pf} and follow the PDA guide to {site_en}.\n"
               f"- Get within 400 m: that is where the garrison shows up.\n"
               f"- Clear the {len(vagues)} waves"
               + (", then bring down the guardian.\n" if d["boss"] else ".\n")
               + f"Loot: {but_en}. The site resets once a week.",
               f"{pitch_fr}\n\n[b]Ce qu'il faut faire[/b]\n"
               f"- Rejoins {pf} et suis le guide du PDA jusqu'à {site_fr}.\n"
               f"- Approche à moins de 400 m : c'est là que la garnison "
               f"apparaît.\n"
               f"- Nettoie les {len(vagues)} vagues"
               + (", puis abats le gardien.\n" if d["boss"] else ".\n")
               + f"Butin : {but_fr}. Le site se réinitialise une fois par "
                 f"semaine."),
              (cle + "_T1", f"Reach {site_en}", f"Atteindre {site_fr}"),
              (cle + "_A1", "Follow the PDA guide to the site",
               "Suivre le guide du PDA jusqu'au site"),
              (cle + "_D1", "Your PDA marks the site. Get within 400 m: the "
                            "first wave spawns the moment you do.",
               "Ton PDA marque le site. Approche à moins de 400 m : la "
               "première vague apparaît à ce moment-là."),
              (cle + "_OK1", "Site reached.", "Site atteint."),
              (cle + "_OK", "Expedition complete: the UCH delivers the loot.",
               "Expédition terminée : l'UCH te livre le butin.")] + voyage(cle, pf)
        for i, (_f, _cs, n, (lab_en, lab_fr)) in enumerate(vagues, 1):
            gardien = d["boss"] is not None and i == len(vagues)
            t += [
                (cle + f"_V{i}_T", f"The guardian" if gardien else
                 f"Wave {i} of {len(vagues)}: {lab_en}",
                 f"Le gardien" if gardien else
                 f"Vague {i} sur {len(vagues)} : {lab_fr}"),
                (cle + f"_V{i}_A",
                 f"Destroy {lab_en}" if gardien else f"Put down {n} attackers",
                 f"Détruire {lab_fr}" if gardien else f"Abattre {n} assaillants"),
                (cle + f"_V{i}_D",
                 "The last thing standing between you and the loot. If it "
                 "never comes, tick this step yourself."
                 if gardien else
                 "They come at you from around the site. Shoot them down; if "
                 "some never show up, tick this step yourself.",
                 "La dernière chose entre toi et le butin. S'il ne vient "
                 "jamais, coche cette étape toi-même."
                 if gardien else
                 "Ils arrivent de tous les côtés du site. Abats-les ; si "
                 "certains ne viennent jamais, coche cette étape toi-même."),
                (cle + f"_V{i}_OK", "Guardian down." if gardien else "Wave pushed back.",
                 "Gardien au tapis." if gardien else "Vague repoussée.")]

    for ev in EVENEMENTS:
        cle, pf = cle_event(ev), ev["pf"]
        titre_en, titre_fr = ev["titre"]
        pitch_en, pitch_fr = ev["pitch"]
        total = sum(n for _f, _cs, n in ev["vagues"])
        t += [(cle, f"Event: {titre_en}", f"Événement : {titre_fr}"),
              (cle + "_D",
               f"{pitch_en}\n\n[b]What to do[/b]\n"
               f"- Fly to {pf}.\n"
               + (f"- Follow the PDA guide to {ev['site_nom'][0]} and get "
                  f"within 400 m.\n" if ev["site"] else
                  "- Accept the alert: the attackers come to you.\n")
               + f"- Shoot down {total} drones.\n"
                 f"The UCH pays the salvage. The alert returns after "
                 f"{ev['delai'] // 1440} days.",
               f"{pitch_fr}\n\n[b]Ce qu'il faut faire[/b]\n"
               f"- Rejoins {pf}.\n"
               + (f"- Suis le guide du PDA jusqu'à {ev['site_nom'][1]} et "
                  f"approche à moins de 400 m.\n" if ev["site"] else
                  "- Accepte l'alerte : les assaillants viennent à toi.\n")
               + f"- Abats {total} drones.\n"
                 f"L'UCH paie la récupération. L'alerte revient après "
                 f"{ev['delai'] // 1440} jours."),
              (cle + "_R", *ev["radio"]),
              (cle + "_V_T", "Repel the attackers", "Repousser les assaillants"),
              (cle + "_V_A", f"Shoot down {total} drones", f"Abattre {total} drones"),
              (cle + "_V_D", "The guards are on you. Bring them down; if they "
                             "never came, tick this step yourself.",
               "Les gardes sont sur toi. Abats-les ; s'ils ne sont jamais "
               "venus, coche cette étape toi-même."),
              (cle + "_V_OK", "Attackers repelled.", "Assaillants repoussés."),
              (cle + "_OK", "Event over: the UCH delivers the recovery.",
               "Événement terminé : l'UCH te livre la récupération.")] + voyage(cle, pf)
        if ev["site"]:
            site_en, site_fr = ev["site_nom"]
            t += [(cle + "_T1", f"Reach {site_en}", f"Atteindre {site_fr}"),
                  (cle + "_A1", "Follow the PDA guide to the site",
                   "Suivre le guide du PDA jusqu'au site"),
                  (cle + "_D1", "Your PDA marks the site. Get within 400 m: "
                                "the guards spawn the moment you do.",
                   "Ton PDA marque le site. Approche à moins de 400 m : les "
                   "gardes apparaissent à ce moment-là."),
                  (cle + "_OK1", "Site reached.", "Site atteint.")]

    n = len(CAPITALES)
    for i, cap in enumerate(CAPITALES, 1):
        cle, pf, tenu = cle_capitale(cap), cap["pf"], cap["tenu"]
        titre_en, titre_fr = cap["titre"]
        site_en, site_fr = cap["site_nom"]
        enjeu_en, enjeu_fr = cap["enjeu"]
        t += [(cle, f"Capital {i} of {n}: {titre_en}", f"Capitale {i} sur {n} : {titre_fr}"),
              (cle + "_D",
               f"{pf} is the {tenu} home world. At stake: {enjeu_en}.\n\n"
               f"[b]What to do[/b]\n"
               f"- Fly to {pf} and follow the PDA guide to {site_en}.\n"
               f"- Destroy the target at the heart of the site.\n"
               f"- Hold the position: they counter-attack at once "
               f"({CONTRE} drones to bring down).\n"
               + ("One more, and the UCH keeps its word." if i == n else
                  "Each capital taken reveals the next.")
               + " They respawn: the capture is a campaign success, not a "
                 "change of the world.",
               f"{pf} est le monde des {tenu}. Enjeu : {enjeu_fr}.\n\n"
               f"[b]Ce qu'il faut faire[/b]\n"
               f"- Rejoins {pf} et suis le guide du PDA jusqu'à {site_fr}.\n"
               f"- Détruis l'objectif au cœur du site.\n"
               f"- Tiens la position : ils contre-attaquent aussitôt "
               f"({CONTRE} drones à abattre).\n"
               + ("Chaque capitale prise révèle la suivante." if i < n else
                  "Une de plus, et l'UCH tient parole.")
               + " Elles réapparaissent : la prise est un succès de campagne, "
                 "pas un changement du monde.")] + voyage(cle, pf) + [
            (cle + "_T1", f"Locate {site_en}", f"Localiser {site_fr}"),
            (cle + "_A1", "Follow the PDA guide to the capital",
             "Suivre le guide du PDA jusqu'à la capitale"),
            (cle + "_D1", "Your PDA marks the capital. Walk the route once, "
                          "observe -- turrets, patrols, walls -- then get "
                          "within 400 m.",
             "Ton PDA marque la capitale. Fais la route une fois, observe -- "
             "tourelles, patrouilles, murs -- puis approche à moins de 400 m."),
            (cle + "_OK1", "Capital located.", "Capitale localisée."),
            (cle + "_T2", *cap["cible_t"]),
            (cle + "_A2", *cap["cible_a"]),
            (cle + "_D2", *cap["cible_d"]),
            (cle + "_OK2", "Objective down. Hold on.", "Objectif détruit. Tiens bon."),
            (cle + "_T3", "Hold the position", "Tenir la position"),
            (cle + "_A3", f"Repel the counter-attack ({CONTRE} drones)",
             f"Repousser la contre-offensive ({CONTRE} drones)"),
            (cle + "_D3", "They are throwing a counter-attack at you, right "
                          "now. Shoot the drones down and the capital is yours.",
             "Ils te jettent une contre-offensive dessus, tout de suite. "
             "Abats les drones et la capitale est à toi."),
            (cle + "_OK3", "Counter-attack repelled.", "Contre-offensive repoussée."),
            (cle + "_OK", f"{pf} has fallen. Capital {i} of {n}.",
             f"{pf} est tombée. Capitale {i} sur {n}.")]
    cle = CLE_FINALE
    t += [(cle, *FINALE["titre"]),
          (cle + "_D", "Three capitals have fallen. The UCH keeps its word: "
                       "the Frontier Warp Engine is yours.",
           "Trois capitales sont tombées. L'UCH tient parole : le Moteur "
           "Warp Frontier est à toi."),
          (cle + "_T1", "Receive the Engine (tick it yourself)",
           "Réceptionner le Moteur (coche-le toi-même)"),
          (cle + "_A1", "Receive the Engine", "Réceptionner le Moteur"),
          (cle + "_D1", "A warp engine with 2 000 light years of range, heavy "
                        "armor, credits. Fit it to the capital vessel: Sol is "
                        "out of reach of every other drive.",
           "Un moteur warp de 2 000 années-lumière, une armure lourde, "
           "des crédits. Monte-le sur le vaisseau capital : le Sol est "
           "hors de portée de tout autre moteur."),
          (cle + "_OK1", "Engine received.", "Moteur reçu."),
          (cle + "_OK", "Protocol Phoenix: the Engine is underway. One day, "
                        "we will return.",
           "Protocole Phénix : le Moteur est en marche. Un jour, nous "
           "rentrerons.")]
    c1, c2, c3, c4, c5 = CLE_SOL
    t += [
        (c1, "Rebuild: the Phoenix Base", "Reconstruction : la Base Phénix"),
        (c1 + "_D",
         "The Moon is silent, nothing lives there -- and nothing will contest"
         " it. This is the Phoenix Base: the first foothold of the"
         " reconstruction.\n\n[b]What to do[/b]\n"
         "- Fly to Sol-Lune (in-system warp, no hostiles).\n"
         "- Place a [b]Land Claim Device[/b] on the ground: that single block"
         " makes the ground yours and opens the rest of the chain.",
         "La Lune est silencieuse, rien n'y vit -- et rien ne viendra te la"
         " disputer. C'est la Base Phénix : le premier appui de la"
         " reconstruction.\n\n[b]Ce qu'il faut faire[/b]\n"
         "- Rejoins Sol-Lune (warp intra-système, aucun hostile).\n"
         "- Pose un [b]module de propriété[/b] au sol : ce seul bloc te donne"
         " le terrain et ouvre la suite de la chaîne."),
        (c1 + "_T0", "Travel to Sol-Lune", "Aller sur Sol-Lune"),
        (c1 + "_A0", "Travel to Sol-Lune", "Aller sur Sol-Lune"),
        (c1 + "_D0",
         "Sol-Lune, the moon of Terra: the only quiet place of the system.\n"
         "Select it on the map and warp -- it is a short in-system jump.",
         "Sol-Lune, la lune de la Terre : le seul endroit tranquille du"
         " système.\nSélectionne-la sur la carte et warpe -- c'est un saut"
         " court, à l'intérieur du système."),
        (c1 + "_OK0", "Sol-Lune reached.", "Sol-Lune atteinte."),
        (c1 + "_T1", "Plant a land claim device", "Poser un module de propriété"),
        (c1 + "_A1", "Plant a land claim device", "Poser un module de propriété"),
        (c1 + "_D1",
         "Place a land claim device on the Moon: this is the Phoenix Base.\n"
         "Craft one in a constructor if you have none (electronics + plastic),"
         " place it on flat ground, and the ground is yours.",
         "Pose un module de propriété sur la Lune : c'est la Base Phénix.\n"
         "Fabriques-en un au constructeur si tu n'en as pas (électronique +"
         " plastique), pose-le sur un sol plat, et le terrain est à toi."),
        (c1 + "_OK1", "The Phoenix Base exists.", "La Base Phénix existe."),
        (c2, "Harvest: the system's resources",
         "Récolter : les ressources du système"),
        (c2 + "_D",
         "The Hub docks are empty and the works need metal. Bring what the"
         " system gives -- the belt, Mars and Europa are your quarries."
         "\n\n[b]What to do[/b]\n"
         "- Mine [b]iron[/b] and [b]silicon[/b] (Mars, the Moon) and"
         " [b]pentaxid[/b] (Europan ice).\n"
         "- Fly to [b]Sol-Hub[/b] and deliver: 200 iron, 200 silicon, 50"
         " pentaxid. Each delivery is taken from your inventory when the task"
         " completes.",
         "Les docks du Hub sont vides et le chantier a besoin de métal."
         " Apporte ce que le système donne -- la ceinture, Mars et Europa"
         " sont tes carrières.\n\n[b]Ce qu'il faut faire[/b]\n"
         "- Mine le [b]fer[/b] et le [b]silicium[/b] (Mars, la Lune) et le"
         " [b]pentaxid[/b] (glace d'Europa).\n"
         "- Rejoins [b]Sol-Hub[/b] et livre : 200 fer, 200 silicium, 50"
         " pentaxid. Chaque livraison est prélevée de ton inventaire à la fin"
         " de la tâche."),
        (c2 + "_T0", "Travel to Sol-Hub", "Aller sur Sol-Hub"),
        (c2 + "_A0", "Travel to Sol-Hub", "Aller sur Sol-Hub"),
        (c2 + "_D0",
         "Sol-Hub, the reception station of the system -- it is marked on the"
         " system map. Park nearby and open the cargo hold.",
         "Sol-Hub, la station d'accueil du système -- elle est marquée sur la"
         " carte du système. Gare-toi à proximité et ouvre ta soute."),
        (c2 + "_OK0", "Sol-Hub reached.", "Sol-Hub atteinte."),
        (c2 + "_T1", "Deliver iron (200)", "Livrer le fer (200)"),
        (c2 + "_A1", "Deliver iron (200)", "Livrer le fer (200)"),
        (c2 + "_D1",
         "200 iron ingots, smelted from the red rocks of Mars. The Hub counts"
         " them in your inventory, then takes them.",
         "200 lingots de fer, fondus à partir des roches rouges de Mars. Le"
         " Hub les compte dans ton inventaire, puis les prend."),
        (c2 + "_OK1", "Iron delivered.", "Fer livré."),
        (c2 + "_T2", "Deliver silicon (200)", "Livrer le silicium (200)"),
        (c2 + "_A2", "Deliver silicon (200)", "Livrer le silicium (200)"),
        (c2 + "_D2",
         "200 silicon ingots: the glass, the boards, the whole reconstruction"
         " needs it.",
         "200 lingots de silicium : le verre, les cartes, toute la"
         " reconstruction en a besoin."),
        (c2 + "_OK2", "Silicon delivered.", "Silicium livré."),
        (c2 + "_T3", "Deliver pentaxid (50)", "Livrer le pentaxid (50)"),
        (c2 + "_A3", "Deliver pentaxid (50)", "Livrer le pentaxid (50)"),
        (c2 + "_D3",
         "50 pentaxid crystals, mined in the Europan ice. They are the fuel of"
         " every warp drive -- and of the Core.",
         "50 cristaux de pentaxid, extraits de la glace d'Europa. C'est le"
         " carburant de tout moteur warp -- et du Cœur."),
        (c2 + "_OK3", "Pentaxid delivered.", "Pentaxid livré."),
        (c3, "Purify: forge the Phoenix Core",
         "Purifier : forger le Cœur Phénix"),
        (c3 + "_D",
         "All the materials are in. The Core is not a part you find -- it is"
         " the one thing we know how to build.\n\n[b]What to do[/b]\n"
         "- Use an [b]Advanced Constructor[/b].\n"
         "- Craft [b]1 Phoenix Core[/b]: 10 EnergyMatrix, 40 Oscillator, 100"
         " pentaxid, 20 AncientRelics, 20 zascosium, 20 sathium, 2 Frontier"
         " licences (level 21, Frontier tab).",
         "Toute la matière est là. Le Cœur n'est pas une pièce qu'on trouve --"
         " c'est la seule chose que nous savons construire."
         "\n\n[b]Ce qu'il faut faire[/b]\n"
         "- Utilise un [b]constructeur avancé[/b].\n"
         "- Fabrique [b]1 Cœur Phénix[/b] : 10 EnergyMatrix, 40 Oscillator,"
         " 100 pentaxid, 20 reliques anciennes, 20 zascosium, 20 sathium,"
         " 2 licences Frontier (niveau 21, onglet Frontier)."),
        (c3 + "_T1", "Craft the Phoenix Core", "Fabriquer le Cœur Phénix"),
        (c3 + "_A1", "Craft the Phoenix Core", "Fabriquer le Cœur Phénix"),
        (c3 + "_D1",
         "Open the Advanced Constructor, find the Core in the Frontier tab and"
         " craft it. The task validates at the craft, wherever you are.",
         "Ouvre le constructeur avancé, trouve le Cœur dans l'onglet Frontier"
         " et fabrique-le. La tâche se valide au craft, où que tu sois."),
        (c3 + "_OK1", "The Core is forged.", "Le Cœur est forgé."),
        (c4, "Bring it back: Terra", "Ramener : la Terre"),
        (c4 + "_D",
         "Terra burns, but the core can silence it. Fly into the atmosphere"
         " and drop it where the planet can take it.\n\n"
         "[b]What to do[/b]\n"
         "- Fly to [b]Sol-Terra[/b] (the atmosphere burns hulls -- do not"
         " linger).\n"
         "- Drop the [b]Phoenix Core[/b]: the task removes it from your"
         " inventory on completion.",
         "La Terre brûle, mais le cœur peut l'apaiser. Entre dans l'atmosphère"
         " et dépose-le là où la planète peut le recevoir.\n\n"
         "[b]Ce qu'il faut faire[/b]\n"
         "- Rejoins [b]Sol-Terre[/b] (l'atmosphère brûle les coques -- ne"
         " t'attarde pas).\n"
         "- Dépose le [b]Cœur Phénix[/b] : la tâche le retire de ton inventaire"
         " à la fin."),
        (c4 + "_T0", "Travel to Sol-Terra", "Aller sur Sol-Terre"),
        (c4 + "_A0", "Travel to Sol-Terra", "Aller sur Sol-Terre"),
        (c4 + "_D0",
         "Sol-Terra is the burning world of the system: pick it on the map,"
         " warp, and do not stay in the upper atmosphere longer than needed.",
         "Sol-Terre est le monde en fusion du système : choisis-la sur la"
         " carte, warpe, et ne reste pas dans la haute atmosphère plus que"
         " nécessaire."),
        (c4 + "_OK0", "Sol-Terra reached.", "Sol-Terre atteinte."),
        (c4 + "_T1", "Drop the Phoenix Core", "Déposer le Cœur Phénix"),
        (c4 + "_A1", "Drop the Phoenix Core", "Déposer le Cœur Phénix"),
        (c4 + "_D1",
         "The Core has to leave your inventory here, where the planet can take"
         " it. One item, one task, and the sky starts to change.",
         "Le Cœur doit quitter ton inventaire ici, là où la planète peut le"
         " recevoir. Un objet, une tâche, et le ciel commence à changer."),
        (c4 + "_OK1", "The Core is down.", "Le Cœur est déposé."),
        (c5, "Epilogue: the quiet world", "Épilogue : le monde apaisé"),
        (c5 + "_D",
         "The first light since 2027. The clouds break, the oceans stop"
         " boiling -- and nobody is left to tell you what comes next.\n\n"
         "[b]What to do[/b]\n"
         "- Stay on Sol-Terra and watch for two minutes.\n"
         "- That is all: the campaign ends here, the sandbox continues.",
         "La première lumière depuis 2027. Les nuages se déchirent, les océans"
         " cessent de bouillir -- et personne n'est là pour te dire la suite."
         "\n\n[b]Ce qu'il faut faire[/b]\n"
         "- Reste sur Sol-Terre et regarde deux minutes.\n"
         "- C'est tout : la campagne s'arrête ici, le bac à sable continue."),
        (c5 + "_T1", "Watch the sky clear (2 min)",
         "Regarder le ciel se lever (2 min)"),
        (c5 + "_A1", "Watch the sky clear (2 min)",
         "Regarder le ciel se lever (2 min)"),
        (c5 + "_D1",
         "Two minutes. That is all it takes for the clouds to break. Stay, and"
         " look at what you paid for.",
         "Deux minutes. C'est tout ce qu'il faut pour que les nuages se"
         " déchirent. Reste, et regarde ce que tu as payé pour ça."),
        (c5 + "_OK1", "The sky is clear.", "Le ciel est dégagé."),
        (c5 + "_OK", "Protocol Phoenix: complete. Terra lives again.",
         "Protocole Phénix : accompli. La Terre revit."),
    ]

    return t


def build_tous(e) -> list:
    """Les 16 chapitres, dans l'ordre d'affichage."""
    cles_fin = [cle_capitale(c) for c in CAPITALES]
    return ([build_donjon(d, e) for d in DONJONS]
            + [build_evenement(ev, e) for ev in EVENEMENTS]
            + [build_capitale(cap, cles_fin[i + 1] if i + 1 < len(cles_fin)
                              else CLE_FINALE, str(i + 1), e)
               for i, cap in enumerate(CAPITALES)]
            + [build_finale(e)] + build_sol_arc(e))


def cles_chapitres() -> set:
    return ({cle_donjon(d) for d in DONJONS} | {cle_event(ev) for ev in EVENEMENTS}
            | {cle_capitale(c) for c in CAPITALES} | {CLE_FINALE} | set(CLE_SOL))


def aux_sans_ancre(texte: str, groupe: str) -> bool:
    """Vrai si `groupe` est declare `IsAuxPOI: True` sans qu'aucun autre POI
    du playfield ne le liste dans `AuxiliaryPOIs: [...]`.

    Un POI auxiliaire nait AUTOUR d'un POI qui le cite : sans ancre il n'est
    JAMAIS pose, quelle que soit la graine, et un `NearPoi:` sur son nom n'a
    donc aucun marqueur (vecu 30/11 sur `ZiraxDefense`, chapitre Zeyhines :
    le yaml le declare, le monde ne le contient pas)."""
    for bloc in re.split(r"(?m)^\s*-\s*GroupName:\s*", texte)[1:]:
        if bloc.split("\n", 1)[0].strip() != groupe:
            continue
        return ("IsAuxPOI: True" in bloc and not re.search(
            rf"AuxiliaryPOIs:\s*\[[^\]]*\b{re.escape(groupe)}\b", texte))
    return False


def cibles_manquantes(scenario: Path) -> list:
    """Problemes qui interdisent d'ecrire : playfield absent de Sectors.yaml
    (ou branche sur un autre dossier), POI absent de son playfield, classe,
    item ou faction absent de la configuration."""
    problemes = []
    secteurs = scenario / "Sectors" / "Sectors.yaml"
    carte = secteurs.read_text("utf-8", errors="replace") if secteurs.is_file() else ""
    ecf = scenario / "Content" / "Configuration"
    def lu(nom):
        p = ecf / nom
        return p.read_text("utf-8", errors="replace") if p.is_file() else ""
    entites, items, factions = lu("EClassConfig.ecf"), lu("ItemsConfig.ecf"), lu("Factions.ecf")
    blocks = lu("BlocksConfig.ecf")
    # (playfield affiche, dossier, groupe POI) : une LISTE -- deux specs
    # peuvent partager un playfield avec des sites differents (Nomad Moon).
    sites = ([(d["pf"], d["dossier"], d["site"]) for d in DONJONS]
             + [(ev["pf"], ev["dossier"], ev["site"]) for ev in EVENEMENTS]
             + [(c["pf"], c["dossier"], c["site"]) for c in CAPITALES]
             # arc « Reconstruction » : sans POI, seuls les playfields du
             # systeme Sol cache sont verifiables
             + [(pf, dossier, "") for pf, dossier in SOL_PFS])
    lus_p = {}
    for pf, dossier, site in sites:
        if not re.search(rf"\b{re.escape(pf)}\s*,\s*{re.escape(dossier)}\b", carte):
            problemes.append(f"playfield absent de Sectors.yaml : {pf} ({dossier})")
        dossier_p = scenario / "Playfields" / dossier
        if dossier not in lus_p:
            lus_p[dossier] = "\n".join(
                p.read_text("utf-8", errors="replace")
                for p in sorted(dossier_p.glob("*.yaml"))) if dossier_p.is_dir() else ""
        if site and f"GroupName: {site}" not in lus_p[dossier]:
            problemes.append(f"groupe de POI introuvable dans {dossier} : {site}")
        elif site and aux_sans_ancre(lus_p[dossier], site):
            problemes.append(
                f"POI auxiliaire sans ancre -- jamais pose dans aucune partie : "
                f"{site} ({dossier})")
    classes = {DRONE, "DroneSmallFast01Rocket"}
    for d in DONJONS:
        for _f, cs, _n, _lab in _vagues_de(d):
            classes |= set(cs)
    for ev in EVENEMENTS:
        for _f, cs, _n in ev["vagues"]:
            classes |= set(cs)
    for c in sorted(classes):
        if f"+Entity Name: {c}" not in entites:
            problemes.append(f"classe absente de EClassConfig.ecf : {c}")
    butin = {i for d in DONJONS for i, _n in d["loot"]}
    butin |= {i for ev in EVENEMENTS for i, _n in ev["loot"]}
    butin |= {i for i, _n in FINALE["loot"]} | {"MoneyCard"}
    # l'arc exige son objet de quete (fabrique par le joueur, jamais en loot)
    if not re.search(rf"\{{ \+Item Id: \d+, Name: {COEUR}\b", items):
        problemes.append(f"objet de l'arc absent de ItemsConfig.ecf : {COEUR}")
    for i in sorted(butin):
        # Un BLOC est un objet d'inventaire valide : 13 recompenses PDA de la
        # vanille citent un nom de bloc (ConstructorT2, TeleporterBA...).
        if not (re.search(rf"\{{ \+Item Id: \d+, Name: {re.escape(i)}\b", items)
                or re.search(rf"\{{ \+Block Id: \d+, Name: {re.escape(i)}\b", blocks)):
            problemes.append(f"objet inconnu de ItemsConfig.ecf/BlocksConfig.ecf : {i}")
    factions_vues = {f for d in DONJONS for f, _cs, _n, _lab in _vagues_de(d)}
    factions_vues |= {f for ev in EVENEMENTS for f, _cs, _n in ev["vagues"]}
    factions_vues |= {c["tenu"] for c in CAPITALES} | {"UCH"}
    for f in sorted(factions_vues):
        if f'Name: "{f}"' not in factions:
            problemes.append(f"faction absente de Factions.ecf : {f}")
    # Un objectif qui ne vise que des noyaux invulnerables ne se valide jamais.
    for cap in CAPITALES:
        if set(cap["types"]) <= NOYAUX_ADMIN:
            problemes.append(f"objectif invulnerable sur {cap['pf']} : "
                             + ", ".join(cap["types"]))
    return problemes


def find_chapters_root(doc):
    for node in doc.nodes:
        if getattr(node, "key", None) == "Chapters":
            return node
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=r"C:/Dev/Frontier-FR")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="remplace les chapitres des phases 5-7 (iteration)")
    args = ap.parse_args()

    pda = Path(args.scenario) / "Extras" / "PDA"
    yaml_p, csv_p = pda / "PDA.yaml", pda / "PDA.csv"
    if not yaml_p.is_file():
        print(f"PDA.yaml introuvable : {yaml_p}")
        return 2
    problemes = cibles_manquantes(Path(args.scenario))
    if problemes:
        print("\n".join(problemes))
        return 2

    doc = parse_yaml_text(yaml_p.read_bytes().decode("utf-8"))
    csv_doc = parse_csv_text(csv_p.read_bytes().decode("utf-8-sig"))
    root = find_chapters_root(doc)
    if root is None:
        print("Bloc 'Chapters' introuvable.")
        return 2

    def chapitres():
        return [c for c in root.children
                if getattr(c, "key", None) == "ChapterTitle"]

    avants = chapitres()
    if any(c.value in cles_chapitres() for c in avants):
        if not args.force:
            print(f"chapitres 5-7 deja presents ({len(avants)} chapitres) -- "
                  f"rien a faire (--force pour les remplacer).")
            return 0
        root.children = [c for c in root.children
                         if not (getattr(c, "key", None) == "ChapterTitle"
                                 and c.value in cles_chapitres())]
        csv_doc.rows = [r for r in csv_doc.rows if r and not r[0].startswith(PREFIXES)]
        avants = chapitres()

    e = ff._outils(avants[0].eol if avants else "\r\n")
    ajoutes = build_tous(e)
    root.children += ajoutes

    texte = textes()
    jetons = {row[0] for row in csv_doc.rows if row}
    manquants = [t for (t, _en, _fr) in texte if t not in jetons]
    idx_en = csv_doc.header.index("English")
    idx_fr = csv_doc.header.index("Français")
    for tok, en, fr in texte:
        row = next((r for r in csv_doc.rows if r and r[0] == tok), None)
        if row is None:
            row = [""] * len(csv_doc.header)
            row[0] = tok
            csv_doc.rows.append(row)
        row[idx_en] = en
        row[idx_fr] = fr

    print(f"chapitres : {len(avants)} -> {len(avants) + len(ajoutes)}")
    print(f"cles CSV  : {len(manquants)} nouvelles ({len(jetons)} -> "
          f"{len(csv_doc.rows)})")
    if not args.apply:
        print("\n-- apercu du premier chapitre (dry-run, rien ecrit) --")
        print("\n".join(ajoutes[0].render().splitlines()[:30]))
        return 0

    yaml_p.write_bytes(doc.render().encode("utf-8"))
    csv_p.write_bytes(render_csv(csv_doc).encode("utf-8"))

    # Auto-controle : relire ce qui vient d'etre ecrit.
    doc2 = parse_yaml_text(yaml_p.read_bytes().decode("utf-8"))
    lus = [c.value for c in find_chapters_root(doc2).children
           if getattr(c, "key", None) == "ChapterTitle"]
    assert len(lus) == len(avants) + len(ajoutes), "chapitre absent"
    assert all(lus.count(k) == 1 for k in cles_chapitres()), "doublon"
    csv2 = parse_csv_text(csv_p.read_bytes().decode("utf-8-sig"))
    lus_csv = [r[0] for r in csv2.rows if r]
    assert all(lus_csv.count(t) == 1 for (t, _e, _f) in texte), "cle CSV"
    print("ecrit + relu : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
