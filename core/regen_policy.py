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

"""Politique de regeneration des POI : monde fini, demarrage multi garanti.

`RegenAfter: 0` = la structure ne revient JAMAIS (verifie en v1.19.6, non
revérifié en v1.20). Politique retenue (03/12/2026, choix Daflo) :

- **CONTACT POINT ALPHA** (`GS_ConflictArid`) : cycle court
  (`CPA_CYCLE`, 180 min) sur les POI de DEPART (`CPA_START`, cibles du
  chapitre Wakeup) et de CONFLIT (`Conflict*`, `R2DroneBase`) — en multi,
  un joueur qui prend tout doit laisser de quoi demarrer aux suivants ;
- **POI de MISSION** (cibles `NearPoi`/`PoiDiscovered` du PDA) : INTACTS —
  leur regeneration reste celle du chapitre (contrats repetables, donjons
  hebdomadaires, capitales), sinon une mission est perdue pour les joueurs
  suivants ;
- **vaisseaux** (SV/CV/HV/OPV, epaves), **marchands** (`Trader`) et
  **ancres NATIVES** (`SpawnPOINear`) : intacts — services et graphe de
  placement. Nos groupes `Conflict*`/`R2DroneBase` ne sont PAS proteges par
  cette regle : ils suivent 0 (180 sur le CPA), sinon ils resteraient a
  720 partout ;
- **mines** : 72 h de jeu (4 320 min) — le minerai ne vient QUE des POI
  (gisements de terrain desactives), sans cycle la progression s'arrete ;
- **tout le reste** : `0`, recupere une seule fois.

Le fichier n'est jamais re-serialise : on ne reecrit que la ligne `Value:`
qui suit `- Key: RegenAfter`, pour garder le format et les commentaires.
"""
import re
from pathlib import Path

VESSEL = re.compile(r"(SV|CV|HV|OPV)_|Ship|Vessel|Wreck", re.I)
MINE = re.compile(r"Mine", re.I)
KEEP = ("Trader",)
MINE_CYCLE = 4320          # 72 h de temps de jeu
CPA_PLAYFIELD = "GS_ConflictArid"      # Contact Point Alpha
CPA_CYCLE = 180                       # 3 h de jeu
CPA_START = ("EpsilonAuxT1",)         # cible du chapitre d'accueil Wakeup
CONFLICT_PREFIX = "Conflict"
CONFLICT_EXTRA = ("R2DroneBase",)
# Ancres de l'arc Ligne de Front (core/frontline_arc.py) : absentes du PDA
# tant que l'arc est desactive, mais missions des qu'il est rallume.
MISSION_EXTRA = ("ConflictStarterMine", "ConflictZiraxBases")

GROUP_RE = re.compile(r"^(?P<ind>\s*)- GroupName:\s*(?P<name>\S+)\s*$")
NEAR_RE = re.compile(r"SpawnPOINear:\s*\[([^\]]*)\]")
KEY_RE = re.compile(r"^\s*- Key:\s*RegenAfter\s*$")
VALUE_RE = re.compile(r"^(?P<ind>\s*)Value:\s*(?P<val>-?\d+)\s*$")


def playfield_files(scenario):
    """Les `playfield_static.yaml` du scenario, chemins tries."""
    root = Path(scenario) / "Playfields"
    return sorted(root.glob("*/playfield_static.yaml")) if root.is_dir() else []


def read(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")


def anchors(texts) -> set:
    """Union galaxie des groupes cites comme ancre de placement."""
    out = set()
    for text in texts:
        for m in NEAR_RE.finditer(text):
            out.update(a.strip().strip("'\"") for a in m.group(1).split(","))
    return {a for a in out if a}


_NEAR_TASK = re.compile(
    r"^(\s*)(?:-\s*)?Check:\s*(NearPoi|PoiDiscovered)\s*$")


def mission_names(scenario) -> set:
    """Groupes/POI vises par une tache `NearPoi`/`PoiDiscovered` du PDA :
    leurs `RegenAfter` sont laisses tels quels (regeneration de mission).
    Le PDA ecrit `Check:` comme PROPRIETE de l'action (pas toujours un item
    `- Check:`), et `Names:` peut suivre plusieurs champs : on lit une
    fenetre jusqu'a l'action suivante."""
    path = Path(scenario) / "Extras" / "PDA" / "PDA.yaml"
    if not path.is_file():
        return set()
    lines = path.read_bytes().decode("utf-8", errors="replace").splitlines()
    out = set()
    for i, ligne in enumerate(lines):
        if not _NEAR_TASK.match(ligne):
            continue
        bloc = []
        for j in range(i, min(i + 24, len(lines))):
            ln = lines[j]
            if j > i and re.match(
                    r"^\s*(?:-\s*)?(ActionTitle|Check|TaskTitle|ChapterTitle):",
                    ln):
                break
            bloc.append(ln)
        texte = "\n".join(bloc)
        for mm in re.finditer(r"Names?:\s*\[([^\]]*)\]", texte):
            out.update(x.strip().strip("'\"") for x in mm.group(1).split(",")
                       if x.strip())
        for mm in re.finditer(r"(?m)^(\s*)Names?:\s*$\n"
                              r"((?:\1[ \t]+-\s*\S+[ \t]*\n?)+)", texte):
            for it in re.finditer(r"(?m)^[ \t]+-\s*(\S+)\s*$", mm.group(2)):
                out.add(it.group(1).strip("'\""))
    # Ancres de l'arc Ligne de Front : protegees seulement quand l'arc est
    # actif (des chapitres existent et pointent dessus).
    try:
        from core.frontline_arc import FRONTLINE_ARC
    except Exception:                       # module absent : pas d'arc
        FRONTLINE_ARC = False
    if FRONTLINE_ARC:
        out.update(MISSION_EXTRA)
    return out


def _ours_or_start(name: str) -> bool:
    return (name.startswith(CONFLICT_PREFIX) or name in CONFLICT_EXTRA
            or name in CPA_START)


def decision(name: str, playfield: str, anchor_set: set, mission_set: set,
             current):
    """Valeur voulue, ou None quand il ne faut pas toucher (deja conforme)."""
    if current is None:
        return None
    # CPA : le demarrage multi passe AVANT la protection mission (la mine
    # starter et le POI d'accueil doivent revenir vite sur la planete de
    # depart ; ailleurs ils gardent leur regeneration de mission).
    if playfield == CPA_PLAYFIELD and _ours_or_start(name):
        return CPA_CYCLE if current != CPA_CYCLE else None
    if (VESSEL.search(name) or any(k in name for k in KEEP)
            or name in mission_set
            or (name in anchor_set and not _ours_or_start(name))):
        return None
    if MINE.search(name):
        return MINE_CYCLE if current != MINE_CYCLE else None
    return 0 if current not in (0, "0") else None


def plan_text(text: str, playfield: str, anchor_set: set, mission_set: set):
    """[(ligne Value (1-based), nom du POI, valeur actuelle, valeur voulue)]."""
    out, name = [], ""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        m = GROUP_RE.match(line)
        if m:
            name = m.group("name")
            continue
        if not KEY_RE.match(line) or i + 1 >= len(lines):
            continue
        v = VALUE_RE.match(lines[i + 1])
        if v is None:                       # forme inattendue : on ne touche pas
            continue
        want = decision(name, playfield, anchor_set, mission_set,
                        int(v.group("val")))
        if want is not None:
            out.append((i + 2, name, int(v.group("val")), want))
    return out


def plan(scenario):
    """[{path, text, changes}] pour tout le scenario (lecture seule)."""
    paths = playfield_files(scenario)
    texts = [read(p) for p in paths]
    anchor_set = anchors(texts)
    missions = mission_names(scenario)
    rows = []
    for path, text in zip(paths, texts):
        changes = plan_text(text, path.parent.name, anchor_set, missions)
        if changes:
            rows.append({"path": path, "text": text, "changes": changes})
    return rows, anchor_set


def rewrite(text: str, changes) -> str:
    lines = text.split("\n")
    for line_no, _name, _old, want in changes:
        v = VALUE_RE.match(lines[line_no - 1])
        lines[line_no - 1] = v.group("ind") + "Value: " + str(want)
    return "\n".join(lines)


def scan(scenario) -> list:
    """[(playfield, ligne, POI, valeur, voulue)] : ce qui echappe a la politique.
    Un regen laisse a 720 sur un POI de combat = ressources infinies rendues."""
    try:
        rows, _ = plan(scenario)
    except OSError:
        return []
    out = []
    for row in rows:
        for line_no, name, old, want in row["changes"]:
            out.append((row["path"].parent.name, line_no, name, old, want))
    return out
