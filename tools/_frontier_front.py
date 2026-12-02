# -*- coding: utf-8 -*-
"""PHASE 3 du plan de retention -- « front visible » (PDA du scenario).

Ce que le joueur voit (v3, 29/11) : un groupe PDA « Front — systeme
Frontline Alpha » qui contient, pour chacun des 4 playfields de surface du
systeme, deux chapitres ACTIVES A LA MAIN et visibles PARTOUT :
  - « Reprendre <playfield> » (victoire locale, une fois) : aller sur place,
    suivre le guide jusqu'a l'avant-poste, detruire son noyau, puis tenir la
    position face a la contre-offensive qui spawne a la prise ;
  - « Offensive : <playfield> » (repetable) : l'activation EST l'appel radio ;
    la vague frappe DELAI secondes plus tard, on la repousse.
L'etat du front se lit dans la liste : « Reprendre X » vert = secteur repris,
gris = encore occupe (les chapitres d'etat « tenu par Y » ont ete supprimes :
ils mentaient apres une reprise).

Faits moteur (lus dans le code, detail dans docs/limites_moteur.md) :
  - AUCUNE restriction de playfield sur un chapitre : `Playfields:` ne matche
    jamais le nom affiche, `VisibleOnStartPlayfields` ne matche que le
    playfield de DEMARRAGE de la partie. L'ambiguite de lieu se traite par
    une tache voyage T0 (`PlayfieldEntered`, coche manuelle si deja sur place) ;
  - `WaitAction` est un vrai minuteur (Amount = secondes reelles) ; le check
    `SetTimer` est OBSOLETE dans un PDA YAML ;
  - `SpawnDrone: <n>;<classe>;<NearPlayer|AttackStructureNearPlayer|
    AttackNamedPOI>;<POI>;<faction>;<bool>;<bool>` : 7 champs, spawn a ~100 m
    du joueur et 50 m au-dessus (forme du corpus vanilla) ;
  - une op doit etre COTEE (`- 'Op: ...'`) : nue, c'est un mapping YAML et le
    jeu rejette tout le PDA (controle : scan_pda_ops_unquoted).

Usage :
    python tools/_frontier_front.py                  # apercu (dry-run)
    python tools/_frontier_front.py --apply          # ecrit dev + verifie
    python tools/_frontier_front.py --apply --force  # remplace (iteration)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.csv_handler import parse_csv_text, render_csv
from core.yamllite.model import create_entry
from core.yamllite.parser import parse_yaml_text

GROUP_KEY = "pda_Front_Groupe"

# id | dossier du playfield | nom AFFICHE (Sectors.yaml) | detenteur | enjeu
# (FR, EN) | groupe de POI de l'avant-poste : pose a coup sur dans le
# playfield, et dont chaque prefab porte un seul noyau (verifie 28/11).
SECTEURS = (
    {"id": "Alpha", "dossier": "GS_ConflictArid",
     "pf": "Contact Point Alpha", "tenu": "Epsilon", "poi": "EpsilonAuxT1",
     "enjeu": ("le point de chute de la galaxie — et ta base de départ",
               "the galaxy's landing point -- and your home base")},
    {"id": "Nomad", "dossier": "MoonIce2", "pf": "Nomad Moon",
     # Vecu 29/11 : l'avant-poste Warlord (WarlordDroneBaseT0_POI) n'avait
     # PAS spawné dans la partie de test — son ancrage `SpawnPOINear:
     # [CNTRL_IsLawless]` depend d'un tirage a pile ou face (CNTRL_Coinflip)
     # et le placement echoue en silence. Le moon porte en revanche une
     # presence Rados (RadosAuxT1 = depot de carburant, pose dans la save ;
     # RadosAuxT2 = base avancee). Cible = OU sur les deux (Names est un OU).
     "tenu": "Rados", "poi": ["RadosAuxT1", "RadosAuxT2"],
     "enjeu": ("le cobalt de la lune, indispensable aux moteurs warp des SV",
               "the moon's cobalt, vital to SV warp drives")},
    {"id": "Sunrise", "dossier": "GS_ConflictArid_Planet1", "pf": "Sunrise",
     "tenu": "Rados", "poi": "RadosAuxT1Snow",
     "enjeu": ("le néodymium des neiges, qui équipe les propulseurs des CV",
               "the snowfields' neodymium, needed for CV thrusters")},
    {"id": "Mote", "dossier": "GS_ConflictArid_Planet2", "pf": "Mote",
     "tenu": "Zirax", "poi": "R2DroneBase",
     "enjeu": ("le sathium des volcans, qui équipe les moteurs warp des CV",
               "the volcanoes' sathium, needed for CV warp drives")},
)

# 300 s reelles ~ 1 h de jeu avec le cycle de jour par defaut (2 h) : le
# playfield ne fixe pas DayCycle. Reglage a ajuster en jeu.
DELAI = 300
DRONE = "DroneSmallFast01Minigun"
VAGUE = 3            # drones de l'offensive
CONTRE = 4           # drones que le joueur doit abattre apres une prise
VAGUE_CONTRE = 8     # spawn double : des vaisseaux tiers peuvent en tuer une
# partie avant le joueur (vecu 29/11 : 2 des 4 tues par un autre vaisseau,
# plus rien a abattre, tache inachevable)
# Portee du guide de localisation. 30 km ne suffisait PAS sur Nomad Moon :
# l'avant-poste Warlord peut spawner jusqu'a 45 km de son ancrage
# (SpawnPOINearRange: [500, 45000]), donc hors de portee du guide — aucun
# marqueur, le joueur ne sait pas ou aller (vecu 29/11). 60 km couvre tous
# les avant-postes du systeme (le guide apparait des l'arrivee).
GUIDE_KM = 60000


def textes() -> list:
    """[(cle, EN, FR)] du groupe et des 8 chapitres."""
    t = [(GROUP_KEY, "Front — Frontline Alpha system",
          "Front — système Frontline Alpha")]
    for s in SECTEURS:
        i, pf, tenu = s["id"], s["pf"], s["tenu"]
        enj_fr, enj_en = s["enjeu"]
        k, o = "pda_Front_" + i, "pda_FrontOff_" + i
        mn = DELAI // 60
        t += [
            # chapitre de PRISE (restreint au playfield, taches guidees) ;
            # l'etat ci-dessus est l'ecran d'etat, visible partout.
            ("pda_FrontPrise_" + i, f"Take back {pf}",
             f"Reprendre {pf}"),
            (k + "_D",
             f"{pf} is occupied by the {tenu}. At stake: {enj_en}. Activate "
             f"« Take back {pf} » and go there: the outpost guide, the core "
             f"and the counter-attack open once you have arrived.",
             f"{pf} est occupé par les {tenu}. Enjeu : {enj_fr}. Active "
             f"« Reprendre {pf} » et rends-toi sur place : le guide vers "
             f"l'avant-poste, le noyau et la contre-offensive s'ouvrent dès "
             f"ton arrivée."),
            (k + "_T0", f"Go to {pf}", f"Aller sur {pf}"),
            (k + "_A0", f"Travel to {pf} and land (tick it if already there)",
             f"Voyager jusqu'à {pf} et atterrir (coche-le si tu y es déjà)"),
            (k + "_D0",
             f"The rest of the operation opens on site: the outpost guide, "
             f"the core, and the counter-attack only resolve on {pf} itself.",
             f"La suite de l'opération ne s'ouvre que sur place : le guide "
             f"vers l'avant-poste, le noyau et la contre-offensive ne se "
             f"déclenchent que sur {pf} lui-même."),
            (k + "_OK0", f"Arrived on {pf}.", f"Arrivé sur {pf}."),
            (k + "_T1", f"Locate the {tenu} outpost",
             f"Localiser l'avant-poste {tenu}"),
            (k + "_A1", "Follow the PDA guide to the outpost",
             "Suivre le guide du PDA jusqu'à l'avant-poste"),
            (k + "_D1",
             "Your PDA marks one of their outposts. Walk the route once, "
             "observe -- turrets, patrols, walls -- then get within 400 m. "
             "You are not asked to attack yet.",
             "Ton PDA marque l'un de leurs avant-postes. Fais la route une "
             "fois, observe — tourelles, patrouilles, murs — puis approche à "
             "moins de 400 m. Il n'est pas encore question d'attaquer."),
            (k + "_OK1", "Outpost located.", "Avant-poste localisé."),
            (k + "_T2", "Take the outpost", "Prendre l'avant-poste"),
            (k + "_A2", "Destroy the outpost core",
             "Détruire le noyau de l'avant-poste"),
            (k + "_D2",
             "Break in and blow the core. The garrison will not take it well: "
             "be ready to hold what you take.",
             "Franchis les murs et fais sauter le noyau. La garnison ne "
             "l'entendra pas de cette oreille : sois prêt à tenir ce que tu "
             "prends."),
            (k + "_OK2", "Core destroyed. Hold on.",
             "Noyau détruit. Tiens bon."),
            (k + "_T3", "Hold the position", "Tenir la position"),
            (k + "_A3", f"Repel the counter-attack ({CONTRE} drones)",
             f"Repousser la contre-offensive ({CONTRE} drones)"),
            (k + "_D3",
             "They are throwing a counter-attack at you, right now. Shoot the "
             "drones down and the sector is yours.",
             "Ils te jettent une contre-offensive dessus, tout de suite. "
             "Abats les drones et le secteur est à toi."),
            (k + "_OK3", "Counter-attack repelled.",
             "Contre-offensive repoussée."),
            (k + "_OK", f"{pf} is back under UCH control.",
             f"{pf} est repassé sous contrôle UCH."),
            (o, f"Offensive: {pf}", f"Offensive : {pf}"),
            (o + "_D",
             f"Call on the {tenu} frequency and they answer: activating this "
             f"operation plays the radio warning, and the strike lands "
             f"{mn} minutes later, near you. Be ready, then push it back. "
             f"Repeatable.",
             f"Appelle sur la fréquence {tenu} et ils répondent : activer "
             f"cette opération lance l'alerte radio, et la frappe tombe "
             f"{mn} minutes plus tard, près de toi. Sois prêt, puis "
             f"repousse-la. Répétable."),
            (o + "_T1", f"The strike lands in {mn} minutes",
             f"La frappe tombe dans {mn} minutes"),
            (o + "_A1", "Stand ready (the wave comes to you)",
             "Se tenir prêt (la vague vient à toi)"),
            (o + "_D1",
             "Stay on your feet, reload, find cover. When the delay runs out "
             "the attackers are on you.",
             "Reste debout, recharge, trouve un couvert. Quand le délai "
             "s'achève, les assaillants sont sur toi."),
            (o + "_R",
             f"Radio GIN — {tenu} column closing in on your position, {pf}. "
             f"Strike in {mn} minutes.",
             f"Radio GIN — colonne {tenu} en approche de votre position, "
             f"{pf}. Frappe dans {mn} minutes."),
            (o + "_AL", "They're here: push them back!",
             "Ils sont là : repousse-les !"),
            (o + "_T2", "Repel the offensive", "Repousser l'offensive"),
            (o + "_A2", f"Shoot down {VAGUE} drones",
             f"Abattre {VAGUE} drones"),
            (o + "_D2",
             "The attackers are on you. Bring them down; if they never came, "
             "tick this step yourself.",
             "Les assaillants sont sur toi. Abats-les ; s'ils ne sont jamais "
             "venus, coche cette étape toi-même."),
            (o + "_OK2", "Offensive repelled.", "Offensive repoussée."),
            (o + "_OK",
             f"{tenu} offensive repelled on {pf}. The UCH owes you that one.",
             f"Offensive {tenu} repoussée sur {pf}. L'UCH te le doit."),
        ]
    return t


def pois(s: dict) -> list:
    """La cible d'un secteur, toujours en liste (Names est un OU)."""
    return s["poi"] if isinstance(s["poi"], list) else [s["poi"]]


def cibles_manquantes(scenario: Path) -> list:
    """Problemes qui interdisent d'ecrire : avant-poste absent du playfield,
    classe de drone ou faction absente de la configuration."""
    problemes = []

    for s in SECTEURS:
        yaml_pf = (scenario / "Playfields" / s["dossier"]
                   / "playfield_static.yaml")
        lu = yaml_pf.read_text("utf-8", errors="replace") \
            if yaml_pf.is_file() else ""
        for poi in pois(s):
            if f"GroupName: {poi}" not in lu:
                problemes.append(f"groupe de POI introuvable dans "
                                 f"{s['dossier']} : {poi}")
    ecf = scenario / "Content" / "Configuration"
    entites = ecf / "EClassConfig.ecf"
    if not entites.is_file() or f"+Entity Name: {DRONE}" not in \
            entites.read_text("utf-8", errors="replace"):
        problemes.append(f"classe absente de EClassConfig.ecf : {DRONE}")
    factions = ecf / "Factions.ecf"
    if not factions.is_file():
        problemes.append("Factions.ecf introuvable")
    else:
        lu = factions.read_text("utf-8", errors="replace")
        for s in SECTEURS:
            if 'Name: "' + s["tenu"] + '"' not in lu:
                problemes.append(f"faction absente de Factions.ecf : {s['tenu']}")
    return problemes


def _outils(eol: str):
    """La primitive de construction, fixee sur l'EOL du fichier."""
    def e(key, value, indent, seq=False):
        return create_entry(key, value, indent=indent, is_sequence_item=seq,
                            eol=eol)
    return e


def _liste(e, cle, valeurs, indent):
    noeud = e(cle, "", indent)
    noeud.children += [e(None, v, indent + "  ", seq=True) for v in valeurs]
    return noeud


def _action(e, titre, desc, check, extra, amount, ok=None):
    """`extra` = [(cle, valeur_ou_liste)] apres le Check."""
    a = e("ActionTitle", titre, "          ", seq=True)
    ac = "            "
    a.children.append(e("Description", desc, ac))
    a.children.append(e("Check", check, ac))
    for cle, val in extra:
        a.children.append(e(cle, val, ac) if not isinstance(val, list)
                          else _liste(e, cle, val, ac))
    a.children.append(e("Amount", str(amount), ac))
    a.children.append(e("AllowManualCompletion", "true", ac))
    if ok:
        a.children.append(e("CompletedMessage", ok, ac))
    return a


def _tache(e, titre, actions, start=None, ops=None, pda_ops=None):
    """`ops` = (cle, [lignes]) et `pda_ops` = [lignes] : listes d'ops de
    tache, COTEES (une op nue est un mapping YAML : le jeu rejette tout le
    PDA). `pda_ops` = OnCompletePdaDataOps (modifs de chapitres a la fin de
    la tache, idiome du corpus : `ChapterData: X;Visibility;Never;`)."""
    t = e("TaskTitle", titre, "      ", seq=True)
    tc = "        "
    if start:
        t.children.append(e("StartMessage", start, tc))
    bloc = e("Actions", "", tc)
    bloc.children += actions
    t.children.append(bloc)
    if ops:
        cle, lignes = ops
        liste = e(cle, "", tc)
        liste.children += [e(None, "'" + ligne + "'", tc + "  ", seq=True)
                           for ligne in lignes]
        t.children.append(liste)
    if pda_ops:
        liste = e("OnCompletePdaDataOps", "", tc)
        liste.children += [e(None, "'" + ligne + "'", tc + "  ", seq=True)
                           for ligne in pda_ops]
        t.children.append(liste)
    return t


def _recompenses(e, credits, rep):
    """Credits = MoneyCard (1 carte = 1 credit) + reputation UCH, comme les
    contrats de la phase 2."""
    rew = e("Rewards", "", "    ")
    carte = e("Item", "MoneyCard", "      ", seq=True)
    carte.children.append(e("Count", str(credits), "        "))
    rew.children.append(carte)
    rang = e("Type", "Reputation", "      ", seq=True)
    rang.children.append(_liste(e, "Faction", ["UCH"], "        "))
    rang.children.append(e("Count", str(rep), "        "))
    rew.children.append(rang)
    return rew


def build_prise(s: dict, e):
    """La PRISE du secteur, VISIBLE ET ACTIVABLE PARTOUT (aucune restriction :
    `Playfields:` ne matche jamais, `VisibleOnStartPlayfields` = « visible au
    demarrage de la partie » seulement — vecu 29/11, grise meme sur place).

    Le piege de croisement (NearPoi d'un groupe present sur plusieurs
    playfields qui resolvait sur le playfield courant, vecu 29/11 : « Front :
    Mote » active depuis Sunrise pointait le R2DroneBase de Sunrise) est
    neutralise par la TACHE 0 : `PlayfieldEntered [<pf>]` = « Aller sur X »,
    le seul check sans ambiguite. Les taches suivantes (marqueur, noyau,
    contre-offensive) ne s'ouvrent qu'apres l'arrivee, donc resolvant sur le
    bon monde. La coche manuelle de la T0 couvre le cas « deja sur place a
    l'activation ».

    Spawn DOUBLE de la contre-offensive (8 pour 4 a abattre) : des vaisseaux
    tiers peuvent en detuire une partie, la tache ne compte que les kills du
    joueur (vecu 29/11 : 2 des 4 tues par un autre vaisseau)."""
    k, tenu = "pda_FrontPrise_" + s["id"], s["tenu"]
    drone = (f"SpawnDrone: {VAGUE_CONTRE}; {DRONE}; NearPlayer; dummy; "
             f"{tenu};false;false")
    c = e("ChapterTitle", k, "  ", seq=True)
    c.children += [e("Category", "SoloMission", "    "),
                   e("NoSkip", "false", "    "),
                   e("Activatable", "Always", "    "),
                   e("Visibility", "Always", "    "),
                   e("PlayerLevel", "1", "    "),
                   e("Group", GROUP_KEY, "    "),
                   e("Description", "pda_Front_" + s["id"] + "_D", "    ")]
    taches = e("Tasks", "", "    ")
    taches.children += [
        # T0 : le VOYAGE, seul check sans ambiguite de playfield (les taches
        # suivantes ne s'activent qu'une fois arrive, donc resolvant sur le
        # bon monde). Coche manuelle : le cas « active deja sur place » ne
        # recoit aucun evenement d'entree.
        _tache(e, "pda_Front_" + s["id"] + "_T0", [_action(
            e, "pda_Front_" + s["id"] + "_A0", "pda_Front_" + s["id"] + "_D0",
            "PlayfieldEntered",
            [("Names", [s["pf"]])], 1,
            "norm;20|pda_Front_" + s["id"] + "_OK0")]),
        _tache(e, "pda_Front_" + s["id"] + "_T1", [_action(
            e, "pda_Front_" + s["id"] + "_A1", "pda_Front_" + s["id"] + "_D1",
            "NearPoi",
            [("Names", pois(s)), ("GuidingDistance", str(GUIDE_KM)),
             ("TriggerDistance", "400")], 1,
            "norm;20|pda_Front_" + s["id"] + "_OK1")]),
        _tache(e, "pda_Front_" + s["id"] + "_T2", [_action(
            e, "pda_Front_" + s["id"] + "_A2", "pda_Front_" + s["id"] + "_D2",
            "BlockDestroyed",
            [("Types", ["Core", "CoreNPC", "CoreNPCAdmin"])], 1,
            "norm;20|pda_Front_" + s["id"] + "_OK2")]),
        # La prise declenche la contre-offensive : le spawn part a
        # l'ACTIVATION de la tache (niveau tache uniquement).
        _tache(e, "pda_Front_" + s["id"] + "_T3", [_action(
            e, "pda_Front_" + s["id"] + "_A3", "pda_Front_" + s["id"] + "_D3",
            "SubjectKilled", [("Names", [DRONE])],
            CONTRE, "norm;20|pda_Front_" + s["id"] + "_OK3")],
            ops=("OnActivatePlayfieldOps", [drone])),
    ]
    c.children.append(taches)
    c.children.append(_recompenses(e, 500, 50))
    c.children.append(e("CompletedMessage",
                        "norm;30|pda_Front_" + s["id"] + "_OK", "    "))
    return c


def build_offensive(s: dict, e):
    """L'OFFENSIVE du secteur : activable a la main partout (demande Daflo
    29/11 — les deux champs de restriction du moteur sont pieges). Son
    activation joue l'annonce radio, la vague tombe DELAI secondes plus tard
    pres du joueur, repetable (NumRepeats 999)."""
    o, tenu, pf = "pda_FrontOff_" + s["id"], s["tenu"], s["pf"]
    drone = f"SpawnDrone: {VAGUE}; {DRONE}; NearPlayer; dummy; {tenu};false;false"
    c = e("ChapterTitle", o, "  ", seq=True)
    c.children += [e("Category", "SoloMission", "    "),
                   e("NoSkip", "false", "    "),
                   # Always : activation manuelle possible (appel sur la
                   # frequence) -- et chemin de test sans attendre la nuit.
                   e("Activatable", "Always", "    "),
                   e("Visibility", "Always", "    "),
                   e("PlayerLevel", "1", "    "),
                   e("Group", GROUP_KEY, "    "),
                   e("Description", o + "_D", "    ")]
    taches = e("Tasks", "", "    ")
    taches.children += [
        # Radio a l'activation de la tache, vague a la fin du minuteur.
        _tache(e, o + "_T1", [_action(
            e, o + "_A1", o + "_D1", "WaitAction", [], DELAI,
            "high;10|" + o + "_AL")],
            start="high;15|" + o + "_R",
            ops=("OnCompletePlayfieldOps", [drone])),
        _tache(e, o + "_T2", [_action(
            e, o + "_A2", o + "_D2", "SubjectKilled", [("Names", [DRONE])],
            VAGUE, "norm;20|" + o + "_OK2")]),
    ]
    c.children.append(taches)
    c.children.append(_recompenses(e, 300, 30))
    repeat = e("RepeatConditions", "", "    ")
    repeat.children += [e("NumRepeats", "999", "      "),
                        # Audit 01/12 : Delay 0 faisait de l'offensive un
                        # farm infini (30 rep / 5 min). 120 min de jeu =
                        # 2 h de reprise, la plus grosse boucle du jeu.
                        e("Delay", "120", "      "),
                        e("DelayAdd", "0", "      "),
                        e("NoReminder", "'true'", "      ")]
    c.children.append(repeat)
    c.children.append(e("CompletedMessage", "norm;20|" + o + "_OK", "    "))
    return c


def cles_chapitres() -> set:
    jetons = {p for s in SECTEURS
              for p in ("pda_FrontPrise_" + s["id"], "pda_FrontOff_" + s["id"])}
    # jetons d'ETAT des versions precedentes (supprimes 29/11) : le purge
    # doit continuer de les retirer des anciens fichiers.
    jetons |= {"pda_Front_" + s["id"] for s in SECTEURS}
    return jetons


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
                    help="remplace les chapitres du front (iteration)")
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
            print(f"chapitres du front deja presents ({len(avants)} "
                  f"chapitres) -- rien a faire (--force pour les remplacer).")
            return 0
        root.children = [c for c in root.children
                         if not (getattr(c, "key", None) == "ChapterTitle"
                                 and c.value in cles_chapitres())]
        csv_doc.rows = [r for r in csv_doc.rows if r and not r[0].startswith(
            ("pda_Front_", "pda_FrontOff_", "pda_FrontPrise_"))]
        avants = chapitres()

    e = _outils(avants[0].eol if avants else "\r\n")
    for s in SECTEURS:
        # 2 chapitres par secteur : la prise (taches guidees, T0 voyage) et
        # l'offensive — tous deux actives a la main (demande Daflo 29/11).
        root.children.append(build_prise(s, e))
        root.children.append(build_offensive(s, e))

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

    print(f"chapitres : {len(avants)} -> {len(avants) + 2 * len(SECTEURS)}")
    print(f"cles CSV  : {len(manquants)} nouvelles ({len(jetons)} -> "
          f"{len(csv_doc.rows)})")
    if not args.apply:
        print("\n-- apercu du premier chapitre (dry-run, rien ecrit) --")
        print("\n".join(root.children[-2 * len(SECTEURS)].render().splitlines()[:30]))
        return 0

    yaml_p.write_bytes(doc.render().encode("utf-8"))
    csv_p.write_bytes(render_csv(csv_doc).encode("utf-8"))

    # Auto-controle : relire ce qui vient d'etre ecrit.
    doc2 = parse_yaml_text(yaml_p.read_bytes().decode("utf-8"))
    lus = [c.value for c in find_chapters_root(doc2).children
           if getattr(c, "key", None) == "ChapterTitle"]
    assert len(lus) == len(avants) + 2 * len(SECTEURS), "chapitre absent"
    batis = {p for s in SECTEURS
             for p in ("pda_FrontPrise_" + s["id"], "pda_FrontOff_" + s["id"])}
    assert all(lus.count(k) == 1 for k in batis), "doublon"
    csv2 = parse_csv_text(csv_p.read_bytes().decode("utf-8-sig"))
    lus_csv = [r[0] for r in csv2.rows if r]
    assert all(lus_csv.count(t) == 1 for (t, _e, _f) in texte), "cle CSV"
    print("ecrit + relu : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
