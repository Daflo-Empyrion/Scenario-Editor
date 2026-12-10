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

"""Passes de conflit de factions (moteur v1.20 build 5229 — modèle : GS_ConflictArid).

Pour chaque playfield PLANÉTAIRE du scénario (`PlayfieldType: Planet`,
découverte automatique, `planet_playfields`) :
- POIs : une base par faction (21). Groupe natif quand le playfield le
  déclare déjà, sinon le pool `Conflict<Faction>Bases` de
  Prefabs/_PoiGroupsConfig.yaml — donc une base partout. Nos entrées sont
  insérées en fin de liste `Random:` (la fin de liste place nos bases APRÈS
  la résolution de START ; en tête = NPE du RandomPlacer).
  Hostiles à 4000+ du START, alliées à 2500+.
- DroneBaseSetup : un DroneSetupID par groupe faction, stock typé
  (FighterDrone / TroopTransport / GroundTroop), + `Random:` qui porte le
  lien POI -> base. La section est créée si absente.
- PlanetVessels : patrouilleurs IA (OPV_/OPVs_/ROPV_/R2OPV_/R2PV_ —
  les CV_* sont des blueprints joueurs : morts en usage IA), ancrés sur le
  groupe retenu pour leur faction.
- DroneSpawning : patrouilles de drones génériques (no-op sans la section).

Règle « safe » : jamais d'ancrage hostile sur START ni sur le POI starter.
Groupes/ancres : fiche cerveau empyrion-conflit-factions-machine-portable.
"""
import hashlib
import os
import re
from pathlib import Path

from core.ai_realism import read_text_raw, write_text_raw


def purge_playfield_cache(path: Path) -> bool:
    """Supprime le cache compilé `<yaml>.bin` du jeu et rafraîchit le mtime
    du yaml. Le jeu compare les DATES : un .bin plus récent que son yaml est
    servi à la place du yaml (modifs invisibles, playfield figé — vecu
    09/11, fiche cerveau playfield-yaml-bin-caches). À appeler après TOUTE
    écriture ou copie d'un playfield vers la production."""
    cache = Path(str(path) + ".bin")
    removed = False
    if cache.exists():
        cache.unlink()
        removed = True
    if Path(path).exists():
        os.utime(path, None)
    return removed


# ---------------------------------------------------------------------------
# Roster : UNE base par faction (21), sur tous les playfields planétaires.
# Le groupe NATIF est utilisé quand le playfield le déclare déjà (Dread et
# les playfields d'origine gardent leur contenu) ; sinon on retombe sur le
# pool `Conflict<Faction>Bases`, défini globalement dans
# Prefabs/_PoiGroupsConfig.yaml — donc disponible partout.
# (faction, groupes natifs candidats — le premier déclaré gagne, hostile)
# ---------------------------------------------------------------------------
# False = bisect : 12 factions d'origine seulement.
TOTAL_WAR = True

_FACTIONS = (
    ("Zirax", ("R2XenuMain", "R2XenuAuxT1"), True),
    ("Kriel", ("KrielMain",), True),
    ("Warlord", (), True),
    ("Pirates", ("R2PirateMain",), True),
    ("TheLegacy", ("R2LegacyDefenseT1",), True),
    ("Polaris", ("R2PolarisMain",), False),
    ("Talon", ("R2TalonMain",), False),
    ("Farr", ("FarrMainRG", "FarrMainSingleRG"), False),
    ("UCH", (), False),
    ("Wastelanders", (), False),
    ("Colonists", ("R2ColonistMain",), False),
    ("ARC", (), False),
    # extension total war : maisons Zirax et factions restantes
    ("Xenu", ("R2XenuAuxT1",), True),
    ("Rados", ("R2RadosMainT3Desert",), True),
    ("Epsilon", ("R2EpsilonMain",), True),
    ("Ghyst", ("R2GhystMain",), True),
    ("Serdu", (), True),
    ("Abyssal", (), True),
    ("Alien", (), True),
    ("Tesch", (), False),
    ("Trader", ("R2TraderMain",), False),
)


def _active_factions() -> tuple:
    return _FACTIONS if TOTAL_WAR else _FACTIONS[:12]


def _pool(faction: str) -> str:
    return "Conflict" + faction + "Bases"

_RETIRED_POI_GROUPS = (
    "ConflictKrielBases", "ConflictPiratesBases", "ConflictLegacyBases",
    "ConflictPolarisBases", "ConflictTalonBases", "ConflictFarrBases",
    "ConflictColonistsBases", "R2PolarisDefenseT1", "R2TalonDefense",
    "FarrDefenseT1RG", "R2KrielMain", "R2KrielDefenseT1",
    "ConflictKrielBases", "R2XenuMainT3",
    # extension total war (retires quand TOTAL_WAR est False)
    "R2XenuAuxT1", "R2RadosMainT3Desert", "R2EpsilonMain",
    "R2GhystMain", "ConflictSerduBases", "ConflictAbyssalBases",
    "ConflictAlienBases", "ConflictTeschBases", "R2TraderMain",
)

# Distance minimale du START. 4000/2500 échouait sur les planètes saturées
# (195 POI natifs sur GUEN 49863 : seules les bases alliées se plaçaient).
# 2000/1200 échouait encore sur Akua (classe 2, 87 POI, 12 non placés —
# vecu 23/11) : 1500/900 + IsImportant pour dégager de la place.
_POI_AVOID = {"hostile": 1500, "ally": 900}

# Rayon de patrouille des vaisseaux planetaires : sans lui, le moteur
# patrouille a l'echelle de la planete (vanille : « Default patrol area is
# planet-size ») et le patrouilleur vient au-dessus du point de depart.
_PATROL_RADIUS = 1000

# Factions des sites abandonnes : hors guerre NPC-vs-NPC. Le moteur cible une
# FACTION, jamais un POI isole : sans cette exemption, la mine starter se fait
# raser par les factions du roster avant la premiere visite du joueur.
_WAR_EXEMPT = ("Alien",)

# ---------------------------------------------------------------------------
# Pools _PoiGroupsConfig : un par faction. Le prefab est un petit poste de
# la faction — les gros prefabs échouent au placement (vécu 09/11 : bases
# « Placing FAILED after 2001 max iterations »).
# ---------------------------------------------------------------------------
_POOL_PREFABS = {
    "Zirax": "BAO_ZiraxDefenseT1",
    "Kriel": "BAO_KrielBeacon",
    "Warlord": "BAO_WarlordPromethiumA",
    "Pirates": "BAO_PiratesDefense1",
    "TheLegacy": "BA_LegacyHelixT1",
    "Polaris": "BA_PolarisSecurity1",
    "Talon": "BA_TalonArid_1",
    "Farr": "BAO_FarrRefuelingStation",
    "UCH": "BAO_UCH-Outpost42",
    "Wastelanders": "BAO_WastelandersCarrier",
    "Colonists": "Eden_TSO_Colonists1",
    "ARC": "BAO_ARCDeltaStation",
    "Xenu": "BAO_XenuDefenseT1",
    "Rados": "BAO_RadosRepairStation",
    "Epsilon": "BA_EpsilonAdvOutpost",
    "Ghyst": "BAO_GhystDefenseT1",
    "Serdu": "BAO_SerduChapel",
    "Abyssal": "BAO_AbyssalSmallScience",
    "Alien": "BA_AlienTower1",
    "Tesch": "BAO_TeschNodeT1a",
    "Trader": "BA_TraderDefenseT1",
}


# ---------------------------------------------------------------------------
# RESSOURCES RARES : régime de Starter_Dread (RandomResources entièrement
# commenté) appliqué au sol, la ressource passant dans des POI « mines »
# gardés (`SpawnResource` autour du POI, `IsImportant` pour qu'ils existent
# toujours). Analyse des 4 interrupteurs de Dread : RandomResources vide,
# AsteroidResources vide (espace), 0 `SpawnResource` actif sur ses POI ;
# `terrain.ecf` sans matériaux `*Resource` = cosmétique seulement (7
# playfields RE2 ont des gisements sans ce matériau).
# Repli : RARE_RESOURCES = False / MINE_POIS = False (0 edit).
# ---------------------------------------------------------------------------
RARE_RESOURCES = True
RARE_RESOURCES_KEEP_MOONS = False    # zéro gisement PARTOUT, lunes comprises
MINE_POIS = True
_MINE_ORES = ("IronResource:1-3", "CopperResource:1-2", "CobaltResource:1-2")
_MINE_ORES_HOSTILE = _MINE_ORES + ("NeodymiumResource:1-2",)
# Mine « starter » : garantie, proche du START et sans drones. Sans elle, un
# playfield sans gisement est un mur pour la premiere heure (le PDA de depart
# n'explique pas que le minerai est dans les POI).
STARTER_MINE = True
# `Faction: None` rendait les creatures du prefab NEUTRES : elles n'attaquaient
# plus, meme en les touchant (vecu 11/11). La vanille declare pour ce prefab
# `GroupName: AbandonedMine` + `Faction: Alien` (« Use for Dungeons and
# abandoned POI ») : la faction du POI est heritee par ses PNJ. Meme prefab,
# meme faction.
# TOURELLES : le prefab source porte 6 `SentryGun03` qui tiraient malgre
# `InitPower: false` (vecu 12/11) — le courant ne gate pas les devices d'un
# POI. La mine starter utilise donc une COPIE sans tourelles (`RE2FR-` pour
# la tracer) ; l'original reste pour les mines Pirates et Alien.
_STARTER_MINE_SRC = "BA_AbandonedMine"
_STARTER_MINE = ("ConflictStarterMine",
                 "RE2FR-BA_AbandonedMine-NoTurrets", "Alien", False)
# Piste jouee a l'entree de la mine starter (`Key: Music`). Doit appartenir a
# la liste embarquee du jeu (bundles Unity) : pas de fichier perso possible par
# cette cle. VIDE = propriete non emise : c'est l'etat de test de l'emetteur
# audio `.decals` (son .ogg perso), sinon les deux pistes se superposent et on
# ne sait pas laquelle joue.
STARTER_MINE_MUSIC = "Tempest"
_STARTER_ORES = ("IronResource:1-3", "CopperResource:1-2")
# Mines hostiles : plus de drones que les alliees (le raider doit rapporter).
# RegenAfter est en MINUTES de TEMPS DE JEU (colonne `gametime`, ulong) :
# 4 320 = 72 h, la politique de `core/regen_policy.py` (le minerai ne vient
# que des POI : sans cycle, la progression s'arrete).
_MINE_DEFENSE = {True: {"prob": 0.6, "drones": (3, 5), "reserve": 6,
                        "regen": 4320},
                 False: {"prob": 0.4, "drones": (2, 3), "reserve": 4,
                         "regen": 4320}}
_MINE_FALLBACK = "BA_CivilMiningHub"
_MINE_PREFABS = {
    "Zirax": "BA_CivilMiningHub",
    "Kriel": "BA_CivilExcavationSite",
    "Warlord": "BAO_WarlordPentaxidMine",
    "Pirates": "BA_AbandonedMine",
    "TheLegacy": "BAJ_DestroyedMiningTower",
    "Polaris": "BAO_PolarisAsteroidMining",
    "Talon": "BA_TalonMiningCamp02",
    "Farr": "BA_CivilMiningHub",
    "UCH": "BA_CivilExcavationSite",
    "Wastelanders": "BA_AbandonedExcavationSite",
    "Colonists": "R2BA_ColonistDecoMine01",
    "ARC": "BAO_ARCMiningOutpost",
    "Xenu": "BA_CivilMiningHub",
    "Rados": "RE2_BAO_RadosMineT1_1",
    "Epsilon": "BA_CivilExcavationSite",
    "Ghyst": "BA_GhystCoreMining",
    "Serdu": "BA_CivilMiningHub",
    "Abyssal": "BA_CivilExcavationSite",
    "Alien": "BA_AbandonedMine",
    "Tesch": "BA_CivilMiningHub",
    "Trader": "BA_CivilMiningHub",
}


def _mine_pool(faction: str) -> str:
    return "Conflict" + faction + "Mines"


def ensure_starter_mine_prefab(scenario: Path, apply: bool = False) -> int:
    """Cree la copie sans tourelles du prefab de la mine starter (idempotent :
    ne touche rien si la copie existe). Retourne le nombre de blocs retires,
    ou -1 si la source manque."""
    src = Path(scenario) / "Prefabs" / (_STARTER_MINE_SRC + ".epb")
    dst = Path(scenario) / "Prefabs" / (_STARTER_MINE[1] + ".epb")
    if dst.is_file():
        return 0
    if not src.is_file():
        return -1
    # la lecture par blocs s'arrete apres les uint32 : la copie conserve le
    # reste du flux (devices, spawners) octet pour octet
    from core.epb_blueprint import EpbBlueprint
    ecf = [Path(scenario) / "Content" / "Configuration" / "BlocksConfig.ecf"]
    bp = EpbBlueprint(src, ecf).parse()
    tourelles = {b.block_id for b in bp.blocks
                 if re.search(r"(?i)sentry|turret",
                              bp.block_name(b.block_id))}
    n = sum(1 for b in bp.blocks if b.block_id in tourelles)
    if apply:
        if tourelles:
            bp.remove_ids(tourelles)
        bp.path = dst
        bp.save(backup=False)
    return n


def mine_prefabs_manquants(scenario: Path) -> list:
    """Prefabs de mine absents du scenario (un pool sans .epb ne place RIEN)."""
    pre = Path(scenario) / "Prefabs"
    return sorted({p for _, p, _, _ in _mine_groups()
                   if not (pre / (p + ".epb")).is_file()})


def _mine_groups() -> tuple:
    """(GroupName, prefab, faction, hostile) des pools « mines », plus la
    mine starter quand elle est active."""
    out = tuple((_mine_pool(f), _MINE_PREFABS.get(f, _MINE_FALLBACK), f, h)
                for f, _, h in _active_factions())
    return out + ((_STARTER_MINE,) if STARTER_MINE else ())


def _poi_groups() -> tuple:
    """(GroupName, prefab, faction, hostile) des factions actives."""
    return tuple((_pool(f), _POOL_PREFABS[f], f, h)
                 for f, _, h in _active_factions())


def _all_groups() -> tuple:
    """Bases + mines : ce que `_PoiGroupsConfig.yaml` doit déclarer."""
    return _poi_groups() + (_mine_groups() if MINE_POIS else ())


def missing_pool_prefabs(scenario: Path) -> list:
    """(faction, prefab) dont le .epb manque dans Prefabs/ du scénario."""
    pre = scenario / "Prefabs"
    return [(f, p) for _, p, f, _ in _poi_groups()
            if not (pre / (p + ".epb")).is_file()]


def _poi_group_block(gname: str, prefab: str, faction: str, hostile: bool) -> str:
    """`InitPower: false` pour la SEULE mine starter : ses 6 blocs
    `SentryGun03` tirent des qu'elle passe en faction Alien (vecu 11/11) et
    rendent le POI inabordable en debut de partie.

    `Properties: Music` sur la mine starter egalement : la propriete joue une
    piste a l'ENTREE du POI (constate en jeu : POI -> structure ->
    playfield -> "default"). Seules les pistes embarquées du jeu sont
    acceptees (pas de fichier perso : les clips viennent des bundles)."""
    prop = ""
    if gname == _STARTER_MINE[0] and STARTER_MINE_MUSIC:
        prop = ("\n          Properties:\n"
                "            - Key: Music\n"
                "              Value: " + STARTER_MINE_MUSIC)
    return (
        "    - GroupName: " + gname + "\n"
        "      Filters:\n"
        "          BlueprintFileNames: [ " + prefab + " ]\n"
        "      Defaults:\n"
        "          Faction: " + faction + "\n"
        "          NoShieldReload: true\n"
        "          CountMinMax: [ 1, 1 ]\n"
        "          IsImportant: true\n"
        "          LevelMod: 0\n"
        "          InitPower: "
        + ("false" if gname == _STARTER_MINE[0] else "true") + "\n"
        "          DroneProb: 0.6\n"
        "          DronesMinMax: [ 3, 5 ]\n"
        "          ReserveCount: 3\n"
        "          TroopTransport: " + str(hostile).lower() + prop)


def _poi_groups_block() -> str:
    return "\n".join(_poi_group_block(*g) for g in _poi_groups())


def _declares(text: str, gname: str) -> bool:
    """Le playfield déclare-t-il ce GroupName dans ses POIs ? (toutes
    indentations : 8 espaces en standard, `   -  ` sur 2 playfields)"""
    return re.search(r"(?m)^[ \t]*-[ \t]+GroupName: " + re.escape(gname)
                     + r"[ \t]*(#.*)?$", text) is not None


# Roster par playfield : 21 bases ne peuvent PAS se placer sur une planete
# saturee (mesure 09/11 : 195 POI natifs, seules les alliees passaient).
# On tire donc 8 factions par planete et 6 par lune, de facon DETERMINISTE
# sur le nom du playfield : stable d'un run a l'autre, et toutes les
# factions existent quelque part dans la galaxie.
_ROSTER_SIZE = {"planet": 8, "moon": 6}
# Factions bleues/vertes (Factions.ecf) : au moins une par roster, sinon un
# systeme Zirax n'affiche que du rouge (vecu 02/12, EZOCM I).
_BLUE_GREEN = ("Talon", "Polaris", "UCH", "Trader")


def _playfield_kind(text: str) -> str:
    m = re.search(r"(?m)^PlayfieldType:[ \t]*(\w+)", text)
    return m.group(1).lower() if m else "planet"


def _playfield_planet_size(scenario: Path, pfname: str) -> int | None:
    """Taille MINIMALE de la planete template (`PlanetSize: SizeRange` du
    playfield_dynamic.yaml). Un template 3-4 sert aussi des instances
    taille 3 : on prend le minimum pour que le roster tienne partout."""
    path = Path(scenario) / "Playfields" / pfname / "playfield_dynamic.yaml"
    if not path.is_file():
        return None
    text, _ = read_text_raw(path)
    m = re.search(r"(?ms)^PlanetSize:\s*\n\s*SizeRange:\s*\[([^\]]+)\]",
                  text)
    if not m:
        return None
    try:
        tailles = [int(x.strip()) for x in m.group(1).split(",")]
    except ValueError:
        return None
    return min(tailles) if tailles else None


def _roster_size_for(taille: int | None, kind: str) -> int:
    cap = _ROSTER_SIZE.get(kind, 8)
    if taille is None:
        return cap
    if taille <= 2:
        return min(cap, 4)
    return cap


def _avoid_for(taille: int | None) -> dict:
    """Distances d'evitement du START : une planete taille 2 ne peut pas
    garder 8 bases a 1500 m du pod (vecu 02/12, Ioenav : 1 base sur 8).
    Taille 3+ : recette d'origine (1500/900), prouvee sur Contact Point
    Alpha (8 bases posees)."""
    if taille is not None and taille <= 2:
        return {"hostile": 500, "ally": 300}
    return _POI_AVOID


def _roster(name: str, text: str, size: int | None = None) -> tuple:
    """Factions retenues : Zirax + TOUTES les factions bleues/vertes
    disponibles (Talon, Polaris, UCH, Trader), puis le reste par tirage
    deterministe. Demande Daflo (02/12) : plus d'allies visibles sur la
    carte, pas seulement une faction bleue/verte. Sur une planete taille 2
    (roster 4), on garde Zirax + 3 bleues/vertes."""
    if size is None:
        size = _ROSTER_SIZE.get(_playfield_kind(text), 8)
    factions = list(_active_factions())
    zirax = next((f for f in factions if f[0] == "Zirax"), None)
    pool = [f for f in factions if f[0] != "Zirax"]

    def _key(entree):
        return hashlib.sha256(
            (name + "|" + entree[0]).encode("utf-8")).hexdigest()

    hasard = sorted(pool, key=_key)
    bleus = [f for f in hasard if f[0] in _BLUE_GREEN]
    autres = [f for f in hasard if f[0] not in _BLUE_GREEN]
    tete = [zirax] if zirax is not None and size > 1 else []
    choisis_bleus = bleus[:max(size - len(tete), 0)]
    reste = max(size - len(tete) - len(choisis_bleus), 0)
    picked = tete + choisis_bleus + autres[:reste]
    return tuple(sorted(picked, key=lambda f: f[0]))


def _entry_groups(text: str, name: str, size: int | None = None) -> tuple:
    """(groupe, faction, hostile) retenus pour CE playfield : groupe natif
    s'il est déjà déclaré, sinon le pool de la faction."""
    out = []
    for faction, natives, hostile in _roster(name, text, size):
        gname = next((n for n in natives if _declares(text, n)), _pool(faction))
        out.append((gname, faction, hostile))
    return tuple(out)


def _poi_entries_block(groups: tuple, style: dict,
                       avoid: dict | None = None) -> str:
    e, c = style["entry"], style["cont"]
    avoid = avoid or _POI_AVOID
    # `Discovery: False` : la base est visible sur la carte des l'arrivee
    # (comme les mines). Sans elle, le joueur ne voit que les POI natifs
    # deja decouverts et le conflit reste invisible (vecu 02/12).
    # `RegenAfter: 0` : politique 03/12 (monde fini). Le cycle court du CPA
    # est pose par `core/regen_policy.py`, jamais par la passe de conflit.
    tail = (c + "Properties:\n"
            + style["item"] + "Key: Discovery\n"
            + style["val"] + "Value: False\n"
            + style["item"] + "Key: RegenAfter\n"
            + style["val"] + "Value: 0\n")
    out = []
    # Base de drones : SANS elle, aucun drone sur la planete (les POI
    # defendus d'Arid_V2 sont poses SpawnPOINear: [R2DroneBase] et le
    # stock de drones vient de la). Dread n'en avait aucune.
    out.append(
        e + "GroupName: R2DroneBase\n"
        + c + "Faction: Zirax\n"
        + c + "FactionTerritory: [All]\n"
        + c + "IsImportant: True\n"
        + c + "CountMinMax: [ 1, 1 ]\n"
        + c + "DroneProb: 1.0\n"
        + c + "DronesMinMax: [ 8, 12 ]\n"
        + c + "ReserveCount: 12\n"
        + c + "TroopTransport: True\n"
        + c + "SpawnPOIAvoid: [START]\n"
        + c + "SpawnPOIAvoidDistance: 4000\n"
        + tail)
    for gname, faction, hostile in groups:
        dist = avoid["hostile" if hostile else "ally"]
        out.append(
            e + "GroupName: " + gname + "\n"
            + c + "Faction: " + faction + "\n"
            # La base ne revendique PAS de territoire, comme les mines : 8
            # bases par planete qui reclament bloquaient les POI natifs
            # (meme correctif que les mines le 23/11).
            + c + "Territory: False\n"
            # `[All]` contourne le filtre galactique : sans lui, le moteur
            # ignore les factions non autorisees dans le systeme (vecu 02/12,
            # EZOCM I : 4 bases sur 8). Safe ici car Territory: False ; les
            # homeworlds sont exclus de la passe (wrapper).
            + c + "FactionTerritory: [All]\n"
            + c + "IsImportant: True\n"
            # relie la base a son stock de drones (schema GS_ConflictArid)
            + c + "DroneBaseSetup: "
            + _FACTION_DRONE_SETUP.get(faction, "DroneBaseSetup") + "\n"
            + c + "CountMinMax: [ 1, 1 ]\n"
            + c + "DroneProb: 1.0\n"
            + c + "DronesMinMax: [ 6, 10 ]\n"
            + c + "ReserveCount: 10\n"
            + c + "TroopTransport: " + str(hostile).lower() + "\n"
            + c + "SpawnPOIAvoid: [START]\n"
            + c + "SpawnPOIAvoidDistance: " + str(dist) + "\n"
            + tail)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# PlanetVessels : (Name, Faction, DistToGround, drone escorte, vitesse)
# L'ancre n'est plus figée : c'est le groupe de la faction retenu pour le
# playfield (natif ou pool), sinon le patrouilleur visait un POI absent.
# ---------------------------------------------------------------------------
# Prefabs du JEU et drones de la vanille : les anciens noms RE2
# (`R2PV_ZiraxCutter01`, `R2OPV_PolarisCutter01`, `ROPV_*`,
# `OPV_ARCBronco` + escorte `DroneHoverZiraxLaser`) n'existent pas dans
# Frontier-FR (vecu 03/12 : ~600 references mortes, invisibles au prelaunch).
_VESSELS = (
    ("OPV_ZiraxCorvette3C", "Zirax", 300, "DroneSmallZiraxMinigun", 20),
    ("OPV_PolarisCorvetteKF762", "Polaris", 200, "DroneSmallPolarisLaser", 12),
    ("OPV_KrielAccipiter", "Kriel", 300, "DroneSmallFast01Rocket", 14),
    ("OPV_WarlordPhoenix", "Warlord", 300, "DroneSmallFast01Minigun", 14),
    ("OPV_PiratesDreadmaw", "Pirates", 300, "DroneSmallFast01Rocket", 14),
    ("OPV_LegacyInfectorO", "TheLegacy", 300, "DroneSmallFast01Rocket", 12),
    ("OPVs_TalonarModScoutPlayer", "Talon", 200, "DroneSmallFast01Minigun", 12),
    ("OPV_FarrGuardian", "Farr", 200, "DroneSmallFast01Minigun", 12),
    ("OPV_UCHDestroyer", "UCH", 200, "DroneSmallFast01Minigun", 12),
    ("OPV_WastelandersEnforcer", "Wastelanders", 200, "DroneSmallFast01Minigun", 12),
    ("OPV_ColonistsJLNMAC", "Colonists", 200, "DroneSmallFast01Minigun", 12),
    ("OPV_ARCSlayer", "ARC", 200, "DroneSmallFast01Minigun", 12),
)

# Arrivee differee (secondes) : factions d'embuscade (levier vanilla
# `PauseTimeOnStart`, 0 usage dans Frontier avant le 03/12).
_VESSEL_PAUSE = {"Warlord": "60", "ARC": "90"}

# patrouilleurs de l'extension total war (voir TOTAL_WAR)
_VESSELS_EXTRA = (
    ("PV_EpsilonPatrolVessel1", "Epsilon", 250, "DroneSmallFast01Minigun", 13),
    ("PV_GhystPatrolVessel3", "Ghyst", 250, "DroneSmallFast01Rocket", 13),
    ("PV_SerduCutterT2", "Serdu", 250, "DroneSmallFast01Minigun", 13),
    ("OPV_TraderHeavy", "Trader", 200, "DroneSmallFast01Minigun", 11),
)

def _vessel_items(groups: tuple, prefabs=None) -> list:
    """Blocs PlanetVessels, ancrés sur le groupe retenu pour chaque faction.
    `prefabs` = noms de prefabs disponibles (scenario + vanille) : un
    patrouilleur absent n'est pas ecrit (sinon il ne spawn jamais)."""
    anchor_of = {faction: gname for gname, faction, _ in groups}
    roster = set(anchor_of)
    out = []
    for name, faction, dist, drone, speed in _active_vessels():
        if faction not in roster:
            continue
        if prefabs is not None and name not in prefabs:
            continue
        anchor = anchor_of.get(faction, _pool(faction))
        # `PauseTimeOnStart` (secondes) : arrivee differee des patrouilleurs
        # d'embuscade (levier vanilla, 0 usage dans Frontier).
        pause = _VESSEL_PAUSE.get(faction)
        out.append(
            "              - Name: " + name + "\n"
            "                Faction: " + faction + "\n"
            "                CountMinMax: [1, 1]\n"
            "                FixedMaxSpeed: " + str(speed) + "\n"
            + ("                PauseTimeOnStart: " + pause + "\n"
               if pause else "")
            + "                DelayBetweenRespawn: 1200\n"
            "                DelayBeforeSelfDestruction: 1200\n"
            "                IsRespawnAfterDestruction: False\n"
            "                RangePatrolTask:\n"
            "                  POINameAsPositionRef: [" + anchor + "]\n"
            "                  Radius: " + str(_PATROL_RADIUS) + "\n"
            "                  DistToGround: " + str(dist) + "\n"
            "                Properties:\n"
            "                  - Key: Discovery\n"
            "                    Value: False\n"
            "                Stock:\n"
            "                  - Name: " + drone + "\n"
            "                    Amount: 4\n"
            "                    Type: FighterDrone\n")
    return out


def _fix_patrol_tasks(block: str) -> str:
    """`Radius` n'existe QUE sur `RangePatrolTask`. Poses sur `ImmobileTask`
    (AITask+Immobile n'a pas cette propriete), le moteur leve une
    YamlException et REFUSE le playfield (`vecu 12/11 : crash au chargement`).
    Ici : on retire tout `Radius` errone sous `ImmobileTask`, et on pose
    `Radius: _PATROL_RADIUS` apres `POINameAsPositionRef` d'un
    `RangePatrolTask` — sans lui, la patrouille est a l'echelle de la
    PLANETE (commentaire vanille) et le vaisseau vient au-dessus du spawn."""
    lignes, out, i = block.split("\n"), [], 0
    while i < len(lignes):
        ligne = lignes[i]
        out.append(ligne)
        m = re.match(r"( *)ImmobileTask:\s*$", ligne)
        if m:
            ind, i = len(m.group(1)), i + 1
            while i < len(lignes):
                sub = lignes[i]
                if sub.strip() and len(sub) - len(sub.lstrip()) <= ind:
                    break
                if not re.match(r"\s+Radius: \d+\s*$", sub):
                    out.append(sub)
                i += 1
            continue
        m = re.match(r"( *)RangePatrolTask:\s*$", ligne)
        if m:
            ind, i, corps = len(m.group(1)), i + 1, []
            while i < len(lignes):
                sub = lignes[i]
                if sub.strip() and len(sub) - len(sub.lstrip()) <= ind:
                    break
                corps.append(sub)
                i += 1
            if not any(re.match(r"\s+Radius: \d+\s*$", c) for c in corps):
                for k, c in enumerate(corps):
                    if "POINameAsPositionRef:" in c:
                        pad = re.match(r"(\s+)", c).group(1)
                        corps.insert(k + 1,
                                     pad + "Radius: " + str(_PATROL_RADIUS))
                        break
            out.extend(corps)
            continue
        i += 1
    return "\n".join(out)


_RETIRED_VESSELS = (
    "CV_KrielAccipiter", "CV_WarlordHoplite", "OPV_PiratesCorvetteT1A",
    "OPV_LegacyDecimator", "CV_TalonArGuardian", "Eden_OPV_FarrHQ1",
    "CV_UCH001Hyperion", "CV_ArcBronco", "R2OPV_PolarisCorvette01",
    # prefabs RE2 du modele d'origine, absents de Frontier-FR (03/12)
    "R2PV_ZiraxCutter01", "R2OPV_PolarisCutter01", "ROPV_KrielAccipiter",
    "ROPV_WarlordPhoenix", "ROPV_PiratesDreadmaw", "R2OPV_LegacyInfector01",
    "ROPV_FarrGuardian", "OPV_ARCBronco",
    # extension total war
    "PV_EpsilonPatrolVessel1", "PV_GhystPatrolVessel3",
    "PV_SerduCutterT2", "OPV_TraderHeavy",
)

# ---------------------------------------------------------------------------
# Patrouilles de drones : STYLE RE2 (RealmEngine/RE2 n'utilise ni Name: ni
# Faction: dans DroneSpawning — verifie sur 173 playfields : seules nos
# propres entrees en avaient). Le type de drone vient du Stock du groupe
# DroneBaseSetup du playfield. Les 4 secteurs couvrent la planete, comme
# Desert/playfield_static (reference native).
# ---------------------------------------------------------------------------
# Aucune zone au centre : le joueur apparait vers (0,0). Les deux zones les
# plus proches (2500 et 0) posaient des drones AU-DESSUS du START (vecu 11/11).
# Le plus proche est maintenant a 6000 - 2500 = 3,5 km du point de depart.
_DRONE_PATROLS = (
    ("[ 6, 10 ]", 6000, 2500),
    ("[ 6, 10 ]", -6000, 2500),
    ("[ 5, 8 ]", 9000, 2500),
    ("[ 5, 8 ]", -9000, 2500),
)


def _spawn_entries() -> list:
    out = []
    for minmax, center_x, radius in _DRONE_PATROLS:
        out.append("        - DronesMinMax: " + minmax + "\n"
                   "          CenterX: " + str(center_x) + "\n"
                   "          Radius: " + str(radius) + "\n")
    return out


# Playfields exclus du périmètre automatique (tous les `PlayfieldType:
# Planet` sont pris par défaut). Utile pour écarter un cas cassé.
CONFLICT_SKIP: set = set()
# Système Sol (arc Reconstruction de la Terre) : système SÛR par conception
# (aucun POI hostile, `DroneProb: 0`, `BaseAttackCount: 0`, gisements dans
# le sol). Les passes de conflit y ajoutaient bases/drones et retiraient
# les gisements (vécu 01/12 : 29 playfields vidés) : exclus par préfixe.
CONFLICT_SKIP_PREFIXES: tuple = ("Sol_",)


def _surface_yaml(scenario: Path, name: str) -> Path:
    """Fichier POIs d'un playfield de surface : `playfield_static.yaml`, sinon
    `playfield.yaml` (legacy — Frontier-FR : 3 playfields Planet/Moon n'ont que
    celui-la, vecu 23/11)."""
    d = Path(scenario) / "Playfields" / name
    st = d / "playfield_static.yaml"
    return st if st.is_file() else d / "playfield.yaml"


def conflict_playfields(scenario: Path) -> list:
    """Playfields du scénario visés : planètes ET lunes (static ou legacy
    `playfield.yaml` dont `PlayfieldType` vaut Planet ou Moon)."""
    out = []
    for pfdir in sorted((scenario / "Playfields").glob("*")):
        name = pfdir.name
        if not pfdir.is_dir() or name.startswith(("+", ".")):
            continue
        if name.startswith(CONFLICT_SKIP_PREFIXES):
            continue
        path = _surface_yaml(scenario, name)
        if ".bak" in path.name or not path.is_file():
            continue
        try:
            text = path.read_text("utf-8", errors="replace")
        except OSError:
            continue
        if re.search(r"(?m)^PlayfieldType:[ \t]*(?:Planet|Moon)\b", text):
            out.append(name)
    return [n for n in out if n not in CONFLICT_SKIP]


# nom historique (les appels externes s'en servent encore)
planet_playfields = conflict_playfields

# NE PAS mettre DroneSetupID sur les entrees POI : sur Dread (un seul
# DroneBaseSetup generique) cela fait echouer le placement -> aucune base
# ne spawn + message d'erreur (vecu 09/11).

# Bande de niveau du playfield : pilote le niveau de TOUS les POI
# (bases comprises, sans compensation de LevelMod) et les bandes de
# vagues FactionWarfare (PlayFieldLvl1/5/10 dans FactionWarfare.ecf).
# [1,1] = starter fige au tier 1 ; [1,2] = la vanille RE2 (153 playfields).
CONFLICT_PLAYFIELD_LEVEL = (1, 2)

# --- Agressivité des drones (guerre drone vs drone) -------------------------
# Par défaut les drones ne détectent que "Player,BA,SV,HV,CV" (valeur
# documentée dans EClassConfig, ligne commentée AITarget-1 DroneDetection).
# Les jetons valides incluent NPCFighter et EnemyDrone : les ajouter fait
# que les drones des factions ennemies se ciblent entre eux.
# BISECT : cocher les jetons un par un. `()` = retour au défaut vanilla,
# état validé en jeu (0 crash) le 09/11 — c'est le point de repli.
DRONE_EXTRA_TARGETS = ("NPCFighter",)
_DRONE_VANILLA_TARGETS = "Player,BA,SV,HV,CV"
DRONE_AGGRESSION = bool(DRONE_EXTRA_TARGETS)
_DRONE_TARGETS = ",".join((_DRONE_VANILLA_TARGETS,) + DRONE_EXTRA_TARGETS)
_DRONE_ECLASSES = (
    "DroneSmallFast01Minigun", "DroneSmallFast01Rocket",
    "DroneSmallAttackBase", "DroneSmallPolarisLaser",
    "DroneBomberAttackBase", "EnemyDroneV2Plasma",
    "DroneHoverZiraxLaser", "DroneTroopsTransport",
)


# ---------------------------------------------------------------------------
# Mutateurs (texte et blocs en LF : read_text_raw normalise,
# write_text_raw convertit vers l'EOL du fichier)
# ---------------------------------------------------------------------------

def _ensure_poi_groups(pgroups_path: Path, apply: bool, store,
                       groups: tuple = None) -> int:
    """Crée / met à jour CHAQUE pool de faction, individuellement : un pool
    étranger ajouté après les nôtres n'est plus détruit (comportement
    d'avant : la queue du fichier était remplacée en bloc)."""
    text, eol = read_text_raw(pgroups_path)
    n = 0
    for g in (groups if groups is not None else _poi_groups()):
        blk = _poi_group_block(*g)
        pat = re.compile(r"(?m)^ {4}- GroupName: " + re.escape(g[0]) + r"[ \t]*$"
                         r".*?(?=^ {4}- GroupName:|\Z)", re.S)
        m = pat.search(text)
        if m is None:
            text = text.rstrip("\n") + "\n" + blk + "\n"
            n += 1
        elif m.group(0).rstrip("\n") != blk.rstrip("\n"):
            text = text[:m.start()] + blk + "\n" + text[m.end():]
            n += 1
    if n and apply:
        if store:
            store.snapshot(pgroups_path)
        write_text_raw(pgroups_path, text, eol)
    return n


def _poi_style(text: str) -> dict:
    """Prefixes d'indentation des entrées POI, LUS sur la première entrée du
    playfield : 188 fichiers utilisent `        - ` (8 espaces), 2 utilisent
    `   -  ` (3 espaces). Écrire une indentation figée déplaçait nos entrées
    hors de la liste (vécu 09/11 : EdenBarrenElder)."""
    d = {"entry": "        - ", "cont": "          ",
         "item": "            - ", "val": "              "}
    m = re.search(r"(?m)^ *POIs:[ \t]*\n[ \t]*Random:[ \t]*\n", text)
    if m is None:
        return d
    e = re.search(r"(?m)^([ \t]*-[ \t]+)GroupName:", text[m.end():])
    if e is None:
        return d
    entry = e.group(1)
    body = text[m.end() + e.end():][:2000]
    c = re.search(r"(?m)^( +)[A-Za-z]+:", body)
    cont = c.group(1) if c else " " * len(entry)
    it = re.search(r"(?m)^([ \t]*-[ \t]+)Key:", body)
    item = it.group(1) if it else " " * (len(cont) + 2) + "- "
    v = re.search(r"(?m)^( +)Value:", body)
    val = v.group(1) if v else " " * len(item)
    return {"entry": entry, "cont": cont, "item": item, "val": val}


def _poi_zone(text: str, style: dict) -> tuple:
    """(fin de l'en-tête POIs/Random, fin de la zone) ou (None, None).

    Lignes vides et commentaires entre `POIs:` et `Random:` sont toleres :
    4 playfields de Frontier-FR les portent (vecu 23/11 : Onyx,
    ContAr1a95, Story_Instance_TashVision, TemperatePlateauStory) et la
    passe les sautait en silence (0 base, 0 mine).

    Plusieurs blocs `POIs:` : on prend le DERNIER (Hothouse/MoonForest en
    portent un premier vide, puis le vrai ; le parseur retient le dernier).
    Insérer dans le premier = entrees sans effet."""
    matches = list(re.finditer(
        r"(?m)^ *POIs:[ \t]*\n(?:[ \t]*(?:#[^\n]*)?\n)*[ \t]*Random:[ \t]*\n",
        text))
    if not matches:
        return None, None
    m = matches[-1]
    indent = len(style["entry"]) - len(style["entry"].lstrip())
    # La zone s'arrete a la 1re CLE de meme niveau ou moins indentee que les
    # entrees : avec `   -  ` (3 espaces), `   FixedPlayerStart:` est a 3
    # et etait rate => nos entrees tombaient DANS FixedPlayerStart (crash
    # "Property 'GroupName' not found on type PoiData+PlayerStartData").
    end = re.search(r"(?m)^ {0,%d}[A-Za-z_]\w*:" % max(indent, 0),
                    text[m.end():])
    return m, (m.end() + end.start() if end else len(text))


def _entry_stop(style: dict) -> str:
    return (r"(?!(?:[ \t]*-[ \t]+)GroupName:| {0,%d}[A-Za-z_]\w*:)"
            % (max(len(style["cont"]) - 1, 0)))


def _entry_block_pat(style: dict, gname: str):
    """Motif d'un bloc d'entrée POI : de `- GroupName: <gname>` jusqu'à
    l'entrée suivante ou une clé moins indentée — les sous-listes
    (`- Key:` / `Value:`) sont INCLUSES, sinon leurs queues restent
    orphelines et cassent le YAML (`did not find expected key`)."""
    return re.compile(r"(?m)^" + re.escape(style["entry"]) + r"GroupName: "
                      + re.escape(gname) + r"[^\n]*\n(?:"
                      + _entry_stop(style) + r"[^\n]*\n)*")


def _zone_entry_pat(style: dict):
    """Comme `_entry_block_pat`, mais pour TOUTE entrée (le nom est capturé)."""
    return re.compile(r"(?m)^" + re.escape(style["entry"])
                      + r"GroupName: ([\w-]+)[^\n]*\n(?:"
                      + _entry_stop(style) + r"[^\n]*\n)*")


def _start_cluster_end(zone: str, style: dict, est_nous) -> int | None:
    """Fin du cluster de DÉPART : la suite d'entrées étrangères consécutives
    qui référencent START (`SpawnPOINear`/`SpawnPOIAvoid`). Insérer nos
    bases après ce cluster leur donne le premier choix de terrain sans
    tomber sur le NPE du RandomPlacer (START pas encore posé). None si le
    playfield n'a pas de cluster START."""
    fin = None
    for mo in _zone_entry_pat(style).finditer(zone):
        if est_nous(mo.group(1)):
            continue
        if re.search(r"(?:SpawnPOINear|SpawnPOIAvoid):[^\n]*\bSTART\b",
                     mo.group(0)):
            fin = mo.end()
        else:
            break
    return fin


def _remove_pois(text: str, groupnames: tuple, style: dict = None) -> tuple:
    """Retire les entrées POIs périmées (une par GroupName), dans le style
    d'indentation du playfield."""
    st = style or _poi_style(text)
    removed = 0
    for gn in groupnames:
        text, k = _entry_block_pat(st, gn).subn("", text)
        removed += k
    return text, removed


def _ensure_pois(text: str, block: str) -> tuple:
    """Insère nos entrées POIs JUSTE APRÈS le cluster de départ (les entrées
    natives qui référencent START) — jamais en tête (`SpawnPOIAvoid [START]`
    serait traité avant que START existe : NPE du RandomPlacer), jamais en
    fin de liste (elles y échouent quand le remplissage a déjà pris les
    emplacements) et jamais après la fin de section (GroupName dans
    FixedPlayerStart : crash PoiData+PlayerStartData).
    Le style d'indentation est celui du playfield, cf. `_poi_style`.
    Auto-réparation : un GroupName présent avec un texte différent est
    retiré puis réinséré."""
    style = _poi_style(text)
    entries = re.split(r"\n\n", block.rstrip("\n"))
    gnames = []
    for e in entries:
        gm = re.search(r"(?m)^" + re.escape(style["entry"])
                       + r"GroupName: ([\w-]+)$", e)
        gnames.append(gm.group(1) if gm else "?")
    m, zone_end = _poi_zone(text, style)
    if m is None:
        return text, 0
    # auto-réparation : toute occurrence de NOS entrées HORS de la zone
    # Random (ex. restée dans FixedPlayerStart => crash au chargement) est
    # retirée, puis réinsérée proprement.
    n_stray = 0
    for gname in set(gnames):
        pat = _entry_block_pat(style, gname)
        for mt in list(pat.finditer(text)):
            if m.end() <= mt.start() <= zone_end:
                continue
            text = text[:mt.start()] + text[mt.end():]
            zone_end -= mt.end() - mt.start()
            n_stray += 1
    zone = text[m.end():zone_end]
    missing = [e for e in entries if e + "\n" not in text]
    # Ordre : nos entrees doivent suivre la DERNIERE entree etrangere. Se
    # fier a « la derniere entree de la zone est a nous » rendait la passe
    # non idempotente des qu'une AUTRE de nos passes ajoutait ses entrees
    # apres (mines, 11/11 : 18 reinsertions par playfield a chaque run).
    nos = set(gnames)

    def _a_nous(gname: str) -> bool:
        """Nos entrees, toutes passes confondues : pools `Conflict*Bases`,
        `Conflict*Mines`, `ConflictStarterMine` et `R2DroneBase`. Sans ca,
        les mines (autre passe) passaient pour etrangeres et faisaient
        reclasser les bases a chaque run (18 edits/playfield, vecu 11/11)."""
        return gname in nos or gname.startswith("Conflict") \
            or gname == "R2DroneBase"

    dans_zone = [(mo.start(), mo.end(), mo.group(1))
                 for mo in _zone_entry_pat(style).finditer(zone)]
    derniere_etrangere = max(
        (p for p, _e, g in dans_zone if not _a_nous(g)), default=-1)
    premiere_notre = min(
        (p for p, _e, g in dans_zone if g in nos), default=-1)
    derniere_notre = max(
        (p for p, _e, g in dans_zone if g in nos), default=-1)
    ancre = _start_cluster_end(zone, style, _a_nous)
    if ancre is not None:
        # Nos bases vivent JUSTE APRES le cluster de depart : elles ont le
        # premier choix de terrain (sinon, en fin de liste, elles echouent
        # quand le remplissage a deja pris les emplacements — vecu 02/12,
        # 5 bases de faction non posees sur Contact Point Alpha).
        entre_deux = any(ancre < p < derniere_notre
                         for p, _e, g in dans_zone if not _a_nous(g))
        ordre_ok = premiere_notre >= ancre and not entre_deux
    else:
        ordre_ok = premiere_notre >= 0 and premiere_notre > derniere_etrangere
    if not missing and ordre_ok:
        return text, n_stray
    # Toute modification (entrée manquante OU bloc mal placé) retire et
    # réinsère le bloc ENTIER : insérer seulement les manquantes au point
    # d'ancrage séparait `R2DroneBase` des bases (vecu 02/12, Onyx).
    todo = list(zip(gnames, entries))
    text, removed = _remove_pois(text, tuple(gn for gn, _ in todo), style)
    m, zone_end = _poi_zone(text, style)
    if m is None:
        return text, removed + n_stray
    zone_content = text[m.end():zone_end]
    after = text[zone_end:]
    joined = "\n\n".join(e.rstrip("\n") for _, e in todo) + "\n\n"
    ancre = _start_cluster_end(zone_content, style, _a_nous)
    if ancre is None:
        zone_content = zone_content.rstrip("\n") + "\n\n" + joined
    else:
        zone_content = (zone_content[:ancre].rstrip("\n") + "\n\n" + joined
                        + zone_content[ancre:].lstrip("\n"))
    return (text[:m.end()] + zone_content + after,
            removed + len(todo))


# Les declarations multiples d'un meme GroupName (Biome/BiomesExcluded
# differents) sont du DESIGN vanilla (RuinsLogisticsAuxT1 x8,
# CrashedShipStarter x3) : ne JAMAIS les fusionner.

_FACTION_DRONE_SETUP = {
    "Zirax": "DroneBaseSetup", "Kriel": "DroneBaseSetupKrl",
    "Warlord": "DroneBaseSetupWar", "Pirates": "DroneBaseSetup",
    "TheLegacy": "DroneBaseSetup", "Polaris": "DroneBaseSetupPol",
    "Talon": "DroneBaseSetup", "Farr": "DroneBaseSetupFarr",
    "UCH": "DroneBaseSetup", "Wastelanders": "DroneBaseSetupWar",
    "Colonists": "DroneBaseSetupPol", "ARC": "DroneBaseSetup",
    # total war : maisons Zirax et factions restantes
    "Xenu": "DroneBaseSetup", "Rados": "DroneBaseSetup",
    "Epsilon": "DroneBaseSetupEps", "Ghyst": "DroneBaseSetup",
    "Serdu": "DroneBaseSetup", "Abyssal": "DroneBaseSetup",
    "Alien": "DroneBaseSetup", "Tesch": "DroneBaseSetup",
    "Trader": "DroneBaseSetup",
}

def _active_vessels() -> tuple:
    return _VESSELS + (_VESSELS_EXTRA if TOTAL_WAR else ())


# groupes jamais réduits par scale_poi_density : nos bases (natifs possibles
# + pools), quelle que soit la planète.
_BASE_GROUPS = frozenset(
    g for f, natives, _ in _active_factions() for g in (natives + (_pool(f),)))


def scale_poi_density(text: str, factor: float) -> tuple:
    """Réduit d'un facteur les CountMinMax des groupes POI d'origine pour
    libérer des emplacements de placement (les bases de faction, déjà à
    [1,1], ne sont pas touchées). Une déclaration = un bloc ; les
    déclarations multiples par biome gardent chacune son propre compte."""
    n = 0

    def repl(mo):
        nonlocal n
        block = mo.group(0)
        if mo.group(1) in _BASE_GROUPS:
            return block
        cm = re.search(r"CountMinMax: \[ *(\d+) *, *(\d+) *\]", block)
        if cm is None:
            return block
        lo, hi = int(cm.group(1)), int(cm.group(2))
        nlo = max(1, round(lo * factor))
        nhi = max(nlo, round(hi * factor))
        if (nlo, nhi) == (lo, hi):
            return block
        n += 1
        return block[:cm.start()] + f"CountMinMax: [ {nlo}, {nhi} ]" + block[cm.end():]

    text = re.sub(r"(?ms)^[ \t]*-[ \t]+GroupName: (\w+)[^\n]*\n"
                  r"(?:[ \t]+(?![ \t]*-)[^\n]*\n)*", repl, text)
    return text, n


SCALE_MARKER = "# conflict: scale "


def pass_scale_pois(scenario: Path, factor: float, apply: bool = False,
                    store=None, playfields=None) -> dict:
    """Réduit la densité de POIs une seule fois par playfield : un marqueur
    `# conflict: scale <f>` est écrit en tête, un playfield déjà marqué est
    sauté (avant, chaque passage réduisait encore). Les caches .bin sont
    purgés après écriture."""
    rep = {"id": "scale_pois", "factor": factor, "files": 0, "edits": 0,
           "details": []}
    for pfname in (playfields or planet_playfields(scenario)):
        path = _surface_yaml(scenario, pfname)
        if not path.is_file():
            continue
        text, eol = read_text_raw(path)
        if SCALE_MARKER in text:
            continue
        m = re.search(r"(?ms)^POIs:.*?(?=^DroneBaseSetup:)", text)
        before = re.findall(r"CountMinMax: \[ *(\d+) *, *(\d+) *\]", m.group(0)) if m else []
        text, n = scale_poi_density(text, factor)
        if not n:
            continue
        text = SCALE_MARKER + ("%g" % factor) + "\n" + text
        m = re.search(r"(?ms)^POIs:.*?(?=^DroneBaseSetup:)", text)
        after = re.findall(r"CountMinMax: \[ *(\d+) *, *(\d+) *\]", m.group(0)) if m else []
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(
            "%s : %d blocs, %d-%d -> %d-%d POIs"
            % (pfname, n, sum(int(a) for a, _ in before), sum(int(b) for _, b in before),
               sum(int(a) for a, _ in after), sum(int(b) for _, b in after)))
        if apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
            purge_playfield_cache(path)
    return rep


def _remove_vessels(text: str, names: tuple) -> tuple:
    """Retire les items de vaisseaux périmés du bloc PlanetVessels.
    L'item va de `- Name:` jusqu'à la prochaine ligne MOINS indentée : la
    borne par `^DroneSpawning:` échouait sur les playfields sans cette
    section, et le dernier vaisseau n'était jamais retiré (idempotence
    cassée, 13 playfields)."""
    removed = 0
    for name in names:
        pat = re.compile(r"(?m)^ {14}- Name: " + re.escape(name) + r"\n"
                         r"(?: {15,}[^\n]*\n)*")
        text, k = pat.subn("", text)
        removed += k
    return text, removed


# Les DEUX sous-sections sont nécessaires (vécu 09/11 soir) :
# - `Random:` liste un `GroupName` par faction : c'est LE LIEN que la clé
#   `DroneBaseSetup: <groupe>` d'une entrée POI résout. Le supprimer fait
#   disparaître les bases du playfield (vérifié en jeu).
# - `DroneBases:` porte le `DroneSetupID` moderne, seul à produire
#   réellement des drones (stock en `Amount: Infinite`, modèle GS_Akua).
# On émet donc un DroneSetupID par valeur distincte de
# _FACTION_DRONE_SETUP dans les deux sections, avec `DroneSetupID:` aussi
# sur l'entrée `Random:` (champ prévu par le schéma du moteur).
_DRONE_STOCKS = {
    "DroneBaseSetup": (
        "DroneSmallFast01Minigun", "DroneSmallFast01Rocket",
        "DroneBomberAttackBase", "EnemyDroneV2Plasma",
        "DroneTroopsTransport", "ZiraxMinigun", "ZiraxRocket"),
    "DroneBaseSetupKrl": (
        "DroneSmallFast01Rocket", "DroneSmallAttackBase",
        "DroneTroopsTransport", "AlienAssassinRed", "Hexapod"),
    "DroneBaseSetupWar": (
        "DroneSmallFast01Minigun", "DroneSmallAttackBase",
        "DroneTroopsTransport", "AssaultCyborg"),
    "DroneBaseSetupPol": (
        "DroneSmallPolarisLaser", "DroneSmallAttackBase",
        "DroneTroopsTransport", "AssaultCyborg"),
    "DroneBaseSetupFarr": (
        "DroneSmallFast01Minigun", "DroneSmallAttackBase",
        "DroneTroopsTransport"),
    "DroneBaseSetupEps": (
        "DroneSmallFast01Minigun", "DroneSmallAttackBase",
        "DroneTroopsTransport", "ZiraxMale"),
}


def _drone_type(name: str) -> str:
    # rôles documentés par Eleon (+ExampleInstance) : un Stock sans `Type:`
    # produit une unité dégénérée -> NRE en boucle au tick de sélection.
    if "TroopsTransport" in name:
        return "TroopTransport"
    return "FighterDrone" if name.startswith(("Drone", "EnemyDrone")) else "GroundTroop"


def _stock_lines(setup_id: str) -> list:
    stock = _DRONE_STOCKS.get(setup_id, _DRONE_STOCKS["DroneBaseSetup"])
    return ["              - Name: " + n + "\n"
            "                Amount: Infinite\n"
            "                Type: " + _drone_type(n) for n in stock]


def _drone_setup_block() -> str:
    # un DroneSetupID par valeur RÉFÉRENCÉE : jamais de clé POI orpheline
    ids = list(dict.fromkeys(_FACTION_DRONE_SETUP.values()))
    out = ["DroneBaseSetup:", "    DroneBases:"]
    for setup_id in ids:
        out += ["        - DroneSetupID: " + setup_id, "          Stock:"]
        out += _stock_lines(setup_id)
    out.append("    Random:")
    for setup_id in ids:
        out += ["        - GroupName: " + setup_id,
                "          DroneSetupID: " + setup_id,
                "          Difficulty: 6", "          PresetStyle: 3",
                "          Stock:"]
        out += _stock_lines(setup_id)
    return "\n".join(out) + "\n"


# Fin d'un bloc de premier niveau : prochaine clé en colonne 0.
_NEXT_TOP = r"(?=^[A-Za-z_]|\Z)"


def _ensure_drone_setup(text: str) -> tuple:
    """Installe le DroneBaseSetup complet (schema GS_ConflictArid : un
    stock par faction, relié aux POI par la clé `DroneBaseSetup:`).
    Crée la section si elle manque (géantes gazeuses) ; la sous-section
    PlanetVessels est PRÉSERVÉE ; le bloc est borné par la prochaine clé
    de niveau 0 — jamais par `DroneSpawning:` seul, sinon tout ce qui suit
    (SpawnZones, CreatureSpawning) était supprimé."""
    m = re.search(r"(?ms)^DroneBaseSetup:[ \t]*\n.*?" + _NEXT_TOP, text)
    ids = dict.fromkeys(_FACTION_DRONE_SETUP.values())
    typed = "                Amount: Infinite\n                Type: "
    if m is None:
        anchor = re.search(r"(?m)^(DroneSpawning:|SpawnZones:)", text)
        pos = anchor.start() if anchor else len(text)
        head = text[:pos]
        if head and not head.endswith("\n\n"):
            head = head.rstrip("\n") + "\n\n"
        return head + _drone_setup_block() + "\n" + text[pos:], 1
    if (all("- DroneSetupID: " + s in m.group(0)
            and "- GroupName: " + s in m.group(0) for s in ids)
            and typed in m.group(0)):
        return text, 0
    pv = re.search(r"(?ms)^    PlanetVessels:.*?(?=^[A-Za-z_]|\Z)", m.group(0))
    keep = ("\n" + pv.group(0).rstrip("\n") + "\n") if pv else "\n"
    return text[:m.start()] + _drone_setup_block() + keep + text[m.end():], 1


def _ensure_vessels(text: str, items: list) -> tuple:
    """Ajoute au bloc PlanetVessels les vaisseaux absents ET repointe l'ancre
    des vaisseaux existants vers le groupe retenu pour leur faction (sinon
    un patrouilleur garde une ancre morte d'un playfield voisin).
    Crée PlanetVessels au besoin, sans exiger DroneSpawning."""
    n = 0
    pending = []
    for it in items:
        m = re.search(r"(?m)^ +- Name: ([A-Za-z0-9_]+)", it)
        anchor = re.search(r"POINameAsPositionRef: \[(\w+)\]", it)
        if not m or not anchor:
            continue
        name, want = m.group(1), anchor.group(1)
        # un playfield peut declarer PLUSIEURS fois le meme vaisseau (un
        # ImmobileTask qui garde la base + un RangePatrolTask qui patrouille) :
        # traiter toutes les occurrences, sinon le second garde son etat.
        blocks = list(re.finditer(r"(?m)^ +- Name: " + re.escape(name)
                                  + r"[ \t]*$.*?(?=^ +- Name: |^[A-Za-z_]|\Z)",
                                  text, re.S))
        if not blocks:
            pending.append(it)
            continue
        for blk in reversed(blocks):
            fixed = re.sub(r"POINameAsPositionRef: \[\w+\]",
                           "POINameAsPositionRef: [" + want + "]",
                           blk.group(0))
            fixed = _fix_patrol_tasks(fixed)
            if fixed != blk.group(0):
                text = text[:blk.start()] + fixed + text[blk.end():]
                n += 1
    if not pending:
        return text, n
    joined = "\n".join(it.rstrip("\n") for it in pending) + "\n"
    m = re.search(r"(?ms)^    PlanetVessels:.*?" + _NEXT_TOP, text)
    if m is not None:
        return text[:m.end()].rstrip("\n") + "\n" + joined + text[m.end():], n + len(pending)
    db = re.search(r"(?ms)^DroneBaseSetup:[ \t]*\n.*?" + _NEXT_TOP, text)
    if db is None:
        return text, n
    block = "    PlanetVessels:\n" + joined
    return text[:db.end()].rstrip("\n") + "\n" + block + text[db.end():], n + len(pending)


def _ensure_playfield_level(text: str, level: tuple = CONFLICT_PLAYFIELD_LEVEL) -> tuple:
    """Fixe PlayfieldLevelOverride (playfield_dynamic.yaml). Niveau de tous
    les POI + bandes d'escalade FactionWarfare. Idempotent."""
    lo, hi = level
    pat = re.compile(r"(?m)^PlayfieldLevelOverride:[ \t]*\[[ \t]*\d+[ \t]*,[ \t]*\d+[ \t]*\]")
    if pat.search(text) is None:
        return text, 0
    new = pat.sub("PlayfieldLevelOverride: [%d,%d]" % (lo, hi), text, count=1)
    return (new, 1) if new != text else (text, 0)


def _ensure_spawn_entries(text: str, entries: list) -> tuple:
    """Le pass POSSÈDE le bloc DroneSpawning > Random : toute entrée de
    patrouille (DronesMinMax: ou Name:) est remplacée par le jeu courant —
    sinon les anciennes valeurs s'empilent à chaque changement de densité.
    Le bloc est borné par la prochaine clé de niveau 0 : les sections
    suivantes (SpawnZones, CreatureSpawning) sont préservées. La borne
    était avant le premier commentaire `#`, donc tout ce qui suivait
    DroneSpawning sans commentaire était écrasé (vécu 09/11 : 8 playfields
    ont perdu SpawnZones/SpawnRateZones/CreatureSpawning)."""
    m = re.search(r"(?m)^DroneSpawning:[ \t]*\n[ \t]*Random:[ \t]*\n", text)
    if m is None:
        return text, 0
    end = re.search(r"(?m)^[A-Za-z_]\w*:", text[m.end():])
    body_end = m.end() + end.start() if end else len(text)
    head, body, tail = text[:m.end()], text[m.end():body_end], text[body_end:]
    ours = tuple(e.rstrip("\n") for e in entries)
    kept, dropped = [], 0
    for blk in re.findall(
            r"(?ms)^[ \t]*-[ \t]+(?:DronesMinMax|Name):[^\n]*\n"
            r"(?:[ \t]+(?![ \t]*-)[^\n]*\n)*", body):
        body = body.replace(blk, "", 1)
        if blk.rstrip("\n") in ours:
            kept.append(blk.rstrip("\n"))
        else:
            dropped += 1
    missing = [e for e in entries if e.rstrip("\n") not in kept]
    if not missing and not dropped:
        return text, 0
    content = kept + [e.rstrip("\n") for e in missing]
    return head + "\n\n".join(content) + "\n\n" + tail, max(len(missing) + dropped, 1)


def _is_planet_drone(name: str) -> bool:
    """Drones PLANÉTAIRES visés par la passe : tout nom contenant Drone
    sauf les drones joueur, spatiaux, gabarits/tests et modules de
    vaisseau (BA_/CV_ClusterDrone).

    Les TRANSPORTS DE TROUPES sont exclus (vecu 10/12/2026) : leur
    `DroneType: TroopsTransportDrone` dépose les soldats puis doit
    repartir ; le capteur de ciblage qu'on leur activait (la vanille le
    laisse COMMENTE sur ces classes) les faisait rester au-dessus de la
    base en oscillant de 1-2 m, l'attaque ne se terminait jamais, le
    compteur `ongoing` du moteur restait bloqué et les raids suivants
    étaient refusés (« BA attack: not attacking as there is an ongoing
    attack (allowed=1, ongoing=2) »)."""
    if "Drone" not in name:
        return False
    if "Space" in name or "PlayerDrone" in name:
        return False
    if "Template" in name or "Test" in name or "ClusterDrone" in name:
        return False
    if "TroopsTransport" in name or "TroopTransport" in name:
        return False
    return True


def _ensure_drone_targets(text: str) -> tuple:
    """Étend la liste de cibles de TOUS les drones planétaires
    (EClassConfig) à NPCFighter et EnemyDrone : sans ça les drones
    n'attaquent que le joueur et ses vaisseaux, jamais ceux d'une faction
    ennemie. Idempotent ; les alias `Ref:` héritent et sont ignorés."""
    n = 0
    out = []
    pos = 0
    for m in re.finditer(r"(?ms)^\{ *\+?Entity Name: *([A-Za-z0-9_]+)[^\n]*\n.*?^\}",
                         text):
        name = m.group(1)
        blk = m.group(0)
        if not _is_planet_drone(name) or re.search(r"^\{ *Entity Name:.*Ref:", blk):
            continue
        # idempotence : ligne ACTIVE déjà à la valeur voulue
        line = ('AITarget-1: DroneDetection, param1: "' + _DRONE_TARGETS
                + '", param2: EntityShipSV')
        if re.search(r"(?m)^ *" + re.escape(line) + r"\s*$", blk):
            continue
        at = re.search(r"(?m)^( *)AITarget-1: DroneDetection.*$", blk)
        if at:
            new = blk[:at.start()] + at.group(1) + line + blk[at.end():]
        else:
            anchor = re.search(r"(?m)^( *)#? *AITask-\d+:.*$", blk)
            if anchor is not None:
                ind = anchor.group(1) or "  "
                new = blk[:anchor.end()] + "\n" + ind + line + blk[anchor.end():]
            else:
                new = blk.replace("\n", "\n  " + line + "\n", 1)
        out.append(text[pos:m.start()])
        out.append(new)
        pos = m.end()
        n += 1
    out.append(text[pos:])
    return "".join(out), n


# Factions hostiles (Factions.ecf Unfriendly: true) qui doivent figurer
# dans la réputation INITIALE du joueur. Absentes de la table "Human:1",
# elles retombent sur le défaut moteur et leurs drones ignorent le joueur
# (vécu 09/11 : drones TheLegacy inoffensifs alors que Zirax, listé à 0,
# attaque normalement).
_HOSTILE_FACTIONS = ("TheLegacy", "Kriel", "Warlord", "Alien",
                     "Serdu", "Abyssal", "Xenu", "Rados", "Epsilon", "Ghyst")


def pass_hostile_reputation(scenario: Path, apply: bool = False, store=None) -> dict:
    """CF.3 : garantit que chaque faction hostile a une réputation
    initiale explicite (0, comme Zirax) dans DefReputation.ecf."""
    rep = {"id": "hostile_reputation", "edits": 0, "files": 0, "details": []}
    path = scenario / "Content/Configuration/DefReputation.ecf"
    if not path.is_file():
        rep["details"].append("DefReputation.ecf absent")
        return rep
    text, eol = read_text_raw(path)
    m = re.search(r'(?ms)^\{ Reputation Name: "Human:1"(.*?)^\}', text)
    if m is None:
        rep["details"].append('bloc "Human:1" introuvable')
        return rep
    missing = [f for f in _HOSTILE_FACTIONS
               if not re.search(r"(?m)^\s+" + f + r":", m.group(1))]
    if not missing:
        return rep
    add = "".join("  " + f + ": 0\n" for f in missing)
    # insère juste avant l'accolade fermante du bloc (dernier "}" du match)
    close = text.rfind("}", m.start(), m.end())
    text = text[:close] + add + text[close:]
    rep["files"] = 1
    rep["edits"] = len(missing)
    rep["details"].append("réputation hostile ajoutée : " + ", ".join(missing))
    if apply:
        if store:
            store.snapshot(path)
        write_text_raw(path, text, eol)
    return rep


# NPC référencés par des spawners de prefabs RE2 mais ABSENTS de
# l'EClassConfig de RE2-FR : le jeu logue « Spawner NPC X not found -
# cannot calc value » (40x sur Dread) et ces entités fantômes font
# échouer la sérialisation du playfield (« Exception on playfield »).
# Alias vers l'EClass existant le plus proche.
_NPC_ALIASES = {"MechanoidMinigun": "Mechanoid", "MechanoidFlak": "Mechanoid",
                "MechanoidRocket": "Mechanoid"}


def _ensure_npc_aliases(text: str) -> tuple:
    """Ajoute les alias d'EClass manquants (Ref vers un EClass existant).
    Idempotent. Sans la classe Ref dans CE scenario, l'alias serait aussi
    injouable que le nom d'origine : il n'est pas ajoute."""
    def declare(nom: str) -> bool:
        return bool(re.search(r"(?m)^\{ *\+?Entity Name: *" + nom + r"\b",
                              text))

    missing = [(n, t) for n, t in _NPC_ALIASES.items()
               if not declare(n) and declare(t)]
    if not missing:
        return text, 0
    add = "".join("{ Entity Name: " + n + ", Ref: " + t + "\n}\n" for n, t in missing)
    return text.rstrip("\n") + "\n\n" + add, len(missing)


def pass_drone_aggression(scenario: Path, apply: bool = False, store=None) -> dict:
    """CF.2 : les drones des factions ennemies se ciblent entre eux
    (EClassConfig AITarget : + NPCFighter,EnemyDrone)."""
    rep = {"id": "drone_aggression", "edits": 0, "files": 0, "details": []}
    path = scenario / "Content/Configuration/EClassConfig.ecf"
    if not path.is_file():
        rep["details"].append("EClassConfig.ecf absent")
        return rep
    text, eol = read_text_raw(path)
    if not DRONE_AGGRESSION:
        # retour aux 5 types vanilla, param2 PRESERVE (sinon NRE au save)
        pat = (r'(?m)^( *)AITarget-1: DroneDetection, param1: "[^"]*"'
               r'(.*)$')
        text, k = re.subn(
            pat, lambda m: (m.group(1) + 'AITarget-1: DroneDetection, '
                            'param1: "' + _DRONE_VANILLA_TARGETS + '"'
                            + m.group(2)), text)
        if k and apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
        if k:
            rep["files"] = 1
            rep["edits"] = k
            rep["details"].append(f"extension cibles drones RETIREE ({k} entites)")
        return rep
    text, n = _ensure_drone_targets(text)
    text, n2 = _ensure_npc_aliases(text)
    if n or n2:
        rep["files"] = 1
        rep["edits"] = n + n2
        if n:
            rep["details"].append(f"cibles drones etendues ({n} entites)")
        if n2:
            rep["details"].append(f"alias NPC ajoutes ({n2})")
        if apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
    return rep


def pass_faction_conflict(scenario: Path, apply: bool = False, store=None,
                          playfields=None) -> dict:
    """CF.1 : conflit de factions sur les playfields planétaires.

    Une base par faction et par playfield : groupe natif quand le playfield
    le déclare déjà, sinon le pool `Conflict<Faction>Bases`. Les
    patrouilleurs suivent le groupe retenu pour leur faction."""
    rep = {"id": "faction_conflict", "edits": 0, "files": 0, "details": []}
    prefabs = scenario_prefab_names(scenario)
    absents = [v[0] for v in _active_vessels() if v[0] not in prefabs]
    if absents:
        rep["details"].append(
            "vaisseaux ignores (prefab absent) : " + ", ".join(absents))
    pgroups_path = scenario / "Prefabs" / "_PoiGroupsConfig.yaml"
    missing = missing_pool_prefabs(scenario)
    if missing:
        rep["details"].append(
            "Prefabs manquants : "
            + ", ".join(f"{f}={p}" for f, p in missing))
        return rep
    if not pgroups_path.exists():
        rep["details"].append("_PoiGroupsConfig.yaml absent")
    else:
        k = _ensure_poi_groups(pgroups_path, apply, store)
        if k:
            rep["files"] += 1
            rep["edits"] += k
            rep["details"].append("PoiGroups : %d pools Conflict a jour" % k)
    for pfname in (playfields or planet_playfields(scenario)):
        path = _surface_yaml(scenario, pfname)
        if not path.exists():
            rep["details"].append(f"{pfname} : absent")
            continue
        text, eol = read_text_raw(path)
        if not re.search(r"(?m)^POIs:", text):
            rep["details"].append(f"{pfname} : sans bloc POIs (ignore)")
            continue
        taille = _playfield_planet_size(scenario, pfname)
        size = _roster_size_for(taille, _playfield_kind(text))
        avoid = _avoid_for(taille)
        groups = _entry_groups(text, pfname, size)
        before_keys = set(re.findall(r"(?m)^([A-Za-z_]\w*):", text))
        if len(re.findall(r"(?m)^POIs:", text)) > 1:
            rep["details"].append(
                f"{pfname} : plusieurs blocs POIs, seul le premier est traite")
        used = {g for g, _, _ in groups}
        # Retrait : UNIQUEMENT nos pools `Conflict*Bases`. Les groupes
        # natifs ne sont jamais retirés, même hors roster : ils
        # appartiennent au playfield (les retirer supprimait du contenu
        # vanilla, vécu 09/11 sur R2GhystMain).
        our_pools = {_pool(f) for f, _, _ in _active_factions()}
        retired_g = tuple(sorted(our_pools - used))
        text, k_rm = _remove_pois(text, retired_g)
        # Roster reduit (petites planetes) : retirer aussi les MINES des
        # factions sorties du roster, sinon elles restent (la passe mines
        # est bloquee par des prefabs manquants et ne les nettoie pas).
        roster_f = {f for _, f, _ in groups}
        retired_m = tuple(sorted(_mine_pool(f) for f, _, _ in _active_factions()
                                 if f not in roster_f))
        text, k_rm2 = _remove_pois(text, retired_m)
        k_rm += k_rm2
        # UN SEUL bloc pour tout le tail « conflit » : bases + mines. Deux
        # passes qui insèrent chacune leur bloc dans la même liste se
        # reclassaient mutuellement a chaque run (vecu 11/11 : 1160 edits).
        style = _poi_style(text)
        bloc = _poi_entries_block(groups, style, avoid)
        if MINE_POIS and not mine_prefabs_manquants(scenario):
            bloc += "\n" + _mine_entries_block(
                [(f, h) for _, f, h in groups], style, _start_anchor(text),
                avoid)
        text, k_move = _ensure_pois(text, bloc)
        roster = {f for _, f, _ in groups}
        retired_v = tuple(n for n in _RETIRED_VESSELS
                          if n not in {v[0] for v in _active_vessels()}) \
            + tuple(n for n, f, *_ in _active_vessels() if f not in roster)
        text, k_r = _remove_vessels(text, retired_v)
        # DroneBaseSetup AVANT les vaisseaux : ceux-ci s'y rattachent
        text, k_ds = _ensure_drone_setup(text)
        text, k_v = _ensure_vessels(text, _vessel_items(groups, prefabs))
        text, k_s = _ensure_spawn_entries(text, _spawn_entries())
        # garde-fou : aucune section de niveau 0 ne doit disparaître
        lost = sorted(before_keys - set(re.findall(r"(?m)^([A-Za-z_]\w*):", text)))
        if lost:
            rep["details"].append(
                f"{pfname} : ABANDON (sections perdues : {', '.join(lost)})")
            continue
        n = k_rm + k_move + k_r + k_v + k_s + k_ds
        if n and apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
            purge_playfield_cache(path)
        if n:
            rep["files"] += 1
            rep["edits"] += n
            rep["details"].append(
                f"{pfname} : pois={k_move} vaisseaux={k_v} "
                f"retires={k_rm}/{k_r} spawns={k_s} dronebase={k_ds}")
        if not re.search(r"(?m)^DroneSpawning:", text):
            rep["details"].append(
                f"{pfname} : sans DroneSpawning (pas de patrouille de drones)")
        dyn = scenario / "Playfields" / pfname / "playfield_dynamic.yaml"
        if dyn.is_file():
            dtext, deol = read_text_raw(dyn)
            dtext, k_lvl = _ensure_playfield_level(dtext)
            if k_lvl:
                if apply:
                    if store:
                        store.snapshot(dyn)
                    write_text_raw(dyn, dtext, deol)
                    purge_playfield_cache(dyn)
                rep["files"] += 1
                rep["edits"] += k_lvl
                rep["details"].append(
                    f"{pfname} : PlayfieldLevelOverride -> "
                    f"[{CONFLICT_PLAYFIELD_LEVEL[0]},{CONFLICT_PLAYFIELD_LEVEL[1]}]")
    return rep


# ---------------------------------------------------------------------------
# ESPACE (space_dynamic.yaml) : schéma différent du sol. Pas de `POIs`
# ancrés sur START ni de PlanetVessels, mais :
#   DroneBaseSetup > FreeDrones   (drones spatiaux libres, par faction)
#   DroneBaseSetup > SpaceVessels (patrouilleurs spatiaux, par faction)
# `AIManPatrolFactions` = « quels POI de quelles FACTIONS je patrouille »
# (commentaire vanilla GS_Ashon2Orbit/playfield.yaml) : on y met la faction
# du bloc, comme la vanille (`UCH` -> "UCH", `Talon` -> "Talon"). Ce n'est
# PAS une liste d'ennemis : l'hostilité NPC-vs-NPC vit dans
# Factions.ecf `ForceAttack` (pass_force_attack).
# ---------------------------------------------------------------------------
_SPACE_ROSTER_SIZE = 6

# Densite des unites spatiales. Valeurs RE2 validees (roster 6, drones 4-8,
# vaisseaux 1-3). Un scenario plus lourd en structures peut les reduire via
# ces constantes (monkeypatch dans tools/_conflict_frontier.py) : c'est le
# levier CPU/AI quand les saccades apparaissent en espace.
SPACE_DRONE_COUNT = (4, 8)
SPACE_DRONE_RADIUS = (500, 4000)
SPACE_DRONE_PURSUIT = 5000
SPACE_VESSEL_COUNT = (1, 3)
SPACE_VESSEL_RADIUS = (1500, 3500)
SPACE_VESSEL_PURSUIT = 8000

# Classes du JEU (vanille), par faction. Les noms RE2 d'origine
# (`DroneSpaceZiraxLaser/Plasma`, `...PolarisBeamLaser`, `...TraderRailgun`)
# n'existent pas dans la vanille ; ecrits dans Frontier-FR faute de controle,
# le jeu ne pouvait pas les resoudre (vecu 03/12 : 494 references mortes).
_SPACE_DRONES = {
    "Zirax": ("DroneSpaceZiraxArtillery", "DroneSpaceZiraxCannon",
              "DroneSpaceZiraxRocket"),
    "Pirates": ("DroneSpacePiratesEMP", "DroneSpacePiratesSwarmRocket"),
    "Polaris": ("DroneSpacePolarisLaser", "DroneSpacePolarisLaserBolt"),
    "Kriel": ("DroneSpaceKrielRailgun",),
    "TheLegacy": ("DroneSpaceLegacyAntiProton",),
    "Trader": ("DroneSpaceTraderPlasma", "DroneSpaceTraderPlasmaRocket"),
}
# Repli des factions sans drone dedie. Un scenario ne definit pas forcement
# toutes ces classes (Frontier-FR n'a aucune classe Eden_* de RE2-FR) : on ne
# garde que celles presentes dans SON EClassConfig.
_SPACE_DRONE_BLUE = ("DroneSpacePolarisLaser", "DroneSpacePolarisLaserBolt")
_SPACE_DRONE_HOSTILE = ("DroneSpaceZiraxRocket", "DroneSpaceZiraxCannon",
                        "DroneSpaceZiraxArtillery")
_SPACE_SHIP_FALLBACK = "OPV_Cyrano"


def scenario_entity_classes(scenario: Path):
    """Classes d'entites definies par le scenario, ou None si son
    EClassConfig est absent (aucun filtrage possible)."""
    path = Path(scenario) / "Content" / "Configuration" / "EClassConfig.ecf"
    if not path.is_file():
        return None
    return set(re.findall(r"\{\s*\+?Entity Name:\s*([A-Za-z0-9_]+)",
                          read_text_raw(path)[0]))


def scenario_prefab_names(scenario: Path) -> set:
    """Prefabs disponibles pour le scenario : son dossier Prefabs + celui du
    jeu (les playfields peuvent citer les deux)."""
    roots = [Path(scenario) / "Prefabs"]
    try:
        from core.config_hygiene import BASE_CONFIG
        roots.append(Path(BASE_CONFIG).parent / "Prefabs")
    except Exception:          # pas d'install detectee : scenario seul
        pass
    return {p.stem for r in roots if r.is_dir() for p in r.glob("*.epb")}


def _space_drone_names(faction: str, classes=None) -> tuple:
    """Classes de drone a ecrire pour la faction, filtrees sur celles du
    scenario. Vide = rien a ecrire (le bloc est retire, jamais laisse mort)."""
    names = _SPACE_DRONES.get(faction)
    if not names:
        names = (_SPACE_DRONE_BLUE if faction in _BLUE_GREEN
                 else _SPACE_DRONE_HOSTILE)
    if classes is None:
        return tuple(names)
    return tuple(n for n in names if n in classes)


def space_playfields(scenario: Path) -> list:
    """Playfields spatiaux : dossiers dont le space_dynamic.yaml porte
    `PlayfieldType: Space`."""
    out = []
    for path in sorted((scenario / "Playfields").glob("*/space_dynamic.yaml")):
        name = path.parent.name
        if name.startswith(("+", ".")) or ".bak" in path.name:
            continue
        try:
            text = path.read_text("utf-8", errors="replace")
        except OSError:
            continue
        if re.search(r"(?m)^PlayfieldType:[ \t]*Space\b", text):
            out.append(name)
    return [n for n in out if n not in CONFLICT_SKIP]


def _space_roster(name: str) -> tuple:
    """6 factions par playfield spatial : Zirax + TOUTES les factions
    bleues/vertes (Talon, Polaris, UCH, Trader) + 1 tirage. Plus d'allies
    visibles en orbite (demande Daflo 02/12)."""
    factions = list(_active_factions())
    zirax = next((f for f in factions if f[0] == "Zirax"), None)
    pool = [f for f in factions if f[0] != "Zirax"]

    def _key(entree):
        return hashlib.sha256(
            (name + "|space|" + entree[0]).encode("utf-8")).hexdigest()

    hasard = sorted(pool, key=_key)
    bleus = [f for f in hasard if f[0] in _BLUE_GREEN]
    autres = [f for f in hasard if f[0] not in _BLUE_GREEN]
    tete = ([zirax] if zirax else []) + bleus
    picked = tete + autres[:max(_SPACE_ROSTER_SIZE - len(tete), 0)]
    return tuple(sorted(picked, key=lambda f: f[0]))


def _space_ship(faction: str) -> str:
    for name, fac, *_ in _active_vessels():
        if fac == faction:
            return name
    return _SPACE_SHIP_FALLBACK


def _space_drone_block(faction: str, patrol: str, classes=None):
    drones = _space_drone_names(faction, classes)
    if not drones:
        return None            # aucune classe du scenario : ne rien ecrire
    return (
        "          - Name: [" + ", ".join(drones) + "]\n"
        "            Faction: " + faction + "\n"
        "            CanNotBeControlledByMasterAI: False\n"
        "            Count: [" + ", ".join(str(x) for x in SPACE_DRONE_COUNT)
        + "]\n"
        "            Radius: [" + ", ".join(str(x) for x in SPACE_DRONE_RADIUS)
        + "]\n"
        "            Properties:\n"
        "              - Key: AIManPatrolFactions\n"
        '                Value: "' + patrol + '"\n'
        "              - Key: AIManMaxPursuitRange\n"
        "                Value: " + str(SPACE_DRONE_PURSUIT) + "\n"
        "            # conflict:auto")


def _space_vessel_block(faction: str, patrol: str, classes=None):
    drones = _space_drone_names(faction, classes)
    if not drones:
        return None
    drone = drones[0]
    # `Mission` n'accepte QUE SpacePatrol/Freighter/Immobile (ToolboxEventArgs) :
    # TheLegacy = epave en derive (rare), les autres patrouillent. Les pirates
    # recoivent `AttackCVCircleAround` (propriete lue par ContextConverter,
    # defaut 100) pour tourner autour du CV du joueur.
    immobile = faction == "TheLegacy"
    entete_mission = ("            Mission: Immobile\n"
                      "            MissionDescription:\n"
                      "              Name: Immobile\n"
                      if immobile else
                      "            Mission: SpacePatrol\n"
                      "            MissionDescription:\n")
    extra = ("              - Key: AttackCVCircleAround\n"
             "                Value: 200\n" if faction == "Pirates" else "")
    return (
        "          - Name: [" + _space_ship(faction) + "]\n"
        "            Faction: " + faction + "\n"
        "            CountMinMax: [" + ", ".join(
            str(x) for x in SPACE_VESSEL_COUNT) + "]\n"
        "            Probability: " + ("0.25" if immobile else "1") + "\n"
        "            CanNotBeControlledByMasterAI: False\n"
        "            FixedMaxSpeed: [40, 70]\n"
        + entete_mission +
        "              DelayBetweenRespawnMinMax: [3600, 3600]\n"
        "              DelayBeforeSelfDestructionMinMax: [3600, 3600]\n"
        "              IsRespawnAfterDestruction: False\n"
        "              RadiusMinMax: [" + ", ".join(
            str(x) for x in SPACE_VESSEL_RADIUS) + "]\n"
        "              Position:\n"
        "                PosXZMinMax: [300, 4000]\n"
        "                PosYMax: 2000\n"
        "            StockDescription:\n"
        "              Name: [" + drone + "]\n"
        "              AmountMinMax: [0, 0]\n"
        "              ExtraMinMax: [0, 0]\n"
        "              Type: FighterDrone\n"
        "            Properties:\n"
        "              - Key: AIManPatrolFactions\n"
        '                Value: "' + patrol + '"\n'
        "              - Key: MapDistance\n"
        "                Value: 20000\n"
        "              - Key: HudDistance\n"
        "                Value: 20000\n"
        "              - Key: AIManMaxPursuitRange\n"
        "                Value: " + str(SPACE_VESSEL_PURSUIT) + "\n"
        + extra +
        "            # conflict:auto")


def _section_end(text: str, start: int) -> int:
    """Fin d'une liste d'items : première ligne non vide/non commentaire
    moins indentée que 10 espaces."""
    pos = text.find("\n", start)
    pos = len(text) if pos < 0 else pos + 1
    for line in text[pos:].split("\n"):
        if line.strip() and not line.lstrip().startswith("#") \
                and (len(line) - len(line.lstrip())) < 10:
            break
        pos += len(line) + 1
    return min(pos, len(text))


def _ensure_space_units(text: str, roster: tuple, classes=None) -> tuple:
    """Un bloc FreeDrones et un bloc SpaceVessels par faction du roster.
    Nos blocs portent `# conflict:auto` : eux seuls sont réécrits (mise à
    jour des réglages) ; un bloc natif de la même faction reste intact.
    `classes` = classes d'entites du scenario : une faction dont aucune
    classe n'y figure ne recoit pas de bloc (et le sien est retire), sinon
    le jeu charge des noms qu'il ne peut pas resoudre.
    Analyse LIGNE À LIGNE : les regex à quantificateurs imbriqués sur ces
    sections de plusieurs milliers de lignes explosaient en backtracking."""
    factions = [f[0] for f in roster]
    debut = "          - Name: ["
    n = 0
    for anchor, maker in (("      - FreeDrones:", _space_drone_block),
                          ("        SpaceVessels:", _space_vessel_block)):
        if anchor not in text:
            continue
        pos = text.index(anchor)
        fin = _section_end(text, pos)
        lignes = text[pos:fin].split("\n")
        # découpe en blocs d'items
        blocs, cur = [], None
        for i, ln in enumerate(lignes):
            if ln.startswith(debut):
                if cur is not None:
                    blocs.append((cur, i))
                cur = i
            elif cur is not None and ln.strip() \
                    and not ln.startswith("          ") and (len(ln) - len(ln.lstrip())) < 10:
                blocs.append((cur, i))
                cur = None
        if cur is not None:
            blocs.append((cur, len(lignes)))
        # mise à jour des blocs marqués, retrait de ceux sortis du roster,
        # ajout des factions absentes
        presents, repl, add, drop = set(), [], [], []
        for a, b in blocs:
            corps = "\n".join(lignes[a:b])
            fac = re.search(r"(?m)^[ \t]+Faction: (\w+)", corps)
            if not fac or fac.group(1) not in factions:
                # blocs NATIFS d'une faction hors roster : intacts. Seuls les
                # notres (# conflict:auto) sont retires, sinon reduire le
                # roster laissait leurs unites (vecu 23/11).
                if "# conflict:auto" in corps:
                    drop.append((a, b, None))
                continue
            f = fac.group(1)
            presents.add(f)
            if "# conflict:auto" not in corps:
                continue                       # bloc natif : intact
            # patrouille les POI de SA faction (vanille)
            want = maker(f, f, classes)
            if want is None:
                drop.append((a, b, None))
            elif corps.rstrip("\n") != want.rstrip("\n"):
                repl.append((a, b, want.split("\n")))
        for f in factions:
            if f not in presents:
                want = maker(f, f, classes)
                if want is not None:
                    add.append(want.split("\n"))
        if not repl and not add and not drop:
            continue
        for a, b, want in sorted(repl + drop, key=lambda x: x[0], reverse=True):
            lignes[a:b] = want if want is not None else []
            n += 1
        if add:
            plat = []
            for w in add:
                plat.extend(w)
            while lignes and not lignes[-1].strip():
                lignes.pop()
            lignes.extend(plat)
            n += len(add)
        text = text[:pos] + "\n".join(lignes) + "\n" + text[fin:]
    return text, n


def space_patrol_drift(text: str, roster: tuple) -> int:
    """Blocs de patrouille `# conflict:auto` hors modele : faction hors
    roster, ou `AIManPatrolFactions` qui ne liste pas la faction du bloc.
    Independante de la DENSITE (drones/vaisseaux, rayons) : un profil
    allege n'est pas une derive (vecu 23/11). Les blocs natifs ne sont pas
    juges : la vanille y met volontairement des listes d'adversaires."""
    factions = {f[0] for f in roster}
    n = 0
    debut = "          - Name: ["
    for head in ("      - FreeDrones:", "        SpaceVessels:"):
        if head not in text:
            continue
        pos = text.index(head)
        fin = _section_end(text, pos)
        lignes = text[pos:fin].split("\n")
        blocs, cur = [], None
        for i, ln in enumerate(lignes):
            if ln.startswith(debut):
                if cur is not None:
                    blocs.append((cur, i))
                cur = i
            elif cur is not None and ln.strip() \
                    and not ln.startswith("          ") \
                    and (len(ln) - len(ln.lstrip())) < 10:
                blocs.append((cur, i))
                cur = None
        if cur is not None:
            blocs.append((cur, len(lignes)))
        for a, b in blocs:
            corps = "\n".join(lignes[a:b])
            if "# conflict:auto" not in corps:
                continue
            fac = re.search(r"(?m)^[ \t]+Faction: (\w+)", corps)
            if not fac:
                continue
            f = fac.group(1)
            if f not in factions:
                n += 1
                continue
            pm = re.search(r"Key: AIManPatrolFactions[^\n]*\n[ \t]*Value: "
                           r"\"?([^\"\n]*)", corps)
            listed = {x.strip() for x in pm.group(1).split(",")} if pm else set()
            if listed != {f}:
                n += 1
    return n


def pass_space_conflict(scenario: Path, apply: bool = False, store=None,
                        playfields=None) -> dict:
    """Conflit de factions dans l'ESPACE : patrouilleurs + drones spatiaux
    par faction (rotation de 6 factions par playfield)."""
    rep = {"id": "space_conflict", "edits": 0, "files": 0, "details": []}
    classes = scenario_entity_classes(scenario)
    for pfname in (playfields if playfields is not None
                   else space_playfields(scenario)):
        path = scenario / "Playfields" / pfname / "space_dynamic.yaml"
        if not path.is_file():
            continue
        text, eol = read_text_raw(path)
        if not re.search(r"(?m)^DroneBaseSetup:", text):
            rep["details"].append(f"{pfname} : sans DroneBaseSetup (ignore)")
            continue
        roster = _space_roster(pfname)
        # garde-fou : la reecriture ne doit JAMAIS perdre une entree NATIVE.
        # Comparer la longueur interdisait une correction LEGITIME plus courte
        # (passer AIManPatrolFactions des adversaires a la faction du bloc
        # raccourcit chaque entree : vecu 10/11, 1062 blocs refuses).
        # Les blocs marques `# conflict:auto` (les notres) sont exclus du
        # compte : reduire le roster les retire volontairement (vecu 23/11).
        natifs = (text.count("          - Name: [")
                  - text.count("# conflict:auto"))
        text, n = _ensure_space_units(text, roster, classes)
        if n and (text.count("          - Name: [")
                  - text.count("# conflict:auto")) < natifs:
            rep["details"].append(f"{pfname} : ABANDON (entrees natives perdues)")
            continue
        if not n:
            continue
        if apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
            purge_playfield_cache(path)
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(
            f"{pfname} : {n} blocs ({', '.join(f[0] for f in roster)})")
    return rep


# ---------------------------------------------------------------------------
# GUERRE TOTALE (Factions.ecf) : chaque faction active declare attaquer
# TOUTES les autres. Le joueur (`Eden_Defender`) n'est JAMAIS ajoute : les
# factions qui l'attaquaient deja le font encore, les autres restent neutres
# pour lui. On n'utilise pas `AttackNPC: true` (Factions.ecf:24) : il ecrase
# `ForceAttack` et son effet sur l'attaque du joueur n'est pas prouve.
# Repli : TOTAL_WAR_FORCE_ATTACK = False (0 edit).
# ---------------------------------------------------------------------------
TOTAL_WAR_FORCE_ATTACK = True


def _ecf_blocks(text: str, head: str) -> list:
    """(debut, fin) de chaque bloc `{ <head> ... }`, accolades comptees.
    LIGNE A LIGNE et lignes commentees ignorees : les blocs desactives
    (`# { Faction ...` en double dans RE2) ne doivent pas compter."""
    out, start, depth = [], None, 0
    for i, ln in enumerate(text.split("\n")):
        if ln.lstrip().startswith("#"):
            continue
        if start is None:
            if not re.match(head, ln):
                continue
            start, depth = i, ln.count("{") - ln.count("}")
            if depth <= 0:
                out.append((i, i))
                start = None
            continue
        depth += ln.count("{") - ln.count("}")
        if depth <= 0:
            out.append((start, i))
            start = None
    return out


def _faction_names(text: str) -> list:
    """Noms des blocs `{ Faction ... }` actifs, dans l'ordre du fichier."""
    lignes = text.split("\n")
    noms = []
    for a, b in _ecf_blocks(text, r"\{ *Faction Id"):
        m = re.search(r'Name: *"(\w+)"', lignes[a])
        if m:
            noms.append(m.group(1))
    return noms


def pass_force_attack(scenario: Path, apply: bool = False, store=None) -> dict:
    """CF.4 : guerre totale NPC-vs-NPC (ForceAttack symetrique).

    `_WAR_EXEMPT` : les factions des SITES ABANDONNES ne participent pas a la
    guerre. La cible d'une attaque NPC etant la FACTION et non le POI, c'est
    le seul moyen d'empecher la mine starter d'etre rasee avant l'arrivee du
    joueur (vecu 12/11 : deux factions l'ont detruite). Exempte = liste
    reduite a `Eden_Defender` : elle ne se bat qu'avec le joueur.
    """
    rep = {"id": "force_attack", "edits": 0, "files": 0, "details": []}
    path = scenario / "Content/Configuration/Factions.ecf"
    if not path.is_file():
        rep["details"].append("Factions.ecf absent")
        return rep
    text, eol = read_text_raw(path)
    lignes = text.split("\n")
    presents = _faction_names(text)
    actives = [f for f in (x[0] for x in _active_factions()) if f in presents]
    if not TOTAL_WAR_FORCE_ATTACK:
        rep["details"].append("guerre totale desactivee")
        return rep
    n = 0
    # style du fichier : RE2 ecrit ses listes SANS guillemets
    quote = '"' if re.search(r"(?m)^\s+ForceAttack: *\"", text) else ""
    for a, b in reversed(_ecf_blocks(text, r"\{ *Faction Id")):
        nm = re.search(r'Name: *"(\w+)"', lignes[a])
        nom = nm.group(1) if nm else ""
        if nom not in actives:
            continue
        ip = next((k for k in range(a, b + 1)
                   if re.match(r"\s*ForceAttack[ \t]*:", lignes[k])), None)
        if ip is None:
            ind = next((re.match(r"([ \t]+)\w", lignes[k]).group(1)
                        for k in range(a + 1, b)
                        if re.match(r"[ \t]+\w", lignes[k])), "  ")
            cur, sep, tail = [], ",", ""
        else:
            m = re.match(r"([ \t]*ForceAttack[ \t]*:)([^#]*)(.*)$", lignes[ip])
            ind = re.match(r"([ \t]*)", lignes[ip]).group(1)
            corps = m.group(2).strip().strip('"')
            sep = ", " if ", " in corps else ","
            cur = [x.strip() for x in corps.split(",") if x.strip()]
            tail = (" " + m.group(3).strip()) if m.group(3).strip() else ""
        if nom in _WAR_EXEMPT:
            # non-belligerante : ne se bat qu'avec le joueur. `Eden_Defender`
            # est la faction joueur de RE2 ; un scenario qui ne la declare pas
            # (Frontier) logue « faction with name 'Eden_Defender' not found »
            # au demarrage -> dans ce cas on retire la ligne (l'hostilite
            # joueur passe par `Unfriendly: true`).
            cible = ["Eden_Defender"] if "Eden_Defender" in presents else []
            if not cible:
                if ip is not None:
                    del lignes[ip]
                    n += 1
                    rep["details"].append(
                        nom + " : ForceAttack retiree (aucune faction joueur "
                        "declaree)")
                continue
        else:
            cible = [f for f in cur if f not in _WAR_EXEMPT]
            cible += [f for f in actives
                      if f != nom and f not in _WAR_EXEMPT
                      and f not in cible]
        if cible == cur and ip is not None:
            continue
        cibles = quote + sep.join(cible) + quote
        ligne = ind + "ForceAttack: " + cibles + tail
        if ip is None:
            lignes.insert(b, ligne)
        else:
            lignes[ip] = ligne
        n += 1
        rep["details"].append(nom + " : " + str(len(cible)) + " cible(s)")
    if not n:
        return rep
    if apply:
        if store:
            store.snapshot(path)
        write_text_raw(path, "\n".join(lignes), eol)
    rep["files"] = 1
    rep["edits"] = n
    return rep


# ---------------------------------------------------------------------------
# DEFENSES SPATIALES (FactionWarfare.ecf + space_dynamic.yaml). Une faction
# sans `FactionSettings` + `SDScenarioGroup` n'a AUCUN renfort d'espace ; les
# vagues viennent des blocs `Unit` qui portent
# `IsInGroups: "<Faction>SpaceDefense"` et `Category: BaseDefenseOrbitVessel`.
# Le gate par POI reste `SpaceDefenseOverrideDefaults: True` +
# `SpaceDefenseProbability` (doc FactionWarfare.ecf:6-8).
# Repli : SPACE_DEFENSE_ENABLED = False (0 edit).
# ---------------------------------------------------------------------------
SPACE_DEFENSE_ENABLED = True
SPACE_DEFENSE_PROB = 0.35              # part des POI de faction qui defensent
SPACE_DEFENSE_POI_PRICE = (30, 60)     # SpaceDefensePriceMinMax par POI
SD_PROB_MINMAX = (0.30, 0.60)          # SDProbabilityMin/Max (lvl 1 -> 10)
# Escalade : les factions hostiles defendent plus durement leurs POI (c'est
# la que le joueur va chercher le minerai, cf. mines gardees).
SD_PROB_MINMAX_HOSTILE = (0.50, 0.80)
SD_PRICE_MINMAX = (30, 60)             # SDPriceMin/Max des blocs CREES
SD_UNIT_COST = 40                      # CommandPointsLvl1 du vaisseau de defense
# La cle du moteur est `Category + ClassName`, SANS la faction : deux factions
# sur le meme vaisseau => ArgumentException "An item with the same key has
# already been added" au chargement (vecu 10/11 sur le repli drone commun).
# Ces OPV servent aux factions sans patrouilleur propre.
_SD_SHIP_POOL = ("OPV_Cyrano", "OPV_Hunter", "OPV_Kedge", "OPV_Zeus",
                 "OPV_GALThunderstrike", "OPV_Ragnarok", "OPV_Yggdrasil")


def _sd_unit_block(faction: str, classe: str) -> str:
    """Un vaisseau de defense par faction. `# conflict:auto` : marque nos
    blocs (les natifs des 6 factions d'origine n'en ont pas)."""
    return ("{ Element Name: Unit\n"
            "  Faction: " + faction + "\n"
            "  ClassName: " + classe + "\n"
            "  Category: BaseDefenseOrbitVessel\n"
            '  IsInGroups: "' + faction + 'SpaceDefense"\n'
            "  CommandPointsLvl1: " + str(SD_UNIT_COST) + "\n"
            "  CommandPointsPerLevel: 1\n"
            "  # conflict:auto\n"
            "}\n")


def _sd_settings_block(faction: str) -> str:
    """FactionSettings cree de zero : prix d'attaque PLANETAIRE a 0 pour ne
    pas ouvrir a la faction les vagues de base-attack existantes (« planetary
    base attack only for Talon and Zirax »), defense spatiale complete."""
    return ("{ Element Name: FactionSettings\n"
            "  Faction: " + faction + "\n"
            "  ScenarioGroup: " + faction + "\n"
            "  Lvl1MinPrice:0\n"
            "  Lvl1MaxPrice:0\n"
            "  Lvl5MinPrice:0\n"
            "  Lvl5MaxPrice:0\n"
            "  Lvl10MinPrice:0\n"
            "  Lvl10MaxPrice:0\n"
            "  SDScenarioGroup: " + faction + "SpaceDefense\n"
            "  SDProbabilityMin: " + str(_sd_prob(faction)[0]) + "\n"
            "  SDProbabilityMax: " + str(_sd_prob(faction)[1]) + "\n"
            "  SDPriceMin: " + str(SD_PRICE_MINMAX[0]) + "\n"
            "  SDPriceMax: " + str(SD_PRICE_MINMAX[1]) + "\n"
            "}\n")


def _sd_prob(faction: str) -> tuple:
    """Probabilites de defense spatiale : plus elevees pour les hostiles."""
    hostile = next((h for f, _, h in _active_factions() if f == faction), False)
    return SD_PROB_MINMAX_HOSTILE if hostile else SD_PROB_MINMAX


def _sd_settings_keys(faction: str) -> dict:
    pmin, pmax = _sd_prob(faction)
    return {"SDScenarioGroup": faction + "SpaceDefense",
            "SDProbabilityMin": str(pmin),
            "SDProbabilityMax": str(pmax),
            "SDPriceMin": str(SD_PRICE_MINMAX[0]),
            "SDPriceMax": str(SD_PRICE_MINMAX[1])}


def _ensure_sd_settings(text: str, factions: list) -> tuple:
    """Complete les `FactionSettings` existants (cles SD manquantes, probas a
    0 remontees) et cree les blocs des factions qui n'en ont pas. Les prix
    d'attaque planetaire existants ne sont pas touches."""
    lignes = text.split("\n")
    n, connues = 0, []
    for a, b in reversed(_ecf_blocks(text, r"\{ *Element Name: *FactionSettings")):
        m = next((re.match(r"\s+Faction: *(\w+)", lignes[k])
                  for k in range(a, b + 1)
                  if re.match(r"\s+Faction: *\w+", lignes[k])), None)
        if m is None:
            continue
        fac = m.group(1)
        if fac not in factions:
            continue
        connues.append(fac)
        ajout = []
        for cle, val in _sd_settings_keys(fac).items():
            ki = next((k for k in range(a, b + 1)
                       if re.match(r"\s*" + cle + r"[ \t]*:", lignes[k])), None)
            if ki is None:
                ajout.append("  " + cle + ": " + val)
            elif cle.startswith("SDProbability") and \
                    lignes[ki].split(":", 1)[1].split("#")[0].strip() != val:
                # la passe possede ces deux cles (escalade par hostilite) :
                # toute valeur differente est reecrite, donc idempotent
                lignes[ki] = "  " + cle + ": " + val
                n += 1
        if ajout:
            lignes[b:b] = ajout
            n += len(ajout)
    manque = [f for f in factions if f not in connues]
    if manque:
        text = "\n".join(lignes).rstrip("\n") + "\n" + "".join(
            _sd_settings_block(f) for f in manque)
        n += len(manque)
    else:
        text = "\n".join(lignes)
    return text, n, manque


def _ensure_sd_units(text: str, factions: list) -> tuple:
    """Un vaisseau `BaseDefenseOrbitVessel` par faction sans renfort spatial
    (le moteur choisit selon le prix demande, SDPrice). Une classe par
    faction, unique dans TOUT le fichier : la cle du dictionnaire moteur est
    `Category + ClassName`, sans la faction."""
    lignes = text.split("\n")
    used, servies, notre = set(), set(), {}
    for a, b in _ecf_blocks(text, r"\{ *Element Name: *Unit"):
        corps = lignes[a:b + 1]
        if not any("BaseDefenseOrbitVessel" in ln for ln in corps):
            continue
        classe = next((m.group(1) for ln in corps
                       if (m := re.match(r"\s*ClassName: *(\S+)", ln))), "")
        fac = next((m.group(1) for ln in corps
                    if (m := re.match(r"\s*Faction: *(\w+)", ln))), "")
        if any("# conflict:auto" in ln for ln in corps):
            if fac and classe:
                notre[fac] = (next(a + k for k, ln in enumerate(corps)
                                   if re.match(r"\s*ClassName:", ln)), classe)
        else:
            if classe:
                used.add(classe)          # classe native : intouchable
            if fac:
                servies.add(fac)
    add, noms, n = "", [], 0
    for f in factions:
        if f in servies:
            continue
        classe = _space_ship(f)
        if classe in used:
            # shortcut: une faction sans patrouilleur propre emprunte un OPV
            # du pool (cosmetique), a specialiser si le rendu gene
            classe = next((c for c in _SD_SHIP_POOL if c not in used), "")
        if not classe:
            continue
        used.add(classe)
        noms.append(f + "=" + classe)
        if f not in notre:
            add += _sd_unit_block(f, classe)
        elif notre[f][1] != classe:
            lignes[notre[f][0]] = "  ClassName: " + classe   # reparation
        else:
            continue
        n += 1
    if not n:
        return text, 0, noms
    texte = "\n".join(lignes)
    if add:
        texte = texte.rstrip("\n") + "\n" + add
    return texte, n, noms


def _ensure_poi_space_defense(text: str, factions: set) -> tuple:
    """Active la defense des POI spatiaux de faction : ceux qui portent
    `SpaceDefenseOverrideDefaults: True` ET `SpaceDefenseProbability: 0`.
    Les POI sans faction active (Eden_Wreck, Civilian, None...) sont laisses
    tels quels : ce ne sont pas des cibles defensables."""
    lignes = text.split("\n")
    deb = [i for i, ln in enumerate(lignes)
           if re.match(r"^ {0,7}- +(?:Type|Name):", ln)]
    n = 0
    for a, b in reversed(list(zip(deb, deb[1:] + [len(lignes)]))):
        corps = lignes[a:b]
        fac = next((m.group(1) for ln in corps
                    if (m := re.match(r"\s+Faction: +(\w+)", ln))), "")
        if fac not in factions:
            continue
        if not any(re.match(r"\s+SpaceDefenseOverrideDefaults: *True", ln)
                   for ln in corps):
            continue
        ip = next((a + k for k, ln in enumerate(corps)
                   if re.match(r"\s+SpaceDefenseProbability:", ln)), None)
        if ip is None or lignes[ip].split(":", 1)[1].split("#")[0].strip() \
                not in ("0", "0.0"):
            continue
        ind = re.match(r"(\s+)", lignes[ip]).group(1)
        lignes[ip] = ind + "SpaceDefenseProbability: " + str(SPACE_DEFENSE_PROB)
        if not any(re.match(ind + r"SpaceDefensePriceMinMax:", ln) for ln in corps):
            pmin, pmax = SPACE_DEFENSE_POI_PRICE
            lignes.insert(ip + 1, ind + "SpaceDefensePriceMinMax: [ " + str(pmin)
                          + ", " + str(pmax) + " ]")
        n += 1
    return "\n".join(lignes), n


def pass_space_defense(scenario: Path, apply: bool = False, store=None,
                      playfields=None) -> dict:
    """CF.5 : renforts spatiaux par faction (FactionWarfare.ecf) et gate par
    POI dans space_dynamic.yaml."""
    rep = {"id": "space_defense", "edits": 0, "files": 0, "details": []}
    if not SPACE_DEFENSE_ENABLED:
        rep["details"].append("defenses spatiales desactivees")
        return rep
    factions = [f[0] for f in _active_factions()]
    fw = scenario / "Content/Configuration/FactionWarfare.ecf"
    if not fw.is_file():
        rep["details"].append("FactionWarfare.ecf absent")
    else:
        text, eol = read_text_raw(fw)
        text, n1, _ = _ensure_sd_settings(text, factions)
        text, n2, manque = _ensure_sd_units(text, factions)
        if n1 or n2:
            if apply:
                if store:
                    store.snapshot(fw)
                write_text_raw(fw, text, eol)
            rep["files"] += 1
            rep["edits"] += n1 + n2
            rep["details"].append(
                "FactionWarfare : " + str(n1) + " cles SD, "
                + str(n2) + " factions dotees en unites")
    actives = set(factions)
    for pfname in (playfields if playfields is not None
                   else space_playfields(scenario)):
        path = scenario / "Playfields" / pfname / "space_dynamic.yaml"
        if not path.is_file():
            continue
        text, eol = read_text_raw(path)
        text, n = _ensure_poi_space_defense(text, actives)
        if not n:
            continue
        if apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
            purge_playfield_cache(path)
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(pfname + " : " + str(n) + " POI defens")
    return rep


# ---------------------------------------------------------------------------
# CF.6 : ressources rares (régime Starter_Dread) + POI « mines » gardés
# ---------------------------------------------------------------------------
def neutralize_random_resources(text: str) -> tuple:
    """Commente TOUTES les lignes actives de la section `RandomResources:`
    (zéro gisement, comme Dread). Idempotent : un 2e passage ne compte 0."""
    lignes = text.split("\n")
    debut = next((i for i, ln in enumerate(lignes)
                  if re.match(r"^RandomResources:", ln)), None)
    if debut is None:
        return text, 0
    n = 0
    for i in range(debut + 1, len(lignes)):
        ln = lignes[i]
        if re.match(r"^[A-Za-z_]", ln):        # clé de niveau 0 : fin de section
            break
        if ln.strip() and not ln.lstrip().startswith("#"):
            lignes[i] = "# " + ln
            n += 1
    return "\n".join(lignes), n


def _mine_entry(gname: str, faction: str, hostile: bool, ores: tuple,
                style: dict, dist: int, defense: dict,
                near: tuple = None, anchor: str = "") -> str:
    """Une entree POI « mine » : le minerai est DANS le POI, et la mine est
    VISIBLE sur la carte meme non decouverte (carte voilee = le joueur ne sait
    pas ou aller).

    SYMPTOME : aucune mine sur la carte d'un playfield voile.
    CAUSE : `MapDistance: 0` / `HudDistance: 0` signifient « jamais revele »
    (`_PoiGroupsConfig_example.yaml` : « If set to 0, map marker will never be
    revealed »). L'exemple GS_Beech d'ou venait la combinaison est un
    `Fixed: BA_Player` (point d'apparition), pas un POI aleatoire.
    CORRECTIF : `Discovery: False` seul (« always visible, even if not
    detected or under fog of war ») + `MapMarker`, comme `Eden_Beacon` du
    mod ; on ne pose plus aucune distance.

    `near` = (min, max) : la mine est posee A CETTE DISTANCE du START
    (`SpawnPOINear`). `SpawnPOIAvoid` seul n'impose qu'un minimum : la mine
    starter pouvait atterrir a l'autre bout de la planete."""
    e, c = style["entry"], style["cont"]
    lo, hi = defense["drones"]
    return (
        e + "GroupName: " + gname + "\n"
        + c + "Faction: " + faction + "\n"
        # Une mine ne revendique PAS de territoire : 7 a 13 par planete, les
        # laisser en Territory: true (defaut) bloquait des POI natifs
        # (vecu 23/11 : POI Talon d'Akua non places).
        + c + "Territory: False\n"
        + c + "IsImportant: True\n"
        + c + "CountMinMax: [ 1, 1 ]\n"
        + c + "DroneProb: " + str(defense["prob"]) + "\n"
        + c + "DronesMinMax: [ " + str(lo) + ", " + str(hi) + " ]\n"
        + c + "ReserveCount: " + str(defense["reserve"]) + "\n"
        + c + "TroopTransport: " + str(hostile).lower() + "\n"
        + (c + "SpawnPOINear: [" + (anchor or "START") + "]\n"
           + c + "SpawnPOINearRange: [ " + str(near[0]) + ", "
           + str(near[1]) + " ]\n"
           if near else
           c + "SpawnPOIAvoid: [START]\n"
           + c + "SpawnPOIAvoidDistance: " + str(dist) + "\n")
        + c + "SpawnResource: ["
        + ", ".join('"' + o + '"' for o in ores) + "]\n"
        + c + "SpawnResourceRange: [100, 600]\n"
        + c + "Properties:\n"
        + style["item"] + "Key: MapMarker\n"
        + style["val"] + "Value: Neutral\n"
        + style["item"] + "Key: Discovery\n"
        + style["val"] + "Value: False\n"
        + style["item"] + "Key: RegenAfter\n"
        + style["val"] + "Value: " + str(defense["regen"]) + "\n")


def _start_anchor(text: str) -> str:
    """Groupe POI du pod de depart (`FixedPlayerStart > Structure: X`), ou ""
    quand X n'est pas un `GroupName` du playfield (25 playfields ecrivent
    `Wreckage`, qui n'en est pas un).

    SYMPTOME : mine starter annoncee « ~1,2 km » posee a 2,44 km de la capsule.
    CAUSE : `SpawnPOINear: [START]` s'ancre sur le CENTRE du biome starter
    (log : `RandomPlacer: StartBiome center: 0, 0`), or le pod est lui-meme
    pose `SpawnPOINear: [START]` a 250-2000 m de ce centre : vecu 12/11, pod
    a 1,29 km du centre et mine a 1,39 km du cote oppose.
    CORRECTIF : ancrer la mine sur le pod quand il existe (le moteur accepte
    un `GroupName` deja place)."""
    m = re.search(r"(?m)^\s*FixedPlayerStart:", text)
    if m is None:
        return ""
    s = re.search(r"(?m)^\s*Structure:\s*\"?([\w\- ]+?)\"?\s*$", text[m.end():])
    if s is None:
        return ""
    g = s.group(1).strip()
    return g if _declares(text, g) and g != _STARTER_MINE[0] else ""


def _mine_entries_block(groups: tuple, style: dict, anchor: str = "",
                        avoid: dict | None = None) -> str:
    """Mine starter garantie + une mine par faction du roster. `IsImportant`
    garantit qu'elles existent : c'est la seule source de minerai depuis le
    retrait des gisements. Les mines hostiles ont plus de drones, un tier de
    minerai en plus et une regeneration plus rapide."""
    avoid = avoid or _POI_AVOID
    out = []
    if STARTER_MINE:
        gname, _prefab, faction, hostile = _STARTER_MINE
        out.append(_mine_entry(
            gname, faction, hostile, _STARTER_ORES, style, 1200,
            {"prob": 0.0, "drones": (0, 0), "reserve": 0, "regen": 60},
            near=(1000, 1400) if anchor else (1200, 1500), anchor=anchor))
    for faction, hostile in groups:
        out.append(_mine_entry(
            _mine_pool(faction), faction, hostile,
            _MINE_ORES_HOSTILE if hostile else _MINE_ORES, style,
            avoid["hostile" if hostile else "ally"],
            _MINE_DEFENSE[hostile]))
    return "\n".join(out)


def pass_rare_resources(scenario: Path, apply: bool = False, store=None,
                        playfields=None) -> dict:
    """CF.6a : retire les gisements `RandomResources` des playfields sol et
    lune (lunes épargnées si RARE_RESOURCES_KEEP_MOONS)."""
    rep = {"id": "rare_resources", "edits": 0, "files": 0, "details": []}
    if not RARE_RESOURCES:
        rep["details"].append("ressources rares desactivees")
        return rep
    epargnees = 0
    for pfname in (playfields if playfields is not None
                   else planet_playfields(scenario)):
        path = _surface_yaml(scenario, pfname)
        if not path.is_file():
            continue
        text, eol = read_text_raw(path)
        if RARE_RESOURCES_KEEP_MOONS and _playfield_kind(text) == "moon":
            epargnees += 1
            continue
        before = len(text)
        text, n = neutralize_random_resources(text)
        if not n:
            continue
        if apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
            purge_playfield_cache(path)
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(f"{pfname} : {n} ligne(s) de gisement retirees")
    if epargnees:
        rep["details"].append(f"{epargnees} lune(s) epargnee(s)")
    return rep


def pass_mine_pois(scenario: Path, apply: bool = False, store=None,
                   playfields=None) -> dict:
    """CF.6b : une mine gardée par faction du roster, sur chaque playfield
    sol/lune (pool `Conflict<Faction>Mines` + entrée POI porteuse de
    `SpawnResource`)."""
    rep = {"id": "mine_pois", "edits": 0, "files": 0, "details": []}
    if not MINE_POIS:
        rep["details"].append("POI mines desactives")
        return rep
    # copie sans tourelles de la mine starter : creee AVANT le garde-fou des
    # prefabs manquants, sinon la passe s'arreterait sur son propre prefab
    if STARTER_MINE:
        n_tur = ensure_starter_mine_prefab(scenario, apply)
        if n_tur < 0:
            rep["details"].append(
                "prefab source de la mine starter absent : "
                + _STARTER_MINE_SRC)
            return rep
        if n_tur and apply:
            rep["files"] += 1
            rep["edits"] += n_tur
            rep["details"].append(
                _STARTER_MINE[1] + " : " + str(n_tur) + " bloc(s) de tourelle "
                "retire(s)")
    manquants = mine_prefabs_manquants(scenario)
    if manquants:
        rep["details"].append("Prefabs de mine manquants : "
                              + ", ".join(manquants))
        return rep
    pgroups_path = scenario / "Prefabs" / "_PoiGroupsConfig.yaml"
    if pgroups_path.is_file():
        k = _ensure_poi_groups(pgroups_path, apply, store, _mine_groups())
        if k:
            rep["files"] += 1
            rep["edits"] += k
            rep["details"].append(f"PoiGroups : {k} pool(s) mine")
    tous = [f for f, _, _ in _active_factions()]
    for pfname in (playfields if playfields is not None
                   else planet_playfields(scenario)):
        path = _surface_yaml(scenario, pfname)
        if not path.is_file():
            continue
        text, eol = read_text_raw(path)
        if not re.search(r"(?m)^POIs:", text):
            continue
        taille = _playfield_planet_size(scenario, pfname)
        size = _roster_size_for(taille, _playfield_kind(text))
        roster = [(f, h) for _, f, h in _entry_groups(text, pfname, size)]
        gardes = {f for f, _ in roster}
        # Les ENTREES sont ecrites par pass_faction_conflict (un seul bloc
        # pour tout le tail « conflit » : deux passes qui inserrent dans la
        # meme liste se reclassaient mutuellement). Ici : les pools et le
        # retrait des mines de factions sorties du roster.
        text, k_rm = _remove_pois(
            text, tuple(_mine_pool(f) for f in tous if f not in gardes))
        n = k_rm
        if not n:
            continue
        if apply:
            if store:
                store.snapshot(path)
            write_text_raw(path, text, eol)
            purge_playfield_cache(path)
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(
            f"{pfname} : {len(roster)} mine(s)"
            + (f", {k_rm} retiree(s)" if k_rm else ""))
    return rep
