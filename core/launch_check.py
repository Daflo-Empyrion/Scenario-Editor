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
"""Bilan « avant lancement » : les points qui font echouer le chargement
d'un scenario par le jeu, structures ou references — complements des
verifications moteur (tools/yamlcheck : syntaxe yaml/ecf) et des
references croisees ECF (cross_reference_check). Regles issues du vecu
projet ET du corpus officiel :

- Sectors.yaml : doublons de playfields entre systemes = exception
  « Duplicate playfield name » (vecu 01/10 'Parthix') ;
- systemes sans aucun soleil = injoignables (vecu 04/10 'Symos') ;
- fichiers etrangers dans Sectors/ : vecu 02/10, un Sectors.yaml.bak y a
  rendu la galaxie VIDE ;
- playfield reference par Sectors absent de Playfields/ (deploiement
  partiel) ;
- `Prefab:`/`PrefabName:` des playfields introuvable dans Prefabs/ (vecu
  forum : le POI n'apparait pas, « Playfield POI 'X' not found ») ;
- `GroupName:` de POI introuvable dans les groupes des prefabs (lus dans
  l'en-tete .epb, propriete 21 — pas besoin de bplib/partie en cours).
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from core.ecf.model import EcfBlock, EcfProperty, normalized_kind
from core.ecf.parser import parse_ecf_file
from core.sectors_merge import (find_broken_systems, find_duplicate_playfields,
                                _find_child, _find_solar_systems,
                                _is_sun_type, _seq_items, _split_flow,
                                _strip_quotes, _systems)
from core.yamllite.parser import parse_yaml_file

_PREFAB_RE = re.compile(r'Prefab(?:Name)?:[ \t]*([^,\r\n#]+)', re.M)
_GROUP_NAME_RE = re.compile(r'GroupName:[ \t]*([^,\r\n#]+)', re.M)
_POI_CONFIG_GROUP_RE = re.compile(r'-\s*GroupName:[ \t]*([^,\r\n#]+)')
_EGROUP_DEF_RE = re.compile(r'\{\s*EGroup\s+Name:\s*([^,\r\n}]+)')
_SPAWN_ENTITY_RE = re.compile(r'\{\s*\+?\s*Entity\s+Name:\s*([^,\r\n}]+)')
_ENTITIES_RE = re.compile(r'^(\s*)Entities:\s*$')
_NAMES_RE = re.compile(r'^\s*(?:-\s*)?Names:\s*(.+)$')
_GALAXY_INDEX_RE = re.compile(r'^Child (StarRegion|Territory)_(\d+)$')
# bloc nomme en tete d'un playfield : `DroneBaseSetup:` puis `Random:` /
# `Fixed:` avec un `GroupName:` a l'interieur — ce GroupName designe le bloc
# local, pas un groupe de prefab (vecu 22/10 : alerte a tort)
_TOP_KEY_RE = re.compile(r'^([A-Za-z0-9_.\- ]+):[ \t]*$')
# MEME chose mais dans les playfields REELS : les cles sont INDENTEES et la
# valeur repete la cle (`          DroneBaseSetup: DroneBaseSetup`). Sans ce
# motif, ces setups n'etaient jamais indexes -> 842 faux positifs « groupe de
# POI inconnu » sur RE2 Beta lui-meme (mesure 03/11/2026). Le `\1` final
# evite d'avaler toutes les cles indentees ordinaires (Faction:, Names:...).
_TOP_KEY_SELF_RE = re.compile(r'^[ \t]+([A-Za-z0-9_.\- ]+):[ \t]*\1[ \t]*$')
# cle NON indentee, avec ou sans valeur : sert a savoir dans quelle SECTION on
# est (`Seed: 1` ferme la section `DroneBaseSetup:` precedente). Ne pas utiliser
# _TOP_KEY_RE pour ca : il exige une ligne sans valeur et accepte une
# indentation (l'espace est dans sa classe) — la section ne retombait donc
# jamais, et tout le fichier finissait indexe comme setup (vecu 05/11 : bilan
# a 0 alerte a tort).
_SECTION_KEY_RE = re.compile(r'^([A-Za-z0-9_.\- ]+):')
# valeurs qu'un scenario peut ecrire la ou la vanille ne le fait jamais, et
# que le moteur accepte : (cle, valeur). Ne contenir QUE du verifie en jeu.
_VALUES_TOLERATED = frozenset({
    ("param2", "EntityShipSV"),      # AITarget : type d'entite suivi (RE2)
})

# Module qui corrige chaque famille d'alerte (affiche dans le bilan). Les
# checks de conflit posent leur `fix` eux-memes (plus fin qu'un check).
_FIX_MODULES = {
    "warfare": "core/faction_warfare.py (Outils > Defenses de faction)",
    "types": "core/balance_audit.py (_set_or_insert_block_prop)",
    "bin": "core/conflict_warfare.purge_playfield_cache",
    "regen": "tools/regen_passes.py --scenario <scenario> --apply",
}

# formes de valeurs pour le check « valeurs » (dictionnaire vanille)
_NUM_RE = re.compile(
    r'-?(?:\d+\.?\d*|\.\d+)[fF]?(?:\s*,\s*-?(?:\d+\.?\d*|\.\d+)[fF]?)*')
_LIST_RE = re.compile(r'\[[^\[\]]*\]')      # liste simple, pas de BBCode imbrique
# version du classificateur : entre dans la signature du cache — l'incrementer
# A CHAQUE changement de _value_family, sinon les caches ecrivent des familles
# incompatibles avec la lecture (vecu 11/10 : 175 faux positifs DefReputation)
_VALUE_SHAPES_VERSION = 2


def _value_family(v: str) -> str:
    """Famille grossiere d'une valeur ECF : num / bool / list / str.
    - chaine quotee a contenu numerique = 'num' (le jeu parse « "0.08" »,
      vecu corpus TraderNPCConfig RE2 ; et « "1,2" » = plage, vecu Count) ;
    - BBCode [c]... n'est PAS une liste (crochets imbriques = chaine) ;
    - decimales a point initial (.8) acceptees."""
    v = v.strip()
    if v.startswith('"'):
        # quotes + espaces interieurs (vecu corpus : « " -0.12, -0.12, ..." »)
        inner = v.strip('"').strip()
        return "num" if re.fullmatch(_NUM_RE, inner) else "str"
    if v.startswith("["):
        return "list" if _LIST_RE.fullmatch(v) else "str"
    if re.fullmatch(_NUM_RE, v):
        return "num"
    if v.lower() in ("true", "false"):
        return "bool"
    return "str"


@dataclass
class LaunchIssue:
    check: str          # identifiant du check (sectors, playfields, prefabs)
    path: str           # fichier concerne (chemin relatif au scenario)
    line: int           # 0 = non applicable
    severity: str       # "error" | "warning"
    message: str
    fix: str = ""       # module qui corrige (ex. "core/x.py : pass_y")


def _find_sectors_yaml(root: Path) -> Path | None:
    for candidate in (root / "Sectors.yaml", root / "Sectors" / "Sectors.yaml"):
        if candidate.is_file():
            return candidate
    return None


def _index_prefabs(*roots: Path):
    """(noms disponibles, groupes/tags declarés par les prefabs).

    Un playfield reference un prefab par `Prefab:` ou `PrefabName:` avec le
    nom de FICHIER ou le Name interne de l'en-tete (les deux different
    souvent) : les deux sont indexes. Les groupes viennent de la propriete 21
    des .epb — la source que `_PoiGroupsConfig.yaml` appelle « groupes deja
    definis dans les fichiers blueprint » — plus les groupes que ce fichier
    declare ; aucun boot du jeu n'est necessaire (vecu 22/10 : bplib export
    exige une partie en cours)."""
    from core.epb_blueprint import read_header

    names: set[str] = set()
    groups: set[str] = set()
    for base in roots:
        if not base or not Path(base).is_dir():
            continue
        for dirpath, _dirs, files in os.walk(base):
            for fn in files:
                if not fn.lower().endswith(".epb"):
                    continue
                path = Path(dirpath) / fn
                names.add(path.stem.casefold())
                header = read_header(path)
                if header is None:
                    continue
                name, raw_groups = header
                if name:
                    names.add(name.casefold())
                    # `read_header` renvoie la PROPRIETE 7 = GroupName (code
                    # du jeu (v1.20) : GroupName=7, Tags=21) : c'est
                    # aussi une cle de groupe. Sans cette ligne, tous les
                    # GroupName reels des playfields etaient declares
                    # « inconnus » (842 faux positifs sur RE2 Beta, mesure
                    # 03/11/2026, verifie contre le chargement reel du jeu).
                    groups.add(name.casefold())
                for group in raw_groups.split(","):
                    if group.strip():
                        groups.add(group.strip().casefold())
        for cfg in Path(base).rglob("_PoiGroupsConfig.yaml"):
            try:
                text = cfg.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            for line in _active_lines(text):
                match = _POI_CONFIG_GROUP_RE.search(line)
                if match:
                    groups.add(match.group(1).strip().strip("'\"").casefold())
    return names, groups


def _active_lines(text: str):
    """Lignes hors commentaire : un `# Prefab:` commente decrit ce qui est
    DESACTIVE (YAML-009), ce n'est pas une reference a verifier."""
    for line in text.splitlines():
        body = line.split("#", 1)[0]
        if body.strip():
            yield body


def _index_setups(playfields_root: Path) -> set[str]:
    """Blocs de premier niveau des playfields (`DroneBaseSetup:` /
    `R2DroneBase:` puis `Random:` ou `Fixed:` contenant un `GroupName:`).

    Un `GroupName` peut designer un de ces blocs locaux au lieu d'un groupe
    de prefab : c'est la forme utilisee par `playfield_static.yaml` pour les
    setups de drones (vecu 22/10 : alerte a tort sur DroneBaseSetup).

    Les `GroupName:` INTERNES d'une section *Setup* sont indexes aussi : le
    bloc `DroneBaseSetup:` liste ses variantes (`- GroupName:
    DroneBaseSetupXen`) et les POI les appellent par ce nom
    (`DroneBaseSetup: DroneBaseSetupXen`) — sans cette ligne, 7 fausses
    alertes sur RE2-FR (mesure 05/11/2026)."""
    names: set[str] = set()
    for pf_dir in sorted(playfields_root.iterdir()) if playfields_root.is_dir() else []:
        if not pf_dir.is_dir() or pf_dir.name.startswith('+'):
            continue
        for yaml_file in sorted(pf_dir.glob("*.yaml")):
            if yaml_file.name.startswith('+'):
                continue
            try:
                text = yaml_file.read_text(encoding="utf-8-sig",
                                           errors="replace")
            except OSError:
                continue
            section = ""
            for line in text.splitlines():
                self_key = _TOP_KEY_SELF_RE.match(line)
                if self_key:
                    names.add(self_key.group(1).strip().casefold())
                    continue
                top = _SECTION_KEY_RE.match(line)
                if top and not line[:1].isspace():
                    section = top.group(1).strip().casefold()
                    names.add(section)
                    continue
                if "setup" in section:
                    found = _GROUP_NAME_RE.search(line)
                    if found:
                        names.add(found.group(1).strip().strip("'\"").casefold())
    return names


def _check_prefabs(playfields_root: Path, names: set[str],
                   groups: set[str], rel_prefix: str) -> list[LaunchIssue]:
    """References des playfields aux prefabs, en UNE passe sur les fichiers :

    - `Prefab:` / `PrefabName:` absents des prefabs disponibles -> ERREUR
      (le POI n'apparaitra pas) ;
    - `GroupName:` absent des groupes declares par les .epb / noms de prefabs
      / `_PoiGroupsConfig.yaml` -> AVERTISSEMENT. La vanille elle-meme en
      reference une cinquantaine (fichiers de travail/edition) et le moteur
      ne les controle qu'au chargement du playfield : au boot, seul un
      playfield spatial est charge (vecu 22/10 : FarrSpaceDef). Une ligne par
      GROUPE, pas par occurrence : 331 lignes sur RE2-RPG noieraient le reste.
    """
    # marqueurs volontaires : « pas de POI ici », pas des groupes
    sentinels = {"nullpoi", "none", "null", "0"}
    issues: list[LaunchIssue] = []
    missing: dict[str, tuple[str, set[str]]] = {}
    for pf_dir in sorted(playfields_root.iterdir()) if playfields_root.is_dir() else []:
        if not pf_dir.is_dir() or pf_dir.name.startswith('+'):
            continue
        for yaml_file in sorted(pf_dir.glob("*.yaml")):
            if yaml_file.name.startswith('+'):
                continue
            try:
                text = yaml_file.read_text(encoding="utf-8-sig",
                                           errors="replace")
            except OSError:
                continue
            rel = f"{rel_prefix}/{yaml_file.parent.name}/{yaml_file.name}"
            for number, line in enumerate(text.splitlines(), 1):
                body = line.split("#", 1)[0]
                for m in _PREFAB_RE.finditer(body):
                    name = m.group(1).strip().strip('"\'')
                    if not name or name.casefold() in names:
                        continue
                    issues.append(LaunchIssue(
                        check="prefabs", path=rel, line=number,
                        severity="error",
                        message=f"Prefab '{name}' introuvable dans "
                                f"Prefabs/ (le POI n'apparaitra pas en jeu)"))
                for m in _GROUP_NAME_RE.finditer(body):
                    name = m.group(1).strip().strip('"\'')
                    key = name.casefold()
                    if not name or key in sentinels or key in groups:
                        continue
                    entry = missing.get(key)
                    if entry is None:
                        entry = missing[key] = (name, set())
                    entry[1].add(rel)
    for name, files in missing.values():
        issues.append(LaunchIssue(
            check="poi_groups", path=sorted(files)[0], line=0,
            severity="warning",
            message=f"groupe de POI '{name}' inconnu — aucun prefab, setup "
                    f"local ni _PoiGroupsConfig.yaml ne le declare "
                    f"({len(files)} playfield(s) : le POI ne sera pas "
                    f"genere ; si le groupe vient du scenario source, "
                    f"importer ses prefabs)"))
    return issues


_VESSEL_SECTION_RE = re.compile(r"^(\s*)([A-Za-z_]\w*):\s*(?:#.*)?$")
_VESSEL_ITEM_RE = re.compile(
    r"^\s+- Name:\s*(?:\[([^\]]*)\]|([A-Za-z0-9_]+))\s*$")
# `PlanetVessels > - Name:` = fichier prefab. `SpaceVessels > - Name:` est
# un GROUPE de vaisseaux (la vanille y met `OPVFarr`, `OPVKriel`... declares
# dans _PoiGroupsConfig.yaml) : ce n'est pas une reference prefab, exclu.
_VESSEL_HEADS = ("PlanetVessels",)


def _check_vessel_prefabs(playfields_root: Path, names: set[str],
                          rel_prefix: str) -> list[LaunchIssue]:
    """`PlanetVessels:` -> `- Name:` sont des PREFABS ; un nom absent des
    Prefabs disponibles = patrouilleur jamais pose.
    Vecu 03/12 : ~200 blocs ecrits avec des prefabs RE2 par la passe de
    conflit, invisibles au prelaunch (seuls `Prefab:`/`PrefabName:` et les
    `GroupName:` etaient verifies). Les `StockDescription > Name:` (drones)
    restent au scan des classes d'entites ; `SpaceVessels` porte des groupes
    de vaisseaux, pas des prefabs."""
    issues: list[LaunchIssue] = []
    for pf_dir in sorted(playfields_root.iterdir()) if playfields_root.is_dir() else []:
        if not pf_dir.is_dir() or pf_dir.name.startswith('+'):
            continue
        for yaml_file in sorted(pf_dir.glob("*.yaml")):
            # `+` = exemple, `_` = copie desactivee : le jeu ne les charge pas
            if yaml_file.name.startswith(('+', '_')):
                continue
            try:
                text = yaml_file.read_text(encoding="utf-8-sig",
                                           errors="replace")
            except OSError:
                continue
            rel = f"{rel_prefix}/{pf_dir.name}/{yaml_file.name}"
            pile: list[tuple[int, str]] = []
            for number, raw in enumerate(text.splitlines(), 1):
                body = raw.split("#", 1)[0].rstrip()
                if not body.strip():
                    continue
                ind = len(body) - len(body.lstrip())
                while pile and pile[-1][0] >= ind:
                    pile.pop()
                cle = _VESSEL_SECTION_RE.match(body)
                if cle and not body.lstrip().startswith("-"):
                    pile.append((ind, cle.group(2)))
                    continue
                if not pile or pile[-1][1] not in _VESSEL_HEADS:
                    continue
                m = _VESSEL_ITEM_RE.match(body)
                if not m:
                    continue
                for jeton in (m.group(1) or m.group(2)).split(","):
                    name = jeton.strip().strip("'\"")
                    if name and name.casefold() not in names:
                        issues.append(LaunchIssue(
                            check="prefabs", path=rel, line=number,
                            severity="warning",
                            message=f"prefab de patrouilleur '{name}' "
                                    f"introuvable dans Prefabs/ (le vaisseau "
                                    f"n'apparaitra pas en jeu)"))
    return issues


def _declared_names(conf: Path) -> set[str]:
    """Noms declares dans BlocksConfig + ItemsConfig (casefold)."""
    names: set[str] = set()
    for fname in ("BlocksConfig.ecf", "ItemsConfig.ecf"):
        p = conf / fname
        if not p.exists():
            continue
        for b in parse_ecf_file(p).iter_blocks():
            nm = b.get('Name') or b.get_property('Name')
            if nm:
                names.add(nm.strip().strip('"').casefold())
    return names


# index de la bibliotheque (blueprints locaux + Workshop) — voir
# _library_idmapping_index


def _library_idmapping_index(
        files: tuple[Path, ...]) -> dict[str, tuple[int, str, str]]:
    """Noms de blocs des BLUEPRINTS de la bibliotheque (Saves/Blueprints +
    .epb a la RACINE des items Workshop) : {nom casefold: (nb fichiers,
    exemple, nom)}. Ce sont eux que le client parse au demarrage
    (`SWS.QueryItems AllBlueprintsSubscr`) ; les prefabs des packs Workshop
    (item/Prefabs/*.epb) ne sont PAS parses comme blueprints et restent hors
    scan (le scenario les couvre via Prefabs/). 148 .epb : instantane."""
    from core.epb_blueprint import read_id_mapping

    def work(f: Path):
        return f, read_id_mapping(f)

    index: dict[str, tuple[int, str, str]] = {}
    workers = min(16, (os.cpu_count() or 4) * 2)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for f, mapping in pool.map(work, files):
            if not mapping:
                continue
            for name in set(mapping.values()):
                if not name:
                    continue
                prev = index.get(name.casefold())
                index[name.casefold()] = (
                    (prev[0] + 1, prev[1], prev[2]) if prev
                    else (1, f.name, name))
    return index


def _check_epb_idmapping(root: Path, config_names: set[str],
                         vanilla_prefabs: Optional[Path],
                         rel_prefix: str,
                         library_files: tuple[Path, ...] = (),
                         vanilla_names: Optional[set[str]] = None
                         ) -> list[LaunchIssue]:
    """Table BlockIdMapping embarquee de chaque .epb vs config du scenario :
    le jeu resout chaque nom PAR NOM contre BlocksConfig/ItemsConfig au
    chargement des en-tetes ; absent -> « IdMapping: no name for id X found
    in '<BP>' » et le bloc est ignore au spawn (vecu 27/10 : 207 lignes, les
    prefabs de la base non fusionnee). Lecture BORNEE au header (read_id_
    mapping) : pas de decompression voxel ; les prefabs sans table (v28 et
    antes) n'ont rien a verifier. Une ligne par nom absent, aggregates sur
    tous les prefabs.

    La BIBLIOTHEQUE (blueprints locaux + .epb a la racine des items
    Workshop — pas les packs de prefabs) est scannee aussi : le client la
    parse au demarrage, et un nom absent le fait jeter « Block 'X' not
    found on block N » (vecu 27/10, Dreadspire). Seuls les noms qui existent
    en VANILLE sont signales (reintegrables en copiant la definition) ; les
    blocs d'autres mods sont hors de portee."""
    from core.epb_blueprint import read_id_mapping
    counts: dict[str, int] = {}
    examples: dict[str, str] = {}
    unreadable = checked = 0
    roots = [root / "Prefabs"]
    if vanilla_prefabs is not None and Path(vanilla_prefabs).is_dir():
        roots.append(Path(vanilla_prefabs))
    files = [f for base in roots for f in base.rglob("*.epb")]

    def work(f: Path):
        return f, read_id_mapping(f)

    workers = min(16, (os.cpu_count() or 4) * 2)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for f, mapping in pool.map(work, files):
            if mapping is None:
                unreadable += 1
                continue
            checked += 1
            for name in set(mapping.values()):
                if name and name.casefold() not in config_names:
                    counts[name] = counts.get(name, 0) + 1
                    examples.setdefault(name, f.name)
    issues: list[LaunchIssue] = []
    if unreadable:
        issues.append(LaunchIssue(
            check="prefabs", path=f"{rel_prefix}/Prefabs", line=0,
            severity="warning",
            message=f"{unreadable} prefab(s) illisibles (format exotique) : "
                    f"leur mapping de blocs n'a pas pu etre verifie"))
    if counts:
        ordered = sorted(counts.items(), key=lambda kv: -kv[1])
        shown = ordered[:15]
        for name, n in shown:
            issues.append(LaunchIssue(
                check="prefabs", path=f"{rel_prefix}/Prefabs", line=0,
                severity="warning",
                message=f"IdMapping: '{name}' absent de BlocksConfig/"
                        f"ItemsConfig — bloc ignore au spawn ({n} prefab(s), "
                        f"ex '{examples[name]}') ; reintegrer le bloc depuis "
                        f"sa source ou substituer un bloc existant"))
        if len(ordered) > len(shown):
            rest = ", ".join(n for n, _ in ordered[len(shown):])
            issues.append(LaunchIssue(
                check="prefabs", path=f"{rel_prefix}/Prefabs", line=0,
                severity="warning",
                message=f"IdMapping: et {len(ordered) - len(shown)} autre(s) "
                        f"nom(s) absent(s) de la config : {rest}"))
    if library_files and vanilla_names:
        index = _library_idmapping_index(tuple(library_files))
        lib: list[tuple[int, str, str]] = []
        for folded, (n, example, name) in index.items():
            if folded in config_names or folded not in vanilla_names:
                continue
            lib.append((n, example, name))
        lib.sort(key=lambda e: (-e[0], e[2].casefold()))
        for n, example, name in lib[:15]:
            issues.append(LaunchIssue(
                check="prefabs", path=f"{rel_prefix}/bibliotheque", line=0,
                severity="warning",
                message=f"IdMapping: '{name}' (bloc vanille) absent de la "
                        f"config — reference par la bibliotheque locale/"
                        f"Workshop ({n} fichier(s), ex '{example}') ; le "
                        f"client jette « Block '{name}' not found » au scan "
                        f"des blueprints : reintegrer la definition vanille"))
        if len(lib) > 15:
            rest = ", ".join(name for _n, _e, name in lib[15:])
            issues.append(LaunchIssue(
                check="prefabs", path=f"{rel_prefix}/bibliotheque", line=0,
                severity="warning",
                message=f"IdMapping: et {len(lib) - 15} autre(s) bloc(s) "
                        f"vanille absent(s) reference(s) par la bibliotheque "
                        f": {rest}"))
    return issues


def _declared_block_names(path: Path) -> set[str]:
    """Noms de blocs declares dans un BlocksConfig.ecf (avec ou sans Id)."""
    if not path.exists():
        return set()
    doc = parse_ecf_file(path)
    names = set()
    for b in doc.iter_blocks():
        nm = b.get('Name') or b.get_property('Name')
        if nm:
            names.add(nm.strip().strip('"').casefold())
    return names


def _check_block_groups(conf: Path, block_names: set[str]) -> list[LaunchIssue]:
    """BlockGroupsConfig.ecf : un bloc n'appartient qu'a UN groupe (le
    chargeur keyed par id de bloc) — la 2e occurrence est ignoree et la
    limite MaxCount de ce groupe ne s'applique plus (« Block name 'X' is
    duplicate in BlockGroups ecf file in '<g>' ») ; un nom absent de
    BlocksConfig est ignore aussi (« not found in BlockGroups »)."""
    path = conf / "BlockGroupsConfig.ecf"
    if not path.exists():
        return []
    issues: list[LaunchIssue] = []
    t = path.read_text(encoding="utf-8-sig", errors="replace")
    headers = list(re.finditer(
        r"(?m)^\s*\{\s*BlockGroup Name:\s*([^,\n}#]+)\s*$", t))
    seen: dict[str, str] = {}
    for k, hm in enumerate(headers):
        gname = hm.group(1).strip()
        seg = t[hm.end(): headers[k + 1].start() if k + 1 < len(headers)
                else len(t)]
        bm = re.search(r"(?m)^\s*Blocks:\s*\"([^\"]+)\"", seg)
        if not bm:
            continue
        for item in bm.group(1).split(","):
            b = item.strip()
            if not b:
                continue
            if b.casefold() not in block_names:
                issues.append(LaunchIssue(
                    check="blockgroups", path=str(path), line=0,
                    severity="warning",
                    message=f"BlockGroups: '{b}' du groupe '{gname}' "
                            f"introuvable dans BlocksConfig.ecf — ignore "
                            f"(« Block name '{b}' not found in BlockGroups "
                            f"ecf file »)"))
            elif b in seen:
                issues.append(LaunchIssue(
                    check="blockgroups", path=str(path), line=0,
                    severity="warning",
                    message=f"BlockGroups: '{b}' deja dans le groupe "
                            f"'{seen[b]}' — ignore ici ('{gname}') : la "
                            f"limite MaxCount de '{gname}' ne s'applique "
                            f"pas a ce bloc (« is duplicate ») ; retirer "
                            f"l'occurrence en trop"))
            else:
                seen[b] = gname
    return issues


def _check_compound_subdesc(playfields_root: Path,
                            rel_prefix: str) -> list[LaunchIssue]:
    """Playfields spatiaux : chaque nom d'une liste `Compound:` doit exister
    comme entree `IsCompoundSubDesc: True` du MEME fichier, sinon le compose
    n'est pas cree (« Compound POI 'X' not found! », vecu 27/10 :
    TestOrbitSnow/Temperate referenceaient les compounds Polaris sans les
    declarer — 9 erreurs par chargement)."""
    issues: list[LaunchIssue] = []
    entry = re.compile(r"^(\s*)- ")
    name_re = re.compile(r"^\s*Name:\s*\[([^\]]*)\]")
    compound = re.compile(r"^\s*Compound:\s*$")
    for f in sorted(playfields_root.glob("*/space_dynamic*.yaml")):
        if f.name.startswith('+'):
            continue
        lines = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        # Blocs d'ENTREE : un item `- ` court jusqu'au prochain item
        # d'indentation EGALE OU INFERIEURE. Sans cela, une propriete
        # imbriquee (`- Key: Music`) coupait le bloc avant `IsCompoundSubDesc`
        # place apres `Properties:` (faux positif, vecu 02/12 sur
        # NitrogenIce_Orbit : BAOGhyst declare mais signale 4 fois).
        starts = [(i, len(m.group(1)))
                  for i, l in enumerate(lines)
                  if (m := entry.match(l))]
        subdescs: set[str] = set()
        for k, (s, ind) in enumerate(starts):
            e = len(lines)
            for s2, ind2 in starts[k + 1:]:
                if ind2 <= ind:
                    e = s2
                    break
            block = lines[s:e]
            if any("IsCompoundSubDesc" in l for l in block):
                for l in block:
                    nm = name_re.match(l)
                    if nm:
                        subdescs.update(x.strip() for x in nm.group(1).split(",")
                                        if x.strip())
        for i, l in enumerate(lines):
            if not compound.match(l):
                continue
            for j in range(i + 1, min(i + 6, len(lines))):
                nm = name_re.match(lines[j])
                if nm:
                    for n in (x.strip() for x in nm.group(1).split(",")
                              if x.strip()):
                        if n not in subdescs:
                            issues.append(LaunchIssue(
                                check="playfields",
                                path=f"{rel_prefix}/{f.parent.name}/{f.name}",
                                line=i + 1, severity="warning",
                                message=f"Compound: la liste reference "
                                        f"'{n}' sans sous-descripteur "
                                        f"IsCompoundSubDesc dans ce fichier "
                                        f"— le jeu : « Compound POI '{n}' "
                                        f"not found! », le compose n'est "
                                        f"pas cree (copier la declaration "
                                        f"depuis un playfield sain)"))
                    break
    return issues


def _check_egroups(playfields_root: Path, available: set[str],
                   rel_prefix: str) -> list[LaunchIssue]:
    """Groupes d'entites references par les playfields
    (`Entities:` puis `Names: [G1, G2]`, calibre corpus RE2-RPG : 0 faux
    positif) et absents d'EGroupsConfig.ecf (scenario OU vanille)."""
    issues: list[LaunchIssue] = []
    for pf_dir in sorted(playfields_root.iterdir()) if playfields_root.is_dir() else []:
        if not pf_dir.is_dir() or pf_dir.name.startswith('+'):
            continue
        for yaml_file in sorted(pf_dir.glob("*.yaml")):
            if yaml_file.name.startswith('+'):
                continue
            try:
                lines = yaml_file.read_text(
                    encoding="utf-8-sig", errors="replace").splitlines()
            except OSError:
                continue
            entities_indent: int | None = None
            for i, raw in enumerate(lines):
                line = raw.split("#", 1)[0].rstrip()
                if not line.strip():
                    continue
                indent = len(line) - len(line.lstrip())
                if entities_indent is not None and indent <= entities_indent:
                    entities_indent = None
                if entities_indent is None:
                    if _ENTITIES_RE.match(line):
                        entities_indent = indent
                    continue
                m = _NAMES_RE.match(line)
                if not m:
                    continue
                for token in re.split(r'[\[\],]', m.group(1)):
                    name = token.strip().strip("'\"").strip()
                    if not name or name.casefold() in available:
                        continue
                    issues.append(LaunchIssue(
                        check="egroups",
                        path=f"{rel_prefix}/{yaml_file.parent.name}/{yaml_file.name}",
                        line=i + 1, severity="error",
                        message=f"groupe d'entites '{name}' introuvable dans "
                                f"EGroupsConfig.ecf (spawn rate au sol : "
                                f"le groupe sera ignore)"))
    return issues


def _check_galaxy(root: Path) -> list[LaunchIssue]:
    """GalaxyConfig.ecf : les Child StarRegion_N / Territory_N doivent former
    une sequence SANS doublon ni trou par famille — l'IndexOutOfRangeException
    vecu en jeu venait exactement de la (galaxy_merge renumerote pour ca)."""
    path = root / "Content" / "Configuration" / "GalaxyConfig.ecf"
    if not path.is_file():
        return []
    try:
        doc = parse_ecf_file(path)
    except Exception as exc:            # noqa: BLE001 - fichier illisible
        return [LaunchIssue(check="galaxy", path=str(path.relative_to(root)),
                            line=0, severity="error",
                            message=f"GalaxyConfig.ecf illisible ({exc})")]
    families: dict[str, list[int]] = {}
    for node in doc.nodes:
        if not isinstance(node, EcfBlock):
            continue
        m = _GALAXY_INDEX_RE.match(normalized_kind(node.kind or ""))
        if m:
            families.setdefault(m.group(1), []).append(int(m.group(2)))
    issues: list[LaunchIssue] = []
    for family, indexes in families.items():
        seen: set[int] = set()
        for idx in indexes:
            if idx in seen:
                issues.append(LaunchIssue(
                    check="galaxy", path=str(path.relative_to(root)),
                    line=0, severity="error",
                    message=f"{family}_{idx} en DOUBLON dans GalaxyConfig.ecf "
                            f"(IndexOutOfRangeException au chargement)"))
            seen.add(idx)
        missing = sorted(set(range(1, max(indexes) + 1)) - seen)
        if missing:
            issues.append(LaunchIssue(
                check="galaxy", path=str(path.relative_to(root)),
                line=0, severity="error",
                message=f"{family} : sequence discontinue, trous en "
                        f"{missing} (le jeu indexe les regions de 1 a "
                        f"{max(indexes)} sans trou)"))
    return issues


def _check_bin_caches(root: Path) -> list[LaunchIssue]:
    """Caches compiles du jeu : un *.yaml.bin SANS son yaml = residu
    (purge par la synchro miroir) ; un .bin a la MEME date que son yaml =
    signature d'une copie avec mtime conserve (vecu 05/10 : le jeu juge le
    cache plus frais et sert l'ANCIEN playfield). Dates seul indice
    possible : le contenu .bin est compile."""
    issues: list[LaunchIssue] = []
    for bin_file in root.rglob("*.yaml.bin"):
        yaml_file = Path(str(bin_file)[:-4])
        if not yaml_file.is_file():
            issues.append(LaunchIssue(
                check="caches", path=str(bin_file.relative_to(root)),
                line=0, severity="warning",
                message="cache .yaml.bin orphelin (yaml absent) : residu a "
                        "purger par la synchronisation"))
            continue
        delta = abs(bin_file.stat().st_mtime - yaml_file.stat().st_mtime)
        if delta <= 1.5:
            issues.append(LaunchIssue(
                check="caches", path=str(bin_file.relative_to(root)),
                line=0, severity="warning",
                message="cache .bin a la meme date que son yaml (copie avec "
                        "mtime conserve : le jeu peut servir l'ANCIEN "
                        "contenu) — relancer la synchronisation"))
    return issues


def _clean_def_name(raw: str) -> str:
    """Commentaires /* */ et # colles au nom (vecu corpus : EGroupsConfig
    263 « Name: TalonGuardianHerd   /* Talon faction */ », Default
    Multiplayer 1461 « Name: FarrPatrolSmall   # 2-3 units, No O2 »)."""
    return re.sub(r'/\*.*?\*/', '', raw).split('#')[0].strip().strip('"').casefold()


def _index_spawn_names(*config_files: Path) -> set[str]:
    """Noms spawnables : groupes EGroup (EGroupsConfig.ecf) ET creatures
    Entity (EClassConfig.ecf) — Entities:/Names: accepte les DEUX (vecu
    corpus : AssaultCyborgDamaged est une Entity vanille, pas un groupe)."""
    names: set[str] = set()
    for f in config_files:
        if not f or not Path(f).is_file():
            continue
        try:
            text = Path(f).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for regex in (_EGROUP_DEF_RE, _SPAWN_ENTITY_RE):
            for m in regex.finditer(text):
                names.add(_clean_def_name(m.group(1)))
    return names


def _iter_ecf_pairs(doc, filename):
    """Toutes les paires (fichier, kind de bloc, propriete, valeur)."""
    def walk(nodes, kind):
        for n in nodes:
            if isinstance(n, EcfBlock):
                k = normalized_kind(n.kind or "").rstrip(",").strip() or kind
                yield from walk(n.children, k)
            elif isinstance(n, EcfProperty):
                for key, v in n.pairs:
                    if key:
                        yield filename, kind, key, str(v)
    yield from walk(doc.nodes, "")


def _index_value_shapes(conf_dir: Path) -> dict:
    """(fichier, kind, propriete) -> {familles} observees dans la VANILLE :
    un « schema » fiable des types de valeurs, sans dependance au moteur
    (qui ne documente pas ses champs)."""
    shapes: dict = {}
    for f in conf_dir.glob("*.ecf"):
        try:
            doc = parse_ecf_file(f)
        except Exception:  # noqa: S112 - ECF illisible : ce check
            continue       # ne juge que les fichiers parsables
        for fn, kind, key, v in _iter_ecf_pairs(doc, f.name):
            shapes.setdefault((f.name, kind, key), set()).add(
                _value_family(v))
    return shapes


def _check_values(root: Path, vanilla_conf: Path | None,
                  rel_prefix: str) -> list[LaunchIssue]:
    """Valeurs dont la FAMILLE contredit tout ce que la vanille observe pour
    la meme propriete (ex. Health: abc) — warning car le corpus officiel
    prouve que le jeu tolere des usages de type differents selon le bloc
    (vecu : EClass param2 bool/int vanille vs EntityShipSV en REX)."""
    if vanilla_conf is None or not vanilla_conf.is_dir():
        return []
    import json
    cache = Path.home() / ".empyrion_editor" / "cache" / "value_shapes.json"
    sig_file = cache.with_suffix(".sig")
    sig = json.dumps([_VALUE_SHAPES_VERSION,
                      sorted(str(p) for p in vanilla_conf.glob("*.ecf"))])
    shapes_van: dict = {}
    if cache.is_file() and sig_file.is_file():
        try:
            if sig_file.read_text(encoding="utf-8") == sig:
                raw = json.loads(cache.read_text(encoding="utf-8"))
                shapes_van = {(a, b, c): set(f) for a, b, c, f in raw}
        except (OSError, ValueError):
            shapes_van = {}
    if not shapes_van:
        shapes_van = _index_value_shapes(vanilla_conf)
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(
                [(a, b, c, sorted(f)) for (a, b, c), f in shapes_van.items()]),
                encoding="utf-8")
            sig_file.write_text(sig, encoding="utf-8")
        except OSError:
            pass
    fallback: dict = {}
    for (f2, _kind, k3), fams in shapes_van.items():
        fallback.setdefault((f2, k3), set()).update(fams)

    issues: list[LaunchIssue] = []
    conf_dir = root / "Content" / "Configuration"
    n_bad = 0
    for f in sorted(conf_dir.glob("*.ecf")) if conf_dir.is_dir() else []:
        try:
            doc = parse_ecf_file(f)
        except Exception:  # noqa: S112 - ECF illisible : ce check
            continue       # ne juge que les fichiers parsables
        for fn, kind, key, v in _iter_ecf_pairs(doc, f.name):
            fams = shapes_van.get((f.name, kind, key)) \
                or fallback.get((f.name, key))
            if not fams:
                continue
            fam = _value_family(v)
            # TOLERANCES prouvees par le corpus officiel :
            # - TOUTE valeur QUOTEE est acceptee par le jeu (il strip les
            #   quotes et parse ; defaut silencieux si illisible) — vecu :
            #   DefReputation « "Friendly" » ou vanilla=num,
            #   LootGroups REX « "meta=4002" », NebulaColors « 0.5f » ;
            # - un booleen litteral se parse partout ou une chaine se parse
            #   (ShowUser: true dans Rise of the Dark Faction officiel)
            if (v.lstrip().startswith('"')
                    or fam in fams
                    or (fam == "bool" and "str" in fams)
                    # - VALUES_TOLERATED : identifiants de type d'entite que
                    #   la vanille n'emploie pas la ou RE2 les met (`param2:
                    #   EntityShipSV` sur AITarget) et que le moteur accepte
                    #   (vecu RE2-FR, 05/11)
                    or (key, v.strip()) in _VALUES_TOLERATED):
                continue
            n_bad += 1
            issues.append(LaunchIssue(
                check="values",
                path=f"{conf_dir.name}/{f.name}",
                line=0, severity="warning",
                message=f"valeur inattendue pour '{key}' : '{v[:40]}' — "
                        f"la vanille n'utilise jamais ce type ici",
            ))
            if n_bad >= 50:
                # garde-fou : un fichier entier mal converti inonderait le bilan
                issues.append(LaunchIssue(
                    check="values", path=f"{conf_dir.name}/{f.name}",
                    line=0, severity="warning",
                    message="plus de 50 valeurs inattendues : verifiez la "
                            "conversion de ce fichier"))
                return issues
    return issues


def _check_numeric_types(root: Path) -> list[LaunchIssue]:
    """Cle a valeur numerique sans attribut 'type:' alors que la MEME cle est
    typee ailleurs dans le fichier : le jeu lit la valeur en string
    ('Error converting property ... Type: System.String', valeur IGNOREE —
    vecu 18/10 : 5 ThrusterForce + 2 HitPoints ecrites nues, propulseurs sans
    poussee ; le dedie ne le voit JAMAIS, il n'instancie pas le monde).
    Blocs avec TemplateRoot exclus (le type vient du template) ; valeurs
    quotees exclues (guillemets = chaine volontaire)."""
    numeric_re = re.compile(r"^-?\d+(\.\d+)?$")
    issues: list[LaunchIssue] = []
    conf_dir = root / "Content" / "Configuration"
    if not conf_dir.is_dir():
        return issues
    n_bad = 0
    for f in sorted(conf_dir.glob("*.ecf")):
        try:
            doc = parse_ecf_file(f)
        except Exception:  # noqa: S112 - ECF illisible : ce check
            continue       # ne juge que les fichiers parsables

        def _collect(block: EcfBlock, acc: list) -> None:
            acc.append(block)
            for c in block.children:
                if isinstance(c, EcfBlock):
                    _collect(c, acc)

        blocks: list[EcfBlock] = []
        for n in doc.nodes:
            if isinstance(n, EcfBlock):
                _collect(n, blocks)

        typed_keys: set[str] = set()
        for b in blocks:
            for child in b.children:
                if not isinstance(child, EcfProperty):
                    continue
                if any(k == "type" for k, _v in child.pairs if k):
                    typed_keys.update(k for k, _v in child.pairs if k)

        for b in blocks:
            # TemplateRoot : le type vient du template. Ref : la propriete
            # ECRASE une valeur heritee typed — c'est la seule combinaison
            # prouvee fatale (la vanille ecrit elle-meme des numeriques nus
            # sans Ref, ex: 'Range: 200' d'armes, et ils fonctionnent).
            if b.get("TemplateRoot") is not None or b.get("Ref") is None:
                continue
            for child in b.children:
                if not isinstance(child, EcfProperty):
                    continue
                if any(k == "type" for k, _v in child.pairs if k):
                    continue
                for k, v in child.pairs:
                    if (k in typed_keys and v is not None
                            and not v.lstrip().startswith('"')
                            and numeric_re.match(v.strip())):
                        n_bad += 1
                        issues.append(LaunchIssue(
                            check="types",
                            path=f"{conf_dir.name}/{f.name}",
                            line=0, severity="warning",
                            message=f"'{k}: {v[:30]}' sans 'type:' alors que "
                                    f"la meme cle est typee ailleurs dans ce "
                                    f"fichier — le jeu la lira en string "
                                    f"(valeur ignoree)",
                        ))
                        break   # une seule alerte par ligne
            if n_bad >= 30:
                issues.append(LaunchIssue(
                    check="types", path=f"{conf_dir.name}/{f.name}",
                    line=0, severity="warning",
                    message="plus de 30 valeurs numeriques sans 'type:' : "
                            "verifiez la conversion de ce fichier"))
                return issues
    return issues


_FIX_UNITS = "core/conflict_warfare.py : pass_space_defense"
_FIX_WAR = "core/conflict_warfare.py : pass_force_attack"
_FIX_SPACE = "core/conflict_warfare.py : pass_space_conflict"


def _check_hygiene(root: Path, vanilla_content: str = "") -> list[LaunchIssue]:
    """Configs ECF/playfield : les deux pieges qui font jeter le moteur ou
    ignorent silencieusement une valeur (fiches cerveau
    empyrion-ecf-bloc-mono-ligne-malformed,
    empyrion-ecf-hitpoints-type-int-obligatoire,
    empyrion-yaml-immobiletask-planetvessel)."""
    from core.config_hygiene import (scan_dialogue_blocs_non_fermes,
                                     scan_dialogue_dup_vars,
                                     scan_dialogue_etats_manquants,
                                     scan_ecf_duplicate_keys,
                                     scan_ecf_valeurs_coupees,
                                     scan_dialogue_fonctions_manquantes,
                                     scan_dialogue_functions,
                                     scan_dialogue_option_cap,
                                     scan_dialogue_script_security,
                                     scan_dialogues_localisation,
                                     scan_status_effect_references,
                                     scan_status_effect_modify_contract,
                                     scan_item_name_localisation,
                                     scan_dialogue_vars, scan_ecf_monoline,
                                     scan_hitpoints_type,
                                     scan_sector_composition,
                                     scan_sectors_header,
                                     scan_sector_double_space,
                                     scan_pda_task_keys,
                                     scan_pda_reward_stack,
                                     scan_resource_spawn_specs,
                                     scan_pda_chapter_doublons,
                                     scan_pda_action_contract,
                                     scan_pda_csv_cles,
                                     scan_pda_task_display,
                                     scan_furnace_input_collisions,
                                     scan_poi_keys,
                                     scan_playfield_legacy_keys,
                                     scan_radial_band_units,
                                     scan_poi_comment_swallow,
                                     scan_space_poi_groups,
                                     scan_sun_warp_targets,
                                     scan_static_probability,
                                     scan_base_attack_stability,
                                     scan_custom_model_damage,
                                     scan_plant_chain,
                                     scan_bundle_prefab_materials,
                                     scan_cristaux_semis,
                                     scan_dark_faction_palette)
    issues: list[LaunchIssue] = []

    monolignes = scan_ecf_monoline(root)
    if monolignes:
        par_fichier = {}
        for name, line in monolignes:
            par_fichier.setdefault(name, []).append(line)
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration", line=0,
            severity="error",
            message=f"{len(monolignes)} bloc(s) ECF ouverts ET fermes sur la "
                    f"meme ligne ({', '.join(f'{n}:{v[0]}' for n, v in list(par_fichier.items())[:4])}"
                    f"{' ...' if len(par_fichier) > 4 else ''}) : lecture "
                    f"avortee « config line N is malformed » puis NRE",
            fix="core/config_hygiene.py : fix_ecf_monoline"))

    doublons = scan_ecf_duplicate_keys(root)
    if doublons:
        vue = ", ".join(f"{v[0]}:{v[2]} (ligne {v[1]})" for v in doublons[:4])
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration", line=0,
            severity="error",
            message=f"{len(doublons)} cle(s) ECF declaree(s) DEUX fois dans le "
                    f"meme bloc ({vue}{' ...' if len(doublons) > 4 else ''}) : "
                    f"« ArgumentException: An item with the same key has "
                    f"already been added » puis NRE au chargement",
            fix="core/config_hygiene.py : fix_ecf_duplicate_keys"))

    coupees = scan_ecf_valeurs_coupees(root)
    if coupees:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=coupees[0][1], severity="error",
            message=f"{len(coupees)} valeur(s) non refermee(s) sur leur "
                    f"ligne ({coupees[0][0]}:{coupees[0][1]}) : le jeu "
                    f"repond « ECF config line N is malformed -- ECF "
                    f"reading aborted! » et TOUT ce qui suit n'est pas "
                    f"charge (etats introuvables, consoles VIDES) — vecu "
                    f"17/11",
            fix="corriger le generateur : une valeur Functions/Output doit "
                "tenir sur une seule ligne (echapper les sauts de ligne)"))

    manquantes = scan_dialogue_fonctions_manquantes(root)
    if manquantes:
        vus = sorted({f"{f} ({a})" for a, f in manquantes})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=0, severity="error",
            message=f"{len(manquantes)} fonction(s) Frontier_* appelee(s) "
                    f"mais jamais declaree(s) dans leur arbre "
                    f"({', '.join(vus[:3])}{' ...' if len(vus) > 3 else ''}) : "
                    f"CS0103 « The name ... does not exist », arbre mort, "
                    f"console VIDE — vecu 17/11",
            fix="declarer la fonction dans le bloc Functions d'un etat de "
                "l'arbre (la fusion en une classe la rend visible partout)"))

    # etats references mais absents : un Dialogues.ecf TRONQUE (regen
    # pendant la session) casse toujours les DERNIERS etats -> le jeu log
    # « Dialogue state definition for X not found! » et les options
    # meurent (vecu 18/11)
    # accolades : un bloc non referme avale tous les etats suivants
    ouverts = scan_dialogue_blocs_non_fermes(root)
    if ouverts:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=0, severity="error",
            message=f"{len(ouverts)} etat(s) de dialogue sans accolade "
                    f"fermante ({', '.join(ouverts[:3])}"
                    f"{' ...' if len(ouverts) > 3 else ''}) : le parseur ECF "
                    f"imbrique les etats suivants dans le bloc et le jeu les "
                    f"declare introuvables (« Dialogue state definition for "
                    f"... not found ») — vecu 18/11",
            fix="ajouter le `}` final du noeud (une seule ligne) : le "
                "generateur doit refermer chaque bloc qu'il ouvre"))

    etats_ko = scan_dialogue_etats_manquants(root)
    if etats_ko:
        vus = sorted({f"{c} (depuis {e})" for e, c in etats_ko})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=0, severity="error",
            message=f"{len(etats_ko)} etat(s) de dialogue reference(s) mais "
                    f"ABSENT(s) du fichier ({', '.join(vus[:3])}"
                    f"{' ...' if len(vus) > 3 else ''}) : log « Dialogue "
                    f"state definition for ... not found », options mortes "
                    f"— fichier tronque ou regen interrompue",
            fix="regenerer le dialogue (Dialogue menu de l'editeur) et "
                "relancer le jeu ; ne jamais regenerer pendant une session"))

    doublons = scan_dialogue_dup_vars(root)
    if doublons:
        vus = sorted({f"{v} ({s[0]} / {s[1]})" for _r, v, s in doublons})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=0, severity="error",
            message=f"{len(doublons)} variable(s) declaree(s) deux fois dans "
                    f"un meme arbre ({', '.join(vus[:3])}"
                    f"{' ...' if len(vus) > 3 else ''}) : CS0102 « already "
                    f"contains a definition », l'arbre entier ne compile plus "
                    f"et la console s'ouvre VIDE — vecu 17/11",
            fix="declarer la variable dans UN seul noeud de l'arbre (la "
                "fusion en une classe la rend visible partout)"))

    fonctions_ko = scan_dialogue_functions(root)
    if fonctions_ko:
        vus = {f"{d} : {t} ({x})" for d, t, x in fonctions_ko}
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=0, severity="error",
            message=f"{len(fonctions_ko)} bloc(s) Functions invalides "
                    f"({', '.join(sorted(vus)[:3])}"
                    f"{' ...' if len(vus) > 3 else ''}) : bare_call = appel "
                    f"nu au lieu d'une declaration (CS0501, classe entiere "
                    f"morte, console vide) ; dup_key = id duplique dans un "
                    f"Dictionary (ArgumentException a l'execution) — vecu "
                    f"17/11",
            fix="Functions ne contient que des DECLARATIONS de membres ; "
                "le declencheur d'entree est le champ Execute: du state"))

    non_decl = scan_dialogue_vars(root)
    if non_decl:
        vus = sorted({f"{d} : {v}" for d, v in non_decl})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf", line=0,
            severity="error",
            message=f"{len(non_decl)} variable(s) C# lues mais jamais "
                    f"declarees dans les fonctions dialogue "
                    f"({', '.join(vus[:4])}"
                    f"{' ...' if len(vus) > 4 else ''}) : CS0103, l'etat ne "
                    f"compile plus, la fonction ne fait rien (aucun message "
                    f"en jeu) et le log client se remplit de « Cannot "
                    f"process 'DialogOption' » — vecu 16/11 : vente container "
                    f"morte, 324 erreurs au log",
            fix="declarer la variable au debut de la fonction generee "
                "(int X = 0;) ou en Variable_N du noeud dialogue"))

    sans_type = scan_hitpoints_type(root)
    if sans_type:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration", line=0,
            severity="warning",
            message=f"{len(sans_type)} HitPoints/Armor sans 'type: int' "
                    f"({sans_type[0][0]}:{sans_type[0][1]}"
                    f"{' ...' if len(sans_type) > 1 else ''}) : valeur stockee "
                    f"en chaine -> « Error converting property ... to an int "
                    f"value » et valeur IGNOREE",
            fix="core/config_hygiene.py : fix_hitpoints_type"))

    # Bloc a modele custom qui herite de Mesh-Damage-N (Mesh/D0..D3 du Ref
    # vanilla) : le moteur logue « Damage model not found », la liste des
    # degats reste vide et le bloc ne peut plus etre retire au multi-outil
    # (vecu 20/11, GeneratorMST4).
    degats = scan_custom_model_damage(root)
    if degats:
        noms = ", ".join(f"{n} (Ref {r})" for n, _l, r in degats[:4])
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=degats[0][1], severity="warning",
            message=f"{len(degats)} bloc(s) a modele custom heritent de "
                    f"Mesh-Damage-N (chemins Mesh/D0..D3 absents du prefab) "
                    f": « Damage model not found » et bloc impossible a "
                    f"retirer au multi-outil ({noms}"
                    f"{' ...' if len(degats) > 4 else ''})",
            fix="core/config_hygiene.py : fix_custom_model_damage"))

    # TextureTable: 5 = palette de Rise of the Dark Faction (textures
    # 296-305, flesh/symelit) : sur un bloc d'un autre scenario elle
    # REMPLACE la palette vanilla du pinceau (vecu 22/11, HullFullLarge).
    palette_df = scan_dark_faction_palette(root)
    if palette_df:
        noms = ", ".join(n for n, _l in palette_df[:4])
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=palette_df[0][1], severity="warning",
            message=f"{len(palette_df)} bloc(s) empruntent TextureTable: 5 "
                    f"(palette Dark Faction, textures 296-305) : le pinceau "
                    f"n'offre plus la palette vanilla de ces blocs ({noms}"
                    f"{' ...' if len(palette_df) > 4 else ''})",
            fix="retirer TextureTable: 5 du bloc (palette RDF) : "
                "IsTextureable: true seul suffit"))

    # UnlockLevel > 25 : le cap joueur est 25 (XP clampee a 500000 dans le
    # client, aucune table de niveaux en config) -> l'objet n'est JAMAIS
    # debloquable par montee de niveau (fiche cerveau
    # unlocklevel-cap-joueur-25, vecu ATL 30/10 : 23 items morts).
    niveau_max = 25
    trop = []
    for name in ("BlocksConfig.ecf", "ItemsConfig.ecf"):
        path = Path(root) / "Content" / "Configuration" / name
        if not path.is_file():
            continue
        for i, ln in enumerate(_read_text(path).split("\n"), 1):
            m = re.match(r"\s*UnlockLevel:[ \t]*(\d+)", ln)
            if m and int(m.group(1)) > niveau_max:
                trop.append(f"{name}:{i} (L{m.group(1)})")
    if trop:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration", line=0,
            severity="warning",
            message=f"{len(trop)} UnlockLevel au-dela de {niveau_max} "
                    f"({', '.join(trop[:4])}{' ...' if len(trop) > 4 else ''}) : "
                    f"cap joueur = {niveau_max} (XP clampee a 500000), l'objet "
                    f"n'est jamais debloquable par niveau — aligner sur "
                    f"<= {niveau_max}"))

    # PlanetVessel (planete) = ImmobileTask ; `Immobile` est la cle du
    # vaisseau SPATIAL : la poser dans playfield_static.yaml fait jeter
    # YamlDotNet et le playfield n'est jamais charge
    playfields = Path(root) / "Playfields"
    coupables = []
    for path in sorted(playfields.glob("*/playfield_static.yaml")) \
            if playfields.is_dir() else []:
        for i, ln in enumerate(_read_text(path).split("\n"), 1):
            if re.match(r"^[ \t]+Immobile:[ \t]*$", ln):
                coupables.append(f"{path.parent.name}:{i}")
    if coupables:
        issues.append(LaunchIssue(
            check="hygiene", path="Playfields", line=0, severity="error",
            message=f"{len(coupables)} PlanetVessel(s) avec 'Immobile:' "
                    f"({', '.join(coupables[:4])}"
                    f"{' ...' if len(coupables) > 4 else ''}) : la cle du "
                    f"vaisseau planetaire est 'ImmobileTask' -> YamlException "
                    f"et playfield jamais charge",
            fix="core/ai_realism.py : pass_space_missions"))

    # Un secteur `SpaceWarpTarget` ne porte QUE sa porte : c'est la forme
    # qu'a produite la reintegration de playfields orphelins du 13/11 (26
    # secteurs avec une lune ou une orbite en plus). Avertissement et non
    # erreur : RE2-FR en porte 59 et se lance, le lien avec le NRE a la
    # creation de partie n'est pas prouve.
    compo = scan_sector_composition(root)
    if compo:
        noms = ", ".join(f"{c[2]} ({c[3]})" for c in compo[:4])
        issues.append(LaunchIssue(
            check="hygiene", path="Sectors/Sectors.yaml", line=compo[0][1],
            severity="warning",
            message=f"{len(compo)} secteur(s) de warp avec une entree "
                    f"playfield en plus de la porte : {noms}"
                    f"{' ...' if len(compo) > 4 else ''} — le corpus n'y met "
                    f"que la porte (lune/orbite posee au meme offset)",
            fix="core/playfield_reintegrate.py : _host_sectors"))

    # Systeme avec soleil mais sans secteur SpaceWarpTarget : le routeur
    # warp vise '<Systeme> [Sun Right]' a l'arrivee, secteur absent ->
    # DirectoryNotFoundException puis exception en boucle, obligation de
    # quitter (vecu 15/11 : systeme SoS converti du legacy sans portes).
    portes = scan_sun_warp_targets(root)
    if portes:
        issues.append(LaunchIssue(
            check="hygiene", path="Sectors/Sectors.yaml", line=portes[0][1],
            severity="error",
            message=f"{len(portes)} systeme(s) avec soleil mais sans "
                    f"secteur SpaceWarpTarget ({', '.join(p[2] for p in portes[:4])}"
                    f"{' ...' if len(portes) > 4 else ''}) : le warp vers ce "
                    f"systeme vise '<Systeme> [Sun Right]' absent -> "
                    f"'Sector for playfield not found' puis exception en "
                    f"boucle, obligation de quitter",
            fix="ajouter 6 secteurs SpaceWarpTarget autour du soleil "
                "(coordonnees [+-4,0,0] / [0,+-4,0] / [0,0,+-4], playfield "
                "type SpaceWarpTarget, nom '<Systeme> [Sun Right/Left/Top/"
                "Bottom/Front/Back]')"))

    # Cle `Probability:` dans les POIs d'un playfield_static : n'existe pas
    # sur PoiData.RandomPoiData/FixedPoiData (seulement SpaceDefenseProbability
    # et les POIs spatiaux) -> refus du playfield entier, scenario impossible
    # a selectionner (vecu 15/11 : 96 statics avec des POIs ajoutes).
    proba = scan_static_probability(root)
    if proba:
        issues.append(LaunchIssue(
            check="hygiene", path=proba[0][0], line=proba[0][1],
            severity="error",
            message=f"{len(proba)} cle(s) 'Probability' dans les POIs de "
                    f"playfield_static.yaml ({', '.join(f'{p[0]}:{p[1]}' for p in proba[:4])}"
                    f"{' ...' if len(proba) > 4 else ''}) : propriete absente de "
                    f"PoiData.RandomPoiData -> 'Property not found' + NRE, "
                    f"scenario impossible a selectionner (sans Probability le "
                    f"POI spawnera toujours : supprimer la ligne)",
            fix="supprimer les lignes 'Probability:' des sections POIs des "
                "playfield_static.yaml (la vanille n'en a aucune)"))

    # POI spatial dont le `GroupName` n'a aucun prefab : le moteur cree un POI
    # sans prefab et la creation de partie casse (NRE PackageSite.IncreaseStub,
    # vecu 13/11 : une cle `GroupName:` restee active dans un bloc commente).
    space = scan_space_poi_groups(root)
    if space:
        issues.append(LaunchIssue(
            check="hygiene", path=space[0][0], line=space[0][1],
            severity="error",
            message=f"{len(space)} `GroupName` de playfield spatial sans "
                    f"prefab ({', '.join(sorted({c[2] for c in space})[:4])}"
                    f"{' ...' if len(space) > 4 else ''}) : le moteur cree un "
                    f"POI sans prefab -> NRE a la creation de partie",
            fix="commenter la cle `GroupName:` orpheline (bloc a moitie "
                "commente) ou fournir un prefab pour le groupe"))

    # Entree POI aplatie dans un commentaire : le moteur ignore la ligne, le
    # POI n'existe pas (vecu 23/11 : 2 donjons perdus sur une lune).
    avalees = scan_poi_comment_swallow(root)
    if avalees:
        issues.append(LaunchIssue(
            check="hygiene", path=avalees[0][0], line=avalees[0][1],
            severity="warning",
            message=f"{len(avalees)} entree(s) POI avalee(s) par un "
                    f"commentaire ({', '.join(f'{f}:{n}' for f, n in avalees[:3])}"
                    f"{' ...' if len(avalees) > 3 else ''}) : sauts de ligne "
                    f"perdus, le POI n'est jamais lu (aucune erreur moteur)",
            fix="reecrire l'entree sur plusieurs lignes (une cle par ligne)"))

    # En-tete du Sectors.yaml perdu : le jeu ne parse plus la galaxie et
    # refuse de lancer (vecu 13/11, reecriture du fichier).
    entete = scan_sectors_header(root)
    if entete:
        issues.append(LaunchIssue(
            check="hygiene", path="Sectors/Sectors.yaml", line=0,
            severity="error",
            message="`Sectors.yaml` sans en-tete `SolarSystems:` : le jeu "
                    "refuse de charger la galaxie (« Property 'Name' not "
                    "found » puis « No sectors specified »)",
            fix="restaurer les premieres lignes du fichier "
                "(`GalaxyMode:`, `Sectors: []`, `SolarSystems:`)"))

    # Cle inconnue dans un bloc POI de playfield.yaml : le moteur refuse le
    # playfield entier (vecu 13/11 : `Name:` dans une section `Random:`).
    poi_cles = scan_poi_keys(root)
    if poi_cles:
        issues.append(LaunchIssue(
            check="hygiene", path=poi_cles[0][0], line=poi_cles[0][1],
            severity="error",
            message=f"{len(poi_cles)} cle(s) inconnue(s) dans un bloc POI : "
                    f"{', '.join(f'{c[0]}:{c[1]} {c[2]}.{c[3]}' for c in poi_cles[:3])}"
                    f"{' ...' if len(poi_cles) > 3 else ''} — le playfield entier "
                    f"est refuse (« Property not found on type PoiData »)",
            fix="retirer la cle, ou la mettre dans la section `Fixed:` si elle "
                "n'existe qu'en POI fixe (Name, Prefab, Pos, Rot)"))

    # Cle inconnue au niveau RACINE d'un playfield.yaml legacy : le type
    # PlayfieldYamlData ne la connait pas, le playfield ne charge pas et le
    # jeu refuse de demarrer (vecu 30/11 : `Resources:` recopie du format
    # space_dynamic ; trouve par le boot du dedie, pas par le lint YAML).
    legacy_cles = scan_playfield_legacy_keys(root)
    if legacy_cles:
        issues.append(LaunchIssue(
            check="hygiene", path=legacy_cles[0][0], line=legacy_cles[0][1],
            severity="error",
            message=f"{len(legacy_cles)} cle(s) de niveau racine inconnue(s) "
                    f"d'un playfield.yaml legacy "
                    f"({', '.join(f'{c[0]}:{c[1]} {c[2]}' for c in legacy_cles[:3])}"
                    f"{' ...' if len(legacy_cles) > 3 else ''}) : le playfield "
                    f"NE CHARGE PAS (« the game will not start correctly »)",
            fix="retirer la cle : PlayfieldYamlData ne connait que les cles du "
                "corpus legacy (une cle du format space_dynamic comme "
                "`Resources:` n'y a pas sa place)"))

    # Bande RadialInfo ecrite en km lue en metres : rayon 1,5-5 m du centre,
    # toujours a moins de 200 m du POI pose en 0,0,0 -> 100 tirages perdus,
    # repli aleatoire et une -ERR- par POI a chaque creation de partie
    # (vecu 02/12 : 39 erreurs, anneaux de stations jamais respectes).
    radial = scan_radial_band_units(root)
    if radial:
        issues.append(LaunchIssue(
            check="hygiene", path=radial[0][0], line=radial[0][1],
            severity="warning",
            message=f"{len(radial)} bande(s) RadialInfo sous 200 m centree(s) "
                    f"sur 0,0,0 ({', '.join(f'{c[0]}:{c[1]} {c[2]:g}-{c[3]:g}' for c in radial[:3])}"
                    f"{' ...' if len(radial) > 3 else ''}) : le moteur lit des "
                    f"unites, pas des km — les 100 tirages echouent (POI a "
                    f"moins de 200 m du centre), repli aleatoire + une erreur "
                    f"par POI a chaque creation de partie",
            fix="reecrire les bornes en unites (3-5 km -> 3000, 5000)"))

    # Cle de niveau TACHE au niveau chapitre du PDA : le deserialiseur refuse
    # TOUT le fichier (aucune mission), sans crash (vecu 13/11).
    pda_cles = scan_pda_task_keys(root)
    if pda_cles:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_cles[0][0], line=pda_cles[0][1],
            severity="error",
            message=f"{len(pda_cles)} cle(s) de niveau tache au niveau "
                    f"chapitre ({', '.join(sorted({c[2] for c in pda_cles}))}) : "
                    f"le moteur rejette le fichier entier — « No or incomplete "
                    f"PDA data », plus aucune mission",
            fix="deplacer la cle dans la tache (indentation 8 espaces)"))

    # Recompense d'item au-dela de la pile : le moteur logue a chaque
    # chargement « Malformed item reward specification ... count too high »
    # (vecu 02/12 : pentaxid 60/120 pour une pile de 50).
    reward_pile = scan_pda_reward_stack(root)
    if reward_pile:
        issues.append(LaunchIssue(
            check="hygiene", path=reward_pile[0][0], line=reward_pile[0][1],
            severity="warning",
            message=f"{len(reward_pile)} recompense(s) d'item au-dela de la "
                    f"pile ({', '.join(f'{c[2]} {c[3]}>{c[4]}' for c in reward_pile[:3])}"
                    f"{' ...' if len(reward_pile) > 3 else ''}) : le moteur "
                    f"logue « Malformed item reward specification ... count "
                    f"too high » et la recompense est mal formee",
            fix="decouper en plusieurs entrees <= StackSize "
                "(ex. pentaxid 60 -> 50 + 10)"))

    # Activation de chapitre PDA sans cible (NearPoi/DialogOption sans
    # Names/Types) : action CAA_*_T:-_N:- jamais declenchable, spam du log
    # client a chaque evaluation du PDA (vecu 14/11, 13 entrees du pack
    # RE2/ATL et de la vanille).
    from core.config_hygiene import scan_pda_activations
    pda_act = scan_pda_activations(root)
    if pda_act:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_act[0][0], line=pda_act[0][1],
            severity="warning",
            message=f"{len(pda_act)} activation(s) de chapitre PDA sans "
                    f"cible ({', '.join(sorted({a[2] + ':' + a[3] for a in pda_act}))}) : "
                    f"jamais declenchables, spam du log client "
                    f"(CAA_*_T:-_N:-)",
            fix="supprimer l'entree (jamais declenchable) ou remplir "
                "Names/Types selon l'intention du chapitre"))

    # Cle de niveau chapitre INCONNUE du schema : YamlDotNet jette tout le
    # fichier, PDA vide, aucune mission (vecu 23/11 : OnActivatePlayfieldOps
    # ecrit sous le chapitre).
    from core.config_hygiene import scan_pda_chapter_keys
    pda_inconnues = scan_pda_chapter_keys(root)
    if pda_inconnues:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_inconnues[0][0],
            line=pda_inconnues[0][1], severity="error",
            message=f"{len(pda_inconnues)} cle(s) inconnue(s) au niveau "
                    f"chapitre PDA "
                    f"({', '.join(sorted({c[2] for c in pda_inconnues}))}) : "
                    f"YamlDotNet rejette TOUT le fichier — « No or "
                    f"incomplete PDA data », PDA vide, plus aucune mission",
            fix="supprimer la cle ou la deplacer au niveau tache (indentation "
                "8 espaces) si elle y existe"))

    # Cle de niveau chapitre/action ecrite au niveau TACHE : TaskData ne la
    # connait pas, YamlDotNet rejette TOUT le fichier (vecu 26/11 : un
    # `Description` sous `TaskTitle` — « Property 'Description' not found on
    # type 'Eleon.Pda.TaskData' », plus aucune mission).
    from core.config_hygiene import scan_pda_task_level_keys
    pda_niv_tache = scan_pda_task_level_keys(root)
    if pda_niv_tache:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_niv_tache[0][0],
            line=pda_niv_tache[0][1], severity="error",
            message=f"{len(pda_niv_tache)} cle(s) inconnue(s) au niveau tache "
                    f"PDA "
                    f"({', '.join(sorted({c[2] for c in pda_niv_tache}))}) : "
                    f"YamlDotNet rejette TOUT le fichier — « Property ... not "
                    f"found on type 'Eleon.Pda.TaskData' », PDA vide, plus "
                    f"aucune mission",
            fix="supprimer la cle de la tache : le texte va dans la "
                "Description de l'action ou du chapitre"))

    # Activation de chapitre par PROXIMITE qui ouvre un dialogue de chapitre :
    # le check reste vrai dans le rayon, le dialogue rejoue en boucle (vecu
    # 23/11 en jeu — fermer et bouger le rouvrait sans fin).
    from core.config_hygiene import scan_pda_proximity_dialogue_loop
    pda_loop = scan_pda_proximity_dialogue_loop(root)
    if pda_loop:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_loop[0][0], line=pda_loop[0][1],
            severity="error",
            message=f"{len(pda_loop)} chapitre(s) active(s) par proximite et "
                    f"porteurs d'un `StartMessage: dlg;` "
                    f"({', '.join(sorted({c[2] for c in pda_loop}))}) : le "
                    f"dialogue se rouvre en boucle tant qu'on reste dans le "
                    f"rayon",
            fix="passer par un chapitre-palier sans dialogue (RepeatConditions"
                " + ChapterData ... Activatable Never) qui chaine le chapitre"
                " de mission"))

    # Dialogue de l'arc « La Ligne de Front » absent de Dialogues.ecf : la
    # mission se valide dans le vide (pas de choix, pas d'epilogue) et le
    # log n'en dit rien (vecu previsible 23/11, scan limite a pda_FL*).
    from core.config_hygiene import scan_pda_missing_dialogues
    pda_dlg = scan_pda_missing_dialogues(root)
    if pda_dlg:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_dlg[0][0], line=pda_dlg[0][1],
            severity="error",
            message=f"{len(pda_dlg)} dialogue(s) de mission introuvable(s) "
                    f"dans Dialogues.ecf "
                    f"({', '.join(sorted({d[2] for d in pda_dlg}))}) : "
                    f"chapitre muet, choix et epilogue jamais affiches",
            fix="relancer `tools/conflict_passes.py --apply` (passe "
                "frontline_dialogues) ou corriger le nom du bloc"))

    # Op de tache PDA laissee NUE (`- InventoryOp: X`) : l'item se lit comme un
    # mapping YAML, le YamlDotNet du jeu rejette TOUT le fichier (vecu 28/11 :
    # contrat de Livraison — prouve contre le jeu lui-meme, client 1.20).
    from core.config_hygiene import (scan_pda_ops_unquoted,
                                     scan_lootgroup_param1_float,
                                     scan_egroup_unknown_classes,
                                     scan_playfield_spawn_classes,
                                     scan_factions_force_attack,
                                     scan_template_duplicate_outputs,
                                     scan_ai_config,
                                     scan_is_hunting_inconnu,
                                     scan_poi_group_blueprints,
                                     scan_tech_tree_headers,
                                     scan_template_variant_recipes)
    pda_ops = scan_pda_ops_unquoted(root)
    if pda_ops:
        issues.append(LaunchIssue(
            check="hygiene", path=pda_ops[0][0], line=pda_ops[0][1],
            severity="error",
            message=f"{len(pda_ops)} op(s) PDA non cotee(s) "
                    f"({', '.join(sorted({o[2].split(':')[0] for o in pda_ops}))}) : "
                    f"un item `Op: valeur` nu est un mapping YAML — YamlDotNet "
                    f"rejette TOUT le fichier — « No or incomplete PDA data », "
                    f"PDA vide, plus aucune mission",
            fix="coter chaque op : `- 'Op: valeur'` (ou la replier en `>-`), "
                "puis relancer `tools/prelaunch_check.py`"))

    # LootGroup : `param1` = QUANTITE (entier), `param2` = probabilite. Un
    # decimal en param1 (« 0.50 ») vient d'une ligne de CONTENEUR recopiee :
    # le chargeur leve « Parsing int error », abandonne le groupe, le
    # conteneur leve « Missing lootgroup », et la structure qui le contient
    # finit en NRE (vecu 02/12 : crash client au chargement d'une partie).
    float_params = scan_lootgroup_param1_float(root)
    if float_params:
        g = sorted({f[2] for f in float_params})
        issues.append(LaunchIssue(
            check="hygiene", path=float_params[0][0], line=float_params[0][1],
            severity="error",
            message=f"{len(float_params)} item(s) de LootGroup avec un "
                    f"decimal en param1 ({', '.join(g[:4])}"
                    f"{'...' if len(g) > 4 else ''}) : dans un LootGroup "
                    f"`param1` est la QUANTITE (entier) et `param2` la "
                    f"probabilite — l'inverse du conteneur. Le chargement "
                    f"leve « Parsing int error », le groupe est perdu et le "
                    f"conteneur qui le cite « Missing lootgroup »",
            fix="echanger : `param1: <quantite>, param2: <probabilite>`"))

    # Membre d'un EGroup absent d'EClassConfig : le chargeur de config logue
    # « Missing entity class internal id=... in group=... in entity groups »
    # puis leve une exception — le scenario ne demarre pas, avant meme le
    # choix du playfield (vecu 03/12 : la passe de realisme avait recopie de
    # RE2-FR les groupes Eden_*/DroneHover*, absents de Frontier-FR).
    egroup_cls = scan_egroup_unknown_classes(root)
    if egroup_cls:
        issues.append(LaunchIssue(
            check="hygiene", path=egroup_cls[0][0], line=egroup_cls[0][1],
            severity="error",
            message=f"{len(egroup_cls)} membre(s) d'EGroup avec une classe "
                    f"absente d'EClassConfig "
                    f"({', '.join(f'{c[2]}.{c[3]}' for c in egroup_cls[:3])}"
                    f"{' ...' if len(egroup_cls) > 3 else ''}) : le chargement "
                    f"leve « Missing entity class ... in group=... in entity "
                    f"groups » et le scenario ne demarre pas",
            fix="retirer le membre fautif ou le remplacer par une classe "
                "definie dans le scenario (les classes Eden_*/DroneHover* de "
                "RE2-FR n'existent pas dans Frontier-FR)"))

    # Classe d'entite citee par un DroneBaseSetup de playfield et absente
    # d'EClassConfig : le spawn du drone ne peut pas se resoudre (vecu 03/12 :
    # 578 references mortes ecrites par les passes de conflit dans Frontier,
    # dont 494 classes spatiales de RE2-FR — aucun controle ne les voyait).
    spawn_cls = scan_playfield_spawn_classes(root)
    if spawn_cls:
        absentes = sorted({c[2] for c in spawn_cls})
        issues.append(LaunchIssue(
            check="hygiene", path=spawn_cls[0][0], line=spawn_cls[0][1],
            severity="warning",
            message=f"{len(spawn_cls)} classe(s) de drone citee(s) par un "
                    f"playfield sans definition dans EClassConfig "
                    f"({', '.join(absentes[:4])}"
                    f"{' ...' if len(absentes) > 4 else ''}) : le spawn ne "
                    f"peut pas se resoudre (drone absent ou -ERR- au "
                    f"chargement du playfield)",
            fix="retirer l'entree ou la remplacer par une classe du scenario "
                "(core/conflict_warfare.py : pass_space_conflict / "
                "pass_faction_conflict)"))

    # Cible d'un `ForceAttack:` absente des factions declarees : le jeu logue
    # « Faction.ecf: faction with name 'X' not found » au demarrage et ignore
    # la relation (vecu 03/12 : `Eden_Defender`, faction joueur de RE2, dans
    # Frontier qui ne la declare pas).
    fa_inconnues = scan_factions_force_attack(root)
    if fa_inconnues:
        issues.append(LaunchIssue(
            check="hygiene", path=fa_inconnues[0][0], line=fa_inconnues[0][1],
            severity="warning",
            message=f"{len(fa_inconnues)} cible(s) de ForceAttack absente(s) "
                    f"des factions declarees "
                    f"({', '.join(f'{c[2]}->{c[3]}' for c in fa_inconnues[:3])}"
                    f"{' ...' if len(fa_inconnues) > 3 else ''}) : le jeu logue "
                    f"« faction with name ... not found » et ignore la relation",
            fix="retirer la cible ou declarer la faction ; le nom de la faction "
                "joueur depend du scenario (Eden_Defender = RE2 seulement)"))

    # Deux templates pour la MEME sortie sur une station commune : le
    # dictionnaire `sortie -> template` de ActivatorSettings.BatchBuildDevice
    # leve « An item with the same key has already been added » a chaque
    # creation de tile entity (vecu 03/12 : capsule de depart, 2x key 2048).
    tpl_dups = scan_template_duplicate_outputs(root)
    if tpl_dups:
        noms = sorted({d[2] for d in tpl_dups})
        issues.append(LaunchIssue(
            check="hygiene", path=tpl_dups[0][0], line=tpl_dups[0][1],
            severity="error",
            message=f"{len(tpl_dups)} template(s) en double pour une meme "
                    f"sortie ({', '.join(noms[:4])}"
                    f"{' ...' if len(noms) > 4 else ''}) : deux recettes du "
                    f"meme objet sur une station commune — le chargeur de "
                    f"device leve « An item with the same key has already "
                    f"been added »",
            fix="ne garder qu'un template par sortie et par station (les "
                "variantes de stations DISJOINTES restent permises)"))

    # IA : cles/valeurs refusees ou ignorees en silence par le moteur
    # (registre ToolboxOptions, BAISensorTarget, BAIController, Mission).
    ai_issues = scan_ai_config(root)
    if ai_issues:
        par_genre = {}
        for genre, chemin, ligne, detail in ai_issues:
            par_genre.setdefault(genre, []).append((chemin, ligne, detail))
        libelles = {
            "ai_task_unknown": ("AITask inconnue", "error",
                                "corriger le nom (registre ToolboxOptions) : le "
                                "moteur leve « AI class not found! » et "
                                "l'entite ne s'initialise pas"),
            "ai_target_unknown": ("AITarget inconnu", "error",
                                  "utiliser EntitiesAround, DroneDetection, "
                                  "PlanetVesselDetection, OnHurt, Entity ou "
                                  "Entity500m"),
            "ai_task_gap": ("numerotation AITask trouee", "warning",
                            "renumeroter AITask-1..N sans trou : le moteur "
                            "s'arrete a la premiere tache absente"),
            "ai_movement": ("MovementController inconnu", "warning",
                            "valeurs acceptees : GroundMovement, BigSizeFly, "
                            "SmallSizeFly, SmallSizeSwim"),
            "ai_attackable": ("tokens d'AttackableTypes ignores", "warning",
                              "seuls 9 types sont reconnus ; retirer les "
                              "autres ou viser via AITarget EntitiesAround"),
            "ai_mission": ("Mission inconnue", "warning",
                           "seules SpacePatrol, Freighter et Immobile "
                           "construisent une sous-tache"),
            "ai_behavior_unknown": ("arbre de comportement inconnu du moteur",
                                    "warning",
                                    "corriger le chemin (Actions/... vs "
                                    "Activities/...) ou retirer l'entree : le "
                                    "moteur logue « Behavior does not exists » "
                                    "et ignore le prechargement"),
            "ai_behavior_pool": ("arbre absent de BAIConfig", "warning",
                                 "ajouter l'arbre a BAIConfig.ecf (prechargement : "
                                 "sinon chargement au premier spawn)"),
            "ai_hint_level": ("IsHunting/IsScavenger hors Hints", "warning",
                              "deplacer la cle dans le bloc `{ Child Hints` "
                              "(le moteur la lit la)"),
        }
        for genre, items in par_genre.items():
            titre, severite, fix = libelles[genre]
            ex = ", ".join(d[2] for d in items[:3])
            issues.append(LaunchIssue(
                check="hygiene", path=items[0][0], line=items[0][1],
                severity=severite,
                message=f"{len(items)} {titre} ({ex}"
                        f"{' ...' if len(items) > 3 else ''})",
                fix=fix))

    # Especes avec IsHunting > 0 absentes de la vanille : leur variante
    # de chasse PlanetLife n'existe pas dans le client -> behavior null
    # -> NRE JoinDrive au chargement du playfield (vecu AlienBug03).
    is_hunt = scan_is_hunting_inconnu(root)
    if is_hunt:
        issues.append(LaunchIssue(
            check="hygiene", path=is_hunt[0][1], line=is_hunt[0][2],
            severity="warning",
            message=f"{len(is_hunt)} IsHunting sur une espece sans variante de chasse dans le client ({is_hunt[0][0]}, {', '.join(x[0] for x in is_hunt[:3])}{' ...' if len(is_hunt) > 3 else ''}) : behavior null, NRE JoinDrive au chargement",
            fix="retirer IsHunting de ces especes (leurs arbres de chasse PlanetLife n'existent pas dans le client ; les especes vanille de chasse, Raptor/Otyugh/Talon*, les ont)"))

    # Amplificateurs scenario du bug de recyclage des cibles IA (08/12) :
    # cible partagee entre allis, transports d'attaque bon marche.
    stab = scan_base_attack_stability(root)
    if stab:
        issues.append(LaunchIssue(
            check="hygiene", path=stab[0][0], line=stab[0][1],
            severity="warning",
            message=f"{len(stab)} amplificateur(s) du crash IA en attaque "
                    f"({', '.join(a[2] for a in stab[:3])}"
                    f"{' ...' if len(stab) > 3 else ''}) : « ArgumentNullException "
                    f"... key » en boucle en jeu",
            fix="core/config_hygiene.py : FriendAlertRadius/Probability a 0, "
                "transport d'attaque a 16 points (vanille)"))

    # `BlueprintFileNames` d'un groupe de POI : un .epb absent, ou dont
    # l'en-tete n'a pas de nom interne, est ignore par le moteur
    # (« Blueprint with filename ... not found »).
    bp_ko = scan_poi_group_blueprints(root)
    if bp_ko:
        issues.append(LaunchIssue(
            check="hygiene", path=bp_ko[0][0], line=bp_ko[0][1],
            severity="error",
            message=f"{len(bp_ko)} blueprint(s) de groupe de POI inutilisable(s) "
                    f"({', '.join(f'{c[2]}.{c[3]}' for c in bp_ko[:3])}"
                    f"{' ...' if len(bp_ko) > 3 else ''}) : .epb absent ou sans "
                    f"nom d'en-tete — le moteur ignore le groupe",
            fix="pointer le groupe vers un prefab dont l'en-tete porte un Name"))

    # `SpawnResource` d'un POI citant une ressource absente du
    # `RandomResources` du playfield : le moteur logue « No specification of
    # random resource » et ne pose aucun gisement (vecu 11/12).
    spawn_ko = scan_resource_spawn_specs(root)
    if spawn_ko:
        issues.append(LaunchIssue(
            check="hygiene", path=spawn_ko[0][0], line=spawn_ko[0][1],
            severity="warning",
            message=f"{len(spawn_ko)} ressource(s) citee(s) par des "
                    f"`SpawnResource` de POI sans specification dans "
                    f"`RandomResources` ({', '.join(c[2] for c in spawn_ko[:3])}"
                    f"{' ...' if len(spawn_ko) > 3 else ''}) : le moteur "
                    f"alerte « No specification of random resource » et ne "
                    f"pose aucun gisement",
            fix="declarer la ressource dans `RandomResources` du playfield, ou "
                "y poser une spec `CountMinMax: [ 0, 0 ]` pour taire l'alerte"))

    # Doublons de ChapterTitle dans le PDA : cle unique du chargeur, le
    # doublon leve au chargement du scenario (vecu 11/12, crash Dictionary).
    doublons = scan_pda_chapter_doublons(root)
    if doublons:
        issues.append(LaunchIssue(
            check="hygiene", path=doublons[0][0], line=doublons[0][1],
            severity="error",
            message=f"{len(doublons)} chapitre(s) PDA en DOUBLE "
                    f"({', '.join(c[2] for c in doublons[:3])}"
                    f"{' ...' if len(doublons) > 3 else ''}) : le chargeur PDA "
                    f"construit un dictionnaire par titre de chapitre, le "
                    f"doublon leve au chargement du scenario",
            fix="un seul exemplaire de chaque chapitre : supprimer le "
                "doublon dans Extras/PDA/PDA.yaml"))

    # Menu de dialogue : le jeu n'affiche que les 12 premieres options, les
    # suivantes sont invisibles SANS erreur (vecu 12/12 : la prime des
    # archives en 13e position n'est jamais apparue).
    trop = scan_dialogue_option_cap(root)
    if trop:
        issues.append(LaunchIssue(
            check="hygiene", path=trop[0][0], line=trop[0][1],
            severity="warning",
            message=f"{len(trop)} dialogue(s) a plus de 12 options "
                    f"({', '.join(d + ' : ' + str(nb) for _, _, d, nb in trop[:3])}"
                    f"{' ...' if len(trop) > 3 else ''}) : le menu du jeu "
                    f"n'affiche que les 12 premieres, sans aucune erreur",
            fix="ramener le dialogue a 12 options maximum (deplacer les "
                "entrees en trop dans un sous-menu atteignable)"))

    # Localisation des dialogues Frontier : les textes sont des CLES
    # resolues par langue via Dialogues.csv — une cle absente ou incomplete
    # s'affiche BRUTE a l'ecran (les joueurs voient « fc_com_... »).
    loc = scan_dialogues_localisation(root)
    if loc:
        issues.append(LaunchIssue(
            check="hygiene",
            path=str(root / 'Content' / 'Configuration' / 'Dialogues.csv'),
            line=0, severity="error",
            message=f"{len(loc)} cle(s) de dialogue absente(s) ou "
                    f"incomplete(s) dans Dialogues.csv "
                    f"({', '.join(c + ' : ' + mo for _, c, _, mo in loc[:3])}"
                    f"{' ...' if len(loc) > 3 else ''}) : la cle s'affiche "
                    f"brute en jeu pour la langue manquante",
            fix="regenerer les consoles (regen_apps puis "
                "console_traders.regen) : elles reecrivent les lignes "
                "FR/EN/DE/RU de Dialogues.csv"))

    # Contrat des actions PDA (client 1.20.1) : sans Description le chapitre
    # est retire au chargement ; `InventoryContainsCountOfItem` sans Names
    # fait un NRE a chaque evenement d'inventaire ; `ItemsPickedUp` avec
    # Names ne progresse jamais (vecu 12/12, quete des artefacts).
    contrat = scan_pda_action_contract(root)
    mortes = [c for c in contrat if c[4] == "error"]
    if mortes:
        issues.append(LaunchIssue(
            check="hygiene", path=mortes[0][0], line=mortes[0][1],
            severity="error",
            message=f"{len(mortes)} action(s) PDA MORTE(s) "
                    f"({', '.join(c[2] + ' : ' + c[3] for c in mortes[:2])}"
                    f"{' ...' if len(mortes) > 2 else ''})",
            fix="respecter le contrat du Check : une action a toujours une "
                "Description ; InventoryContainsCountOfItem porte Names "
                "[Player] et un seul Types ; ItemsPickedUp ne porte jamais "
                "Names"))
    bruit = [c for c in contrat if c[4] != "error"]
    if bruit:
        issues.append(LaunchIssue(
            check="hygiene", path=bruit[0][0], line=bruit[0][1],
            severity="warning",
            message=f"{len(bruit)} action(s) `InventoryContainsCountOfItem` "
                    f"multi-Types ({', '.join(c[2] for c in bruit[:3])}"
                    f"{' ...' if len(bruit) > 3 else ''}) : l'action marche, "
                    f"mais le moteur logue « Cannot create ... action - please "
                    f"use exactly one Type » a chaque activation",
            fix="une action par type (elles s'activent en parallele dans une "
                "tache non ordonnee), comme la tache vanille pda_OeWKKCG"))

    # Cles `pda_*` citees par un chapitre et absentes du CSV : le PDA affiche
    # la cle brute, sans erreur au log (vecu 12/12 : 66 cles).
    cles = scan_pda_csv_cles(root)
    if cles:
        issues.append(LaunchIssue(
            check="hygiene", path=cles[0][0], line=cles[0][1],
            severity="error",
            message=f"{len(cles)} cle(s) PDA absente(s) du CSV "
                    f"({', '.join(c[2] for c in cles[:3])}"
                    f"{' ...' if len(cles) > 3 else ''}) : le PDA affiche la "
                    f"cle brute, sans aucune erreur au log",
            fix="ajouter chaque cle citee dans Extras/PDA/PDA.csv "
                "(le generateur des textes doit suivre le chapitre)"))

    # Tache PDA qui affiche plus de 10 actions : une ligne par action dans le
    # suivi HUD (vecu 12/12, quete des artefacts : 22 lignes).
    longues = scan_pda_task_display(root)
    if longues:
        issues.append(LaunchIssue(
            check="hygiene", path=longues[0][0], line=longues[0][1],
            severity="warning",
            message=f"{len(longues)} tache(s) PDA trop longue(s) sur le HUD "
                    f"({', '.join(t + ' : ' + str(nb) + ' actions' for _, _, t, nb in longues[:3])}"
                    f"{' ...' if len(longues) > 3 else ''}) : une ligne par "
                    f"action dans le suivi HUD",
            fix="DisplayTitle: false sur les actions a ne plus montrer : "
                "elles restent evaluees et cochees dans la fenetre du PDA"))

    # Map du four : deux templates Furn a entree unique + BaseItem sur la
    # MEME entree = `Dictionary.Add` jette (DeployIcon), four casse au
    # premier contact (vecu 11/12, evite de justesse sur la pierre).
    four_ko = scan_furnace_input_collisions(root)
    if four_ko:
        issues.append(LaunchIssue(
            check="hygiene", path=four_ko[0][0], line=four_ko[0][1],
            severity="error",
            message=f"{len(four_ko)} collision(s) d'ENTREE dans la map du "
                    f"four ({', '.join(c[2] + ': ' + '+'.join(c[3]) for c in four_ko[:3])}"
                    f"{' ...' if len(four_ko) > 3 else ''}) : un seul template "
                    f"Furn a entree unique + BaseItem par item d'entree, sinon "
                    f"`Dictionary.Add` leve a la construction de la map et le "
                    f"four est casse",
            fix="une seule conversion par item d'entree : viser des entrees "
                "distinctes (roche specifique par minerai) ou retirer Furn "
                "du Target des recettes en trop"))

    # Ecran F3 : 9 en-tetes de niveau maximum par categorie ; au-dela les
    # noeuds restent places mais les derniers en-tetes ne sont pas dessines
    # (vecu 04/12 : CV 11 niveaux -> 20/25 sans libelle, arbre « limite a 15 »).
    tech_ko = scan_tech_tree_headers(root)
    if tech_ko:
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{tech_ko[0][0]}",
            line=0, severity="warning",
            message=" ; ".join(f"{cat}: {det}" for _f, cat, det in tech_ko[:3])
                    + f"{' ...' if len(tech_ko) > 3 else ''} — l'ecran F3 ne "
                    "dessine que 9 en-tetes de niveau par categorie : les "
                    "derniers niveaux n'ont pas de libelle (les noeuds, eux, "
                    "sont places) — vecu 04/12 sur l'arbre CV",
            fix="ramener les niveaux hors echelle (8, 11, 17...) sur l'echelle "
                "du jeu 1/3/5/7/10/12/15/20/25, pour rester a 9 niveaux "
                "distincts par categorie"))

    # Variante (`TemplateRoot`) avec son propre Template : elle apparait
    # deux fois dans le constructeur (objet craftable + choix au clic droit
    # du bloc groupe), contrairement aux variantes T1. Vecu 04/12 : 23
    # recettes T2 en trop.
    var_ko = scan_template_variant_recipes(root)
    if var_ko:
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{var_ko[0][0]}",
            line=var_ko[0][1], severity="warning",
            message=f"{len(var_ko)} template(s) craftent une VARIANTE "
                    f"(`TemplateRoot`) au lieu du bloc groupe "
                    f"({', '.join(v[2] for v in var_ko[:4])}"
                    f"{' ...' if len(var_ko) > 4 else ''}) : double entree "
                    f"dans le constructeur (craft separe + clic droit) — "
                    f"vecu 04/12 sur les variantes de tourelles T2",
            fix="supprimer ces Templates : seule la base (bloc groupe sans "
                "TemplateRoot) doit avoir une recette, la variante herite "
                "via TemplateRoot"))

    # Deux playfields SPATIAUX dans un meme secteur : jamais dans le corpus
    # vanille (0 sur 360). Le second fait creer au moteur un POI sans donnees
    # de playfield -> NRE a la creation de partie, systematique (vecu 13/11).
    # Avertissement : RE2-FR en porte 23 (`SpaceWarpTargetFixed` + orbite) et
    # se lance, la combinaison exacte qui casse n'est pas cernee.
    doubles = scan_sector_double_space(root)
    if doubles:
        noms = ", ".join(f"{c[1]} ({'/'.join(c[2])})" for c in doubles[:3])
        issues.append(LaunchIssue(
            check="hygiene", path="Sectors/Sectors.yaml", line=0,
            severity="warning",
            message=f"{len(doubles)} secteur(s) avec PLUSIEURS playfields "
                    f"spatiaux : {noms}{' ...' if len(doubles) > 3 else ''} — "
                    f"le corpus vanille n'en met jamais deux (le second peut "
                    f"faire casser la creation de partie)",
            fix="deplacer le playfield en trop dans son propre secteur"))

    # Cle de localisation d'un bloc Frontier absente : le jeu affiche le nom
    # technique au lieu du libelle (cosmetique, vecu 18/11 : l'atelier etait
    # installe sans ses cles, et la regen commerce purgeait `Frontier_*`).
    from core.config_hygiene import scan_blocs_frontier_loc
    loc_manquante = scan_blocs_frontier_loc(root)
    if loc_manquante:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=0, severity="warning",
            message=f"{len(loc_manquante)} bloc(s) Frontier sans libelle dans "
                    f"Extras/Localization.csv "
                    f"({', '.join(f'{b} -> {k}' for b, k in loc_manquante[:3])}"
                    f"{' ...' if len(loc_manquante) > 3 else ''}) : le jeu "
                    f"affiche le nom technique",
            fix="core/console_apps.py : regen_apps"))

    # Decoration de biome rendue visible : le jeu charge ses prefabs de biome
    # au playfield et crashe (NRE dans InstancingManager.AddPrefab). Vecu
    # 18/11 : HollywoodJuniperDesktop passe en ShowUser: Yes -> crash Akua.
    from core.config_hygiene import scan_deco_showuser
    deco_visibles = scan_deco_showuser(root)
    if deco_visibles:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=0, severity="error",
            message=f"{len(deco_visibles)} decoration(s) de biome rendue(s) "
                    f"visible(s) ({', '.join(n for n, _s in deco_visibles[:4])}"
                    f"{' ...' if len(deco_visibles) > 4 else ''}) : le "
                    f"chargement du playfield crashe en NullReferenceException "
                    f"(InstancingManager.AddPrefab)",
            fix="remettre ShowUser: No sur ces blocs (ou retirer la ligne "
                "ShowUser pour heriter du parent)"))

    # Rayon de creusement des Driller : cap moteur a 5. Vecu 23/11 :
    # DrillAttachmentCVT2Weapon avec Radius: 8 -> log client 5232
    # "Driller id=1481: Radius must be less or equal 5", le forage reste
    # silencieusement au cap (pas de crash, donnee ignoree).
    from core.config_hygiene import scan_driller_radius
    driller = scan_driller_radius(root)
    if driller:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/ItemsConfig.ecf",
            line=0, severity="warning",
            message=f"{len(driller)} Driller avec Radius > 5 "
                    f"({', '.join(f'{n}:{r}' for n, r in driller[:4])}"
                    f"{' ...' if len(driller) > 4 else ''}) : le moteur "
                    f"refuse la valeur, le forage reste au cap",
            fix="reduire Radius a <= 5 (log moteur 'Radius must be less "
                "or equal 5')"))

    # --- politique de regeneration des POI (ressources en tension) ---
    # RegenAfter laisse a 720 sur un POI de combat = ressources infinies : le
    # jeu ne s'en plaint pas, le design fuit. Politique : ancres SpawnPOINear,
    # marchands et vaisseaux intacts, mines a 72 h, le reste definitif.
    from core.config_hygiene import scan_regen_policy
    hors_regen = scan_regen_policy(root)
    if hors_regen:
        par_pf = {}
        for pf, line, name, old, want in hors_regen:
            par_pf.setdefault(pf, f"{name}:{old}->{want}")
        issues.append(LaunchIssue(
            check="regen", path="Playfields", line=hors_regen[0][1],
            severity="warning",
            message=f"{len(hors_regen)} POI hors politique de regeneration "
                    f"({len(par_pf)} playfields, ex. "
                    f"{', '.join(f'{k} {v}' for k, v in list(par_pf.items())[:3])}"
                    f"{' ...' if len(par_pf) > 3 else ''}) : ils reviennent au "
                    f"lieu de se recuperer une fois — ressources infinies",
            fix="tools/regen_passes.py --scenario <scenario> --apply"))

    # --- references ECF (crashs du 12/11) : type de bloc etranger au fichier,
    # Material absent du scenario, entrees de conteneur hors plage. Les deux
    # premiers abandonnent le playfield puis crashent le jeu (Exception /
    # IndexOutOfRangeException dans EcfFile.ParseLines, puis
    # NullReferenceException dans DeployPciture) sans nommer le fichier. ---
    from core.config_hygiene import (BASE_CONFIG, scan_container_slots,
                                     scan_ecf_braces, scan_ecf_openline,
                                     scan_ecf_types, scan_loot_references,
                                     scan_poi_near_range,
                                     scan_spawnzone_schema)
    from core.config_hygiene import scan_pda_sequences
    for fichier, ligne, cle in scan_pda_sequences(root):
        issues.append(LaunchIssue(
            check="pda", path=f"Extras/PDA/{fichier}", line=ligne,
            severity="error",
            message=f"'{cle}:' doit etre une SEQUENCE ('- ...'), pas un "
                    f"mapping : YamlDotNet jette « Expected 'SequenceStart', "
                    f"got 'MappingStart' » et le PDA entier n'est plus charge "
                    f"(crash au chargement) — vecu 12/11",
            fix="prefixer l'entree par '- ' (ex. '  - Check: ...')"))
    for pfname, fichier, ligne in scan_spawnzone_schema(root):
        issues.append(LaunchIssue(
            check="playfields", path=f"Playfields/{pfname}/{fichier}", line=ligne,
            severity="error",
            message="item de 'SpawnRateZones:' portant une propriete de "
                    "SpawnZoneData (BiomesExcluded / SpawnOnlyIfPoiIsAlien / "
                    "Entities) : le jeu leve « Property 'BiomesExcluded' not "
                    "found on type 'SpawnRateZoneData' », refuse le playfield "
                    "(« unknown playfield type Undefined ») et crashe au "
                    "chargement des planetes — vecu 12/11 (en-tete "
                    "'SpawnZones:' commente par erreur)",
            fix="restaurer l'en-tete 'SpawnZones:' de ces items (ou supprimer "
                "le bloc entier, jamais commenter une seule ligne d'en-tete)"))
    for pfname, fichier, ligne, detail in scan_poi_near_range(root):
        issues.append(LaunchIssue(
            check="playfields", path=f"Playfields/{pfname}/{fichier}", line=ligne,
            severity="warning",
            message=f"`SpawnPOINearRange: {detail}` : Min superieur au Max — "
                    f"le placeur lit le Min seul (anneau a distance fixe) ; "
                    f"hors de la carte, le POI echoue apres 100/2000 essais "
                    f"et ses enfants `SpawnPOINear` en cascade « could not be "
                    f"placed » — vecu 04/12 sur GS_ConflictArid",
            fix="ecrire [min, max] dans l'ordre (ex. [1500, 3500])"))
    # Materiau d'entite absent du MaterialConfig du scenario : le moteur ne
    # trouve aucune definition et retombe sur un comportement par defaut, sans
    # rien ecrire au log (vecu 12/11 : 24 entites en 'Mechanical').
    from core.config_hygiene import scan_entity_materials
    inconnus = scan_entity_materials(root)
    if inconnus:
        mats = sorted({m for _f, _l, _e, m in inconnus})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/EClassConfig.ecf", line=0,
            severity="warning",
            message=f"{len(inconnus)} entite(s) utilisent un materiau absent du "
                    f"MaterialConfig ({', '.join(mats[:6])}"
                    f"{' ...' if len(mats) > 6 else ''}) : le moteur ne trouve "
                    f"aucune definition, aucune erreur au log, et la resistance "
                    f"aux degats retombe sur le defaut — vecu 12/11",
            fix="declarer ces materiaux dans MaterialConfig.ecf ou pointer une "
                "entite existante (ex. metal), voir docs/limites_moteur.md"))

    # Templates "feuille" (Stop / sans Continue / sans inputs) : le
    # deconstructeur rend l'objet LUI-MEME au lieu des ingredients, sans
    # aucune erreur au log (vecu 25/11 : semantique DeconOverride verifiee
    # dans SymbolService.CleanActivator).
    from core.config_hygiene import scan_decon_feuilles
    feuilles = scan_decon_feuilles(root)
    if feuilles:
        vus = sorted({f"{n} ({r})" for n, r in feuilles})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Templates.ecf", line=0,
            severity="warning",
            message=f"{len(feuilles)} objet(s) non deconstructible(s) : le "
                    f"deconstructeur rend l'objet lui-meme au lieu de ses "
                    f"ingredients ({', '.join(vus[:6])}"
                    f"{' ...' if len(vus) > 6 else ''})",
            fix="poser DeconOverride: Continue (ou remplir les inputs vides), "
                "voir tools/_decon_tout.py et docs/limites_moteur.md"))

    # Boucles de decomposition (A -> B -> ... -> A) : la recursion du
    # deconstructeur ne termine pas -> stack overflow -> crash NATIF du
    # client sans message (vecu 25/11 soir : CrushedStone -> RockDust ->
    # CrushedStone, WoodLogs -> WoodPlanks -> WoodLogs, 2 NPC auto-refs).
    from core.config_hygiene import scan_decon_cycles
    boucles = scan_decon_cycles(root)
    if boucles:
        vus = [" -> ".join(c[0]) for c in boucles]
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Templates.ecf", line=0,
            severity="error",
            message=f"{len(boucles)} boucle(s) de decomposition "
                    f"({', '.join(vus[:3])}{' ...' if len(vus) > 3 else ''}) : "
                    f"la recursion du deconstructeur ne termine pas, le "
                    f"client crash nativement sans message des qu'un objet "
                    f"de la boucle est deconstruit — vecu 25/11 soir",
            fix="casser la boucle : supprimer un template de la chaine (il "
                "devient ignore silencieusement) ou retirer le flag "
                "BaseItem/auto-reference, voir docs/limites_moteur.md"))

    for fichier, ligne in scan_ecf_openline(root):
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{fichier}", line=ligne,
            severity="error",
            message="bloc ECF dont la declaration n'est PAS sur la ligne du "
                    "'{ ' (forme '{\\n  +Type Nom: …') : le chargeur lit le "
                    "type sur cette ligne, sort du tableau "
                    "(« IndexOutOfRangeException » dans EcfFile.ParseLines) "
                    "puis le jeu crashe — vecu 12/11 avec des LootGroup",
            fix="recoller l'element sur la ligne du '{' : '{ +Type ...'"))
    for fichier, ligne, detail in scan_ecf_braces(root):
        trop = "fermante en trop" in detail
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{fichier}", line=ligne,
            # une fermante en trop coupe la lecture du fichier ; un bloc
            # laisse ouvert en fin de fichier est referme implicitement par le
            # moteur (tolere, mais fatal si du contenu suit).
            severity="error" if trop else "warning",
            message=(f"accolade desequilibree ({detail}) : le chargeur logue "
                     f"« ECF config Element contains an unexpected '}}' ... -- "
                     f"ECF reading stopped » puis ignore le fichier ENTIER "
                     f"(« Config file {Path(fichier).stem} missing ») — vecu "
                     f"04/12 sur BAIConfig.ecf" if trop else
                     f"accolade desequilibree ({detail}) : bloc laisse ouvert "
                     f"en fin de fichier — le moteur le referme a l'EOF "
                     f"(tolere aujourd'hui), mais un bloc non ferme au milieu "
                     f"du fichier avale tous les suivants"),
            fix="reparer la paire d'accolades du bloc (une accolade seule par "
                "ligne, jamais supprimee sans sa paire), puis relancer "
                "tools/prelaunch_check.py"))
    # la base de reference suit le `vanilla_content` transmis : sans jeu
    # installe (CI), le scan doit rester testable avec une base synthetique
    base_cfg = (Path(vanilla_content) / "Configuration" if vanilla_content
                else BASE_CONFIG)
    for fichier, types in scan_ecf_types(root, base_cfg):
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{fichier}", line=0,
            severity="error",
            message=f"type(s) de bloc {', '.join(types)} absent(s) de la "
                    f"vanille dans {fichier} : le chargeur ECF sort du tableau "
                    f"(« IndexOutOfRangeException » dans EcfFile.ParseLines), "
                    f"playfield abandonne puis crash — vecu 12/11 avec des "
                    f"LootGroup ecrits dans Containers.ecf",
            fix="deplacer chaque bloc dans son fichier (LootGroup -> "
                "LootGroups.ecf)"))
    hors_plage = scan_container_slots(root)
    if hors_plage:
        ids = sorted({str(cid) for _f, cid, _i in hors_plage})
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Containers.ecf",
            line=0, severity="warning",
            message=f"{len(hors_plage)} entree(s) au-dela de l'index 19 "
                    f"(conteneurs {', '.join(ids[:6])}"
                    f"{' ...' if len(ids) > 6 else ''}) : le moteur boucle sur "
                    f"les index 0..19, ces lignes ne sont jamais lues (contenu "
                    f"mort — vecu 12/11)",
            fix="reecrire le surplus en LootGroup + Group_ d'un index libre"))
    for sev, chemin, message, correctif in scan_loot_references(root):
        issues.append(LaunchIssue(
            check="hygiene", path=chemin, line=0, severity=sev,
            message=message, fix=correctif))

    # Status effects references mais non definis : un Buff consomme, une
    # cure Debuff ou une reference interne (OnExpired, Mutex, Requires,
    # Actions: buff()) sans bloc dans StatusEffects.ecf est ignore
    # silencieusement — le buff ne s'applique jamais, sans erreur au log.
    refs = scan_status_effect_references(root)
    if refs:
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{refs[0][0]}",
            line=refs[0][1], severity="warning",
            message=f"{len(refs)} reference(s) a un status effect "
                    f"inexistant ({', '.join(n + ' via ' + c for _, _, n, c in refs[:3])}"
                    f"{' ...' if len(refs) > 3 else ''}) : le buff/cure ne "
                    f"s'applique jamais, sans aucune erreur au log du jeu",
            fix="definir le bloc { StatusEffect Name: ... } manquant ou "
                "corriger le nom reference (les defs sont dans "
                "StatusEffects.ecf)"))

    # Contrat des childs Modify : sans Amount/SetValue/ModifyMaxValue le
    # resolveur jette « Modify must have a ModifyMaxValue or Value
    # property! » et avorte la lecture de StatusEffects.ecf — tous les
    # effets suivants deviennent « Unknown temp effect » (vecu 13/12 :
    # la cle « MaxModify » de l'en-tete documente n'existe pas cote
    # moteur, la vraie est ModifyMaxValue).
    modif_ko = scan_status_effect_modify_contract(root)
    if modif_ko:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/StatusEffects.ecf",
            line=modif_ko[0][0], severity="error",
            message=f"{len(modif_ko)} child(s) Modify sans valeur "
                    f"applicative ({', '.join(e + ' : ' + c for _, e, c in modif_ko[:2])}"
                    f"{' ...' if len(modif_ko) > 2 else ''}) : « Modify must "
                    f"have a ModifyMaxValue or Value property! » au "
                    f"lancement, lecture du fichier avortee et effets "
                    f"suivants « Unknown temp effect »",
            fix="chaque child Modify porte Amount, SetValue ou "
                "ModifyMaxValue (+ NumberOperationType: Flat|Factor pour "
                "ModifyMaxValue — la doc dit Float, l'enum reel est Flat)"))
    # Nom d'objet : le jeu resout la cle = le Name de l'item dans
    # Extras/Localization.csv ; sans ligne, la CLE BRUTE s'affiche dans
    # l'inventaire et le commerce (vecu 13/12 : 69 licences marchands).
    noms = scan_item_name_localisation(root, vanilla_content)
    if noms:
        issues.append(LaunchIssue(
            check="hygiene", path=f"Content/Configuration/{noms[0][0]}",
            line=noms[0][1], severity="warning",
            message=f"{len(noms)} objet(s) visible(s) sans nom localise "
                    f"({', '.join(n + ' : ' + m for _f, _l, n, m in noms[:3])}"
                    f"{' ...' if len(noms) > 3 else ''}) : le jeu affiche la "
                    f"cle brute (« Frontier_Licence_X ») dans l'inventaire, "
                    f"le commerce et les recettes",
            fix="ajouter une ligne FR/EN/DE/RU pour chaque Name d'objet dans "
                "Extras/Localization.csv (le fichier du scenario recouvre "
                "celui du jeu : 0 cle de base ne doit manquer)"))

    # Culture : `Next`/`OnHarvest` vers un bloc absent = plante qui ne pousse
    # jamais ou recolte muette ; `FertileLevel` au-dessus de tout materiau =
    # plante morte partout ; `SizeInBlocks` en dalle verticale = axes X,Y,Z
    # confondus ; `GrowthTimeInfo` different de la chaine = infobulle de
    # duree fausse. Aucune ligne au log, d'ou le scan (vecu 13/12).
    plantes_ko = scan_plant_chain(root)
    casses = [p for p in plantes_ko if p[1] in ("next", "onharvest")]
    if casses:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=0, severity="error",
            message=f"{len(casses)} maillon(s) de culture casse(s) "
                    f"({', '.join(f'{b} : {d}' for b, _c, d in casses[:4])}"
                    f"{' ...' if len(casses) > 4 else ''}) : `Next`/`OnHarvest` "
                    f"nomme un bloc absent — la plante reste au Stage1 ou la "
                    f"recolte ne rend rien, sans une ligne au log",
            fix="corriger le nom du maillon (nom exact du bloc) ; scan : "
                "core/config_hygiene.py : scan_plant_chain"))
    steriles = [p for p in plantes_ko if p[1] == "fertile"]
    if steriles:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=0, severity="warning",
            message=f"{len(steriles)} culture(s) a `FertileLevel` plus haut "
                    f"que tout materiau fertil du scenario "
                    f"({', '.join(f'{b} : {d}' for b, _c, d in steriles[:4])}"
                    f"{' ...' if len(steriles) > 4 else ''}) : la plante meurt "
                    f"a la pose, meme sur sa parcelle dediee",
            fix="monter `fertile_level` du materiau de parcelle dans "
                "MaterialConfig.ecf (ou baisser le FertileLevel de la culture)"))
    dalles = [p for p in plantes_ko if p[1] == "dalle"]
    if dalles:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=0, severity="warning",
            message=f"{len(dalles)} culture(s) declaree(s) en dalle verticale "
                    f"({', '.join(f'{b} : {d}' for b, _c, d in dalles[:4])}"
                    f"{' ...' if len(dalles) > 4 else ''}) : cage de pose "
                    f"verticale et fantome couche en jeu",
            fix="`SizeInBlocks` se lit X,Y,Z : une empreinte 3x3 d'un bloc de "
                "haut s'ecrit \"3,1,3\""))
    durees = [p for p in plantes_ko if p[1] == "growthinfo"]
    if durees:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/BlocksConfig.ecf",
            line=0, severity="warning",
            message=f"{len(durees)} culture(s) ajoutee(s) a infobulle de duree "
                    f"fausse ({', '.join(f'{b} : {d}' for b, _c, d in durees[:4])}"
                    f"{' ...' if len(durees) > 4 else ''}) : `GrowthTimeInfo` "
                    f"differe de la somme des `GrowthRate` de la chaine — la "
                    f"pousse reelle dure GrowthRate minutes par stade",
            fix="aligner : un stade dure `GrowthRate` minutes, et "
                "`GrowthTimeInfo` doit etre la somme des `GrowthRate` de la "
                "chaine"))

    # Bundle DU SCENARIO : un prefab qui garde un emplacement de materiau
    # vide. Vecu 13/12 (baies hydroponiques) : deux materiaux Unity crees
    # sous le meme nom — le second EFFACE le premier, deja reference ; la
    # piece ne se dessine pas et ni le build Unity ni le jeu ne le disent.
    vides = scan_bundle_prefab_materials(root)
    if vides:
        issues.append(LaunchIssue(
            check="hygiene", path="SharedData/Content/Bundles", line=0,
            severity="warning",
            message=f"{len(vides)} bloc(s) dont le prefab du bundle a un "
                    f"materiau absent ({', '.join(f'{b} ({d})' for b, _l, d in vides[:4])}"
                    f"{' ...' if len(vides) > 4 else ''}) : la piece ne se "
                    f"dessine pas, sans erreur au chargement",
            fix="reconstruire le bundle en donnant un nom UNIQUE a chaque "
                "materiau (texture, teinte, mode) : une recreation sous un "
                "nom pris efface l'asset deja reference ; scan : "
                "core/config_hygiene.py : scan_bundle_prefab_materials"))

    # Graines de cristal orange/droite : recette conservee, non craftables
    # (`Target: ""`, comme RE2) — vecu 14/12 : elles se plantaient sur un
    # plot pour 1-2 minerais, un contournement de la baie pentaxid.
    cristaux = scan_cristaux_semis(root)
    if cristaux:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Templates.ecf",
            line=0, severity="warning",
            message=f"{len(cristaux)} graine(s) de cristal redevenue(s) "
                    f"craftable(s) ({', '.join(f'{n} : {c}' for n, _l, c in cristaux)})"
                    f" : le semis sur plot rend 1-2 minerais et contourne la "
                    f"baie pentaxid (creee pour ca)",
            fix="rendre la recette a `Target: \"\"` (conservee mais non "
                "craftable, comme RE2) — retouche : "
                "C:/Dev/_frontier_tools/serre_hydro.py (_retoucher_cristaux) ; "
                "scan : core/config_hygiene.py : scan_cristaux_semis"))

    # Politique de securite des scripts de dialogue (1.21) : un appel refuse
    # fait rejeter tout l'assemblage compile de l'etat et des etats
    # connectes (console vide / fonction muette).
    securite = scan_dialogue_script_security(root)
    if securite:
        issues.append(LaunchIssue(
            check="hygiene", path="Content/Configuration/Dialogues.ecf",
            line=0, severity="error",
            message=f"{len(securite)} appel(s) refuse(s) par la politique de "
                    f"securite des scripts de dialogue "
                    f"({', '.join(f'{d} : {c}' for d, c, _ in securite[:4])}"
                    f"{' ...' if len(securite) > 4 else ''}) : le moteur rejette "
                    f"l'assemblage compile de l'etat et des etats connectes",
            fix="retirer IContainer.SetContent des scripts de dialogue "
                "(utiliser IContainer.RemoveItems avec l'id brut d'une pile "
                "lue par GetContent) ; scan : core/config_hygiene.py : "
                "scan_dialogue_script_security"))
    return issues


def _check_validation(root: Path) -> list[LaunchIssue]:
    """Regles ECF du projet (core/ecf/validation.py : E005/E006/E008/Refs,
    UnlockLevel, materiaux) — les memes que l'ecran Sante, agrégées ici pour
    que le bilan avant lancement n'en laisse aucune de cote."""
    conf = Path(root) / "Content" / "Configuration"
    if not conf.is_dir():
        return []
    from core.ecf.validation import validate_scenario
    try:
        resultats = validate_scenario(Path(root))
    except Exception as exc:                  # noqa: BLE001 - parse en echec
        return [LaunchIssue(
            check="validation", path="Content/Configuration", line=0,
            severity="warning",
            message=f"validation ECF non executee : {exc}")]
    issues: list[LaunchIssue] = []
    par_code: dict = {}
    for path, brutes in resultats.items():
        for issue in brutes:
            par_code.setdefault((issue.code, issue.level), []).append(
                (path.name, issue.message))
    for (code, level), lst in par_code.items():
        fichier, message = lst[0]
        issues.append(LaunchIssue(
            check="validation", path="Content/Configuration/" + fichier,
            line=0, severity="error" if level == "error" else "warning",
            message=f"[{code}] x{len(lst)} : {message}"
                    + (f" (aussi : {len(lst) - 1} autre(s))" if len(lst) > 1 else "")))
    return issues


def _read_text(path: Path) -> str:
    raw = Path(path).read_bytes().decode("utf-8", errors="replace")
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def _check_conflict(root: Path) -> list[LaunchIssue]:
    """Conflit de factions (vecu 09-11/11) : crash des unites de defense
    spatiale, factions sans renfort, guerre non symetrique, POI desarmes et
    patrouilles hors modele. Chaque alerte porte le module qui la corrige
    (`fix`) ; les compteurs sont AGREges — une ligne par playfield noierait
    le bilan (98 fichiers spatiaux dans RE2)."""
    from core import conflict_warfare as cw
    conf = Path(root) / "Content" / "Configuration"
    fw, fa = conf / "FactionWarfare.ecf", conf / "Factions.ecf"
    if not fw.is_file() or not fa.is_file():
        return []
    issues: list[LaunchIssue] = []
    rel_fw = fw.relative_to(root).as_posix()
    actives = [f[0] for f in cw._active_factions()]

    # --- unites de defense spatiale : cle moteur `Category + ClassName`,
    # sans la faction -> ArgumentException au chargement (vecu 10/11) ---
    txt = _read_text(fw)
    lignes = txt.split("\n")
    unites, svc = [], set()
    for a, b in cw._ecf_blocks(txt, r"\{ *Element Name: *Unit"):
        corps = lignes[a:b + 1]
        cat = next((m.group(1) for ln in corps
                    if (m := re.match(r"\s*Category: *(\S+)", ln))), "")
        if not cat.startswith("BaseDefenseOrbitVessel"):
            continue
        cls = next((m.group(1) for ln in corps
                    if (m := re.match(r"\s*ClassName: *(\S+)", ln))), "")
        fac = next((m.group(1) for ln in corps
                    if (m := re.match(r"\s*Faction: *(\w+)", ln))), "")
        if cls:
            unites.append((cat + cls, cls, fac, a + 1))
        if fac:
            svc.add(fac)
    cles = {}
    for cle, cls, fac, line in unites:
        cles.setdefault(cle, []).append((fac, line))
    for cle, lst in cles.items():
        if len(lst) > 1:
            issues.append(LaunchIssue(
                check="conflict", path=rel_fw, line=lst[0][1],
                severity="error",
                message=f"{len(lst)} blocs Unit sur la cle moteur '{cle}' "
                        f"({', '.join(f for f, _ in lst)}) : le moteur indexe "
                        f"Category+ClassName SANS la faction -> "
                        f"« ArgumentException: An item with the same key has "
                        f"already been added » au chargement",
                fix=_FIX_UNITS))

    # --- factions sans defense spatiale complete (FactionSettings SD* ET
    # unites BaseDefenseOrbitVessel) : SDScenarioGroup vide = zero renfort ---
    avec_sd = set()
    for a, b in cw._ecf_blocks(txt, r"\{ *Element Name: *FactionSettings"):
        corps = lignes[a:b + 1]
        fac = next((m.group(1) for ln in corps
                    if (m := re.match(r"\s*Faction: *(\w+)", ln))), "")
        if fac and any(re.match(r"\s*SDScenarioGroup:", ln) for ln in corps):
            avec_sd.add(fac)
    sans = [f for f in actives if f not in avec_sd or f not in svc]
    if sans:
        issues.append(LaunchIssue(
            check="conflict", path=rel_fw, line=0, severity="warning",
            message=f"{len(sans)} faction(s) sans defense spatiale complete "
                    f"(FactionSettings SD* + Unit BaseDefenseOrbitVessel) : "
                    + ", ".join(sans), fix=_FIX_UNITS))

    # --- guerre non symetrique : A attaque B sans que B declare A (le
    # moteur l'accepte ; c'est la TOTAL_WAR du projet qui exige les deux) ---
    if cw.TOTAL_WAR_FORCE_ATTACK:
        fa_txt = _read_text(fa)
        fa_lignes = fa_txt.split("\n")
        attaque = {}
        for a, b in cw._ecf_blocks(fa_txt, r"\{ *Faction Id"):
            nm = re.search(r'Name: *"(\w+)"', fa_lignes[a])
            if not nm:
                continue
            ligne = next((ln for ln in fa_lignes[a:b + 1]
                          if re.match(r"\s*ForceAttack[ \t]*:", ln)), "")
            valeur = ligne.split(":", 1)[1].strip().strip('"') if ligne else ""
            attaque[nm.group(1)] = {x.strip() for x in valeur.split(",") if x.strip()}
        asym = [f + "->" + g for f in actives for g in sorted(attaque.get(f, ()))
                if g in actives and g != f and f not in attaque.get(g, ())]
        if asym:
            issues.append(LaunchIssue(
                check="conflict", path=fa.relative_to(root).as_posix(),
                line=0, severity="warning",
                message=f"{len(asym)} relation(s) d'attaque non reciproque "
                        f"(guerre totale attendue) : "
                        + ", ".join(asym[:8]) + (" ..." if len(asym) > 8 else ""),
                fix=_FIX_WAR))

    # --- espace : POI de faction active desarmes, et blocs de patrouille
    # hors modele (`AIManPatrolFactions` = POI de SA faction, cf. vanilla) ---
    actifs = set(actives)
    sans_def = derive = 0
    for pf in cw.space_playfields(root):
        try:
            space = _read_text(Path(root) / "Playfields" / pf / "space_dynamic.yaml")
        except OSError:
            continue
        sans_def += cw._ensure_poi_space_defense(space, actifs)[1]
        # derive = blocs marques hors modele (faction/patrouille), PAS une
        # difference de densite : le scenario peut choisir un profil allege
        # (roster/counts) sans que ce soit une anomalie (vecu 23/11).
        derive += cw.space_patrol_drift(space, cw._space_roster(pf))
    if sans_def:
        issues.append(LaunchIssue(
            check="conflict", path="Playfields/*/space_dynamic.yaml", line=0,
            severity="warning",
            message=f"{sans_def} POI spatial(aux) d'une faction active "
                    f"desarmes (`SpaceDefenseOverrideDefaults: True` + "
                    f"`SpaceDefenseProbability: 0`)", fix=_FIX_UNITS))
    if derive:
        issues.append(LaunchIssue(
            check="conflict", path="Playfields/*/space_dynamic.yaml", line=0,
            severity="warning",
            message=f"{derive} bloc(s) de patrouille espace hors du modele "
                    f"(`AIManPatrolFactions` doit lister la faction du bloc, "
                    f"pas les adversaires)", fix=_FIX_SPACE))

    # --- economie : regime Starter_Dread applique partout, donc un playfield
    # sans gisement ET sans entree `Conflict*Mines` n'a plus AUCUNE ressource
    # (impasse de progression ; la mine starter est censee couvrir le START).
    # SEULEMENT si le regime de conflit est installe : la regle n'a de sens
    # qu'apres pass_mine_pois (vecu 03/12 : fausse erreur sur un scenario
    # vanille, 18 playfields sans gisement et sans mines Conflict).
    pgroups = Path(root) / "Prefabs" / "_PoiGroupsConfig.yaml"
    regime = ((Path(root) / "Prefabs" / "ConflictStarterMine.epb").is_file()
              or (pgroups.is_file() and "Conflict" in _read_text(pgroups)))
    sans_ressource = []
    for pf in cw.planet_playfields(root) if regime else []:
        try:
            pf_txt = _read_text(Path(root) / "Playfields" / pf
                                / "playfield_static.yaml")
        except OSError:
            continue
        bloc = re.search(r"(?ms)^RandomResources:\n(.*?)(?=^[A-Za-z_])", pf_txt)
        gisements = bool(bloc and re.search(
            r"(?m)^\s+- Name:\s*\w+Resource", bloc.group(1)))
        if not gisements and not re.search(
                r"(?m)^[ \t]*-[ \t]+GroupName: Conflict\w+Mines", pf_txt):
            sans_ressource.append(pf)
    if sans_ressource:
        issues.append(LaunchIssue(
            check="conflict", path="Playfields", line=0, severity="error",
            message=f"{len(sans_ressource)} playfield(s) sans AUCUNE ressource "
                    f"(`RandomResources` vide ET aucune entree "
                    f"`Conflict*Mines`) : "
                    + ", ".join(sans_ressource[:6])
                    + (" ..." if len(sans_ressource) > 6 else ""),
            fix="core/conflict_warfare.py : pass_mine_pois"))
    return issues


def run_launch_checks(scenario_root: Path, vanilla_content: str = "") -> list[LaunchIssue]:
    """Tous les checks structurels « avant lancement » du scenario pointe
    par `scenario_root` (copie de travail OU production)."""
    root = Path(scenario_root)
    issues: list[LaunchIssue] = []

    sectors_yaml = _find_sectors_yaml(root)
    if sectors_yaml is None:
        issues.append(LaunchIssue(
            check="sectors", path="Sectors.yaml", line=0, severity="error",
            message="Sectors.yaml introuvable (ni a la racine, ni dans Sectors/)"))
        return issues

    # --- fichiers etrangers dans le dossier Sectors/ (vecu 02/10 : galaxie
    # vide a cause d'un Sectors.yaml.bak — le jeu charge le dossier entier) ---
    sectors_dir = sectors_yaml.parent
    if sectors_dir.is_dir():
        for entry in sorted(sectors_dir.iterdir()):
            if not entry.is_file() or entry.name.lower() == "sectors.yaml":
                continue
            sev = "error" if entry.name.lower().endswith(".bak") else "warning"
            issues.append(LaunchIssue(
                check="sectors",
                path=f"{sectors_dir.name}/{entry.name}", line=0, severity=sev,
                message=f"fichier etranger dans {sectors_dir.name}/ : le jeu "
                        f"peut le charger comme secteurs (vecu : galaxie vide)"))

    # --- doublons de playfields entre systemes (crash « Duplicate playfield
    # name ») et systemes sans soleil (injoignables) ---
    for pf, systems in find_duplicate_playfields(sectors_yaml).items():
        issues.append(LaunchIssue(
            check="sectors", path=str(sectors_yaml.relative_to(root)),
            line=0, severity="error",
            message=f"playfield '{pf}' declare dans plusieurs systemes "
                    f"({' , '.join(systems)}) : exception « Duplicate "
                    f"playfield name » au chargement"))
    for system in find_broken_systems(sectors_yaml):
        issues.append(LaunchIssue(
            check="sectors", path=str(sectors_yaml.relative_to(root)),
            line=0, severity="warning",
            message=f"systeme '{system}' sans aucun soleil : injoignable en jeu"))

    # --- secteurs de planete sans cible de warp (reintegration d'orphelins :
    # la carte systeme n'a rien a selectionner, vecu 22/10) ---
    from core.playfield_reintegrate import find_missing_arrivals
    for route in find_missing_arrivals(root):
        cx, cy, cz = route.sector
        issues.append(LaunchIssue(
            check="sectors", path=str(sectors_yaml.relative_to(root)),
            line=0, severity="warning",
            message=f"planete '{route.name}' (systeme {route.system}, secteur "
                    f"[{cx}, {cy}, {cz}]) sans cible de warp : aucun "
                    f"playfield d'arrivee dans le secteur, « Selectionner » "
                    f"ne fait rien dans la carte systeme"))

    # --- departs non valides en jeu (aucun critere de forme ne predit si le
    # client acceptera la donnee : vecu 05/11 sur Lava ET StarterRandom_Arid_V2,
    # donnees du mod intactes) ; le module de departs tient le cache ---
    from core.starters import find_untested_starts
    for name, type_name in find_untested_starts(root):
        issues.append(LaunchIssue(
            check="sectors", path=str(sectors_yaml.relative_to(root)),
            line=0, severity="warning",
            message=f"depart '{name}' (playfield {type_name}) non valide en "
                    f"jeu : le menu Nouvelle partie peut refuser sa donnee et "
                    f"planter le client — a valider dans Outils > Planetes de "
                    f"depart, ou a retirer"))

    # --- playfields references vs dossiers reels (scenario OU vanille :
    # les scenarios a generateur referencent les templates de
    # Content/Playfields du jeu — GasGiant, Omicron, SpaceWarpTarget...) ---
    playfields_root = root / "Playfields"
    available_dirs = {d.name.casefold() for d in playfields_root.iterdir()
                      if d.is_dir()} if playfields_root.is_dir() else set()
    if vanilla_content and (Path(vanilla_content) / "Playfields").is_dir():
        available_dirs |= {d.name.casefold()
                           for d in (Path(vanilla_content) / "Playfields").iterdir()
                           if d.is_dir()}
    referenced: list[str] = []
    doc = parse_yaml_file(sectors_yaml)
    solar = _find_solar_systems(doc)
    if solar is not None:
        for system in _systems(solar):
            sectors_entry = _find_child(system, "Sectors")
            rows = []
            if sectors_entry is not None:
                for sector in _seq_items(sectors_entry):
                    pf_entry = _find_child(sector, "Playfields")
                    if pf_entry is not None:
                        rows.extend(_seq_items(pf_entry))
                    else:
                        rows.append(sector)
            for row in rows:
                fields = _split_flow(row.value) if row.value else []
                if len(fields) < 3 or not fields[1]:
                    continue
                referenced.append(_strip_quotes(fields[2]))
    for pf in dict.fromkeys(referenced):    # dedup, ordre conserve
        if _is_sun_type(pf) or pf.casefold() in available_dirs:
            continue
        issues.append(LaunchIssue(
            check="playfields", path=str(sectors_yaml.relative_to(root)),
            line=0, severity="error",
            message=f"playfield '{pf}' reference par Sectors mais absent de "
                    f"Playfields/ (deploiement partiel ?)"))

    # --- Prefabs des playfields (`Prefab:` et `PrefabName:`) + groupes de
    # POI (`GroupName:`), sans boot du jeu : les groupes sont lus dans
    # l'en-tete des .epb (propriete 21) — unique source fiable en dehors
    # d'une partie en cours (bplib export) ---
    prefab_names, prefab_groups = _index_prefabs(
        root / "Prefabs",
        Path(vanilla_content) / "Prefabs" if vanilla_content else None)
    issues.extend(_check_prefabs(playfields_root, prefab_names,
                                 prefab_groups | prefab_names
                                 | _index_setups(playfields_root),
                                 playfields_root.name))
    issues.extend(_check_vessel_prefabs(playfields_root,
                                        prefab_names | prefab_groups,
                                        playfields_root.name))

    # --- mapping de blocs embarque des .epb vs config du scenario («
    # IdMapping: no name » du client, vecu 27/10 : 207 lignes) + bibliotheque
    # locale/Workshop (le client la parse au demarrage, vecu 27/10 :
    # « Block 'ThrusterJetMSRound3x13x3' not found » sur un blueprint) ---
    conf = root / "Content" / "Configuration"
    # PAS d'union avec la config vanille : un scenario RE2 REMPLACE le
    # BlocksConfig (il reattribue des Ids vanille : l'ancien 2031 = 
    # CPUBrokenCVT4 chez RE2). Si les deux couches se cumulaient, ces Ids
    # entreraient en collision — donc un bloc declare seulement en vanille
    # n'existe PAS dans le scenario, et le signaler est correct.
    config_names = _declared_names(conf)
    vanilla_names: Optional[set[str]] = None
    library_files: tuple[Path, ...] = ()
    if vanilla_content:
        vanilla_names = _declared_names(
            Path(vanilla_content) / "Configuration")
        vpath = Path(vanilla_content)
        files = list((vpath.parent / "Saves" / "Blueprints").rglob("*.epb"))
        if len(vpath.parents) > 2:
            ws = vpath.parents[2] / "workshop" / "content" / "383120"
            if ws.is_dir():
                # blueprints = .epb a la RACINE des items ; les packs de
                # prefabs (item/Prefabs/) ne sont pas parses au demarrage
                files += list(ws.glob("*/*.epb"))
        library_files = tuple(files)
    issues.extend(_check_epb_idmapping(
        root, config_names,
        Path(vanilla_content) / "Prefabs" if vanilla_content else None,
        playfields_root.name, library_files, vanilla_names))

    # --- compounds des playfields spatiaux : toute liste `Compound:` doit
    # avoir ses sous-descripteurs IsCompoundSubDesc dans le meme fichier ---
    issues.extend(_check_compound_subdesc(playfields_root,
                                          playfields_root.name))

    # --- groupes d'entites (Entities:/Names:) vs EGroupsConfig.ecf +
    # EClassConfig.ecf (scenario OU vanille — EGroup et Entity se fusionnent
    # par nom) ---
    spawn_files = [conf / "EGroupsConfig.ecf", conf / "EClassConfig.ecf"]
    if vanilla_content:
        vanilla_conf = Path(vanilla_content) / "Configuration"
        spawn_files += [vanilla_conf / "EGroupsConfig.ecf",
                        vanilla_conf / "EClassConfig.ecf"]
    issues.extend(_check_egroups(playfields_root,
                                 _index_spawn_names(*spawn_files),
                                 playfields_root.name))

    # --- BlockGroupsConfig : bloc inconnu ou deja reclame par un autre
    # groupe (la limite MaxCount du groupe ecarte ne s'applique plus) ---
    block_names = {n.rstrip() for n in
                   _declared_block_names(conf / "BlocksConfig.ecf")}
    issues.extend(_check_block_groups(conf, block_names))

    # --- GalaxyConfig : sequences Child StarRegion/Territory contigues ---
    issues.extend(_check_galaxy(root))

    # --- caches .yaml.bin (orphelins, date = copie mtime conserve) ---
    issues.extend(_check_bin_caches(root))

    # --- valeurs de type inattendu vs dictionnaire de formes de la vanille
    # (le seul « schema » fiable : le jeu ne documente pas ses types) ---
    issues.extend(_check_values(root,
                                Path(vanilla_content) / "Configuration"
                                if vanilla_content else None,
                                "Content"))

    # --- valeurs numeriques sans 'type:' (lues en string par le jeu,
    # invisibles au boot dedie qui n'instancie pas le monde) ---
    issues.extend(_check_numeric_types(root))

    # --- chargeurs du moteur repliques (regles verifiees contre le
    # chargement reel du jeu, 25/10/2026) : les
    # exceptions fatales des chargeurs ECF/TechTree du jeu, listees d'un
    # coup — le boot reel n'en montre qu'une par iteration ---
    from .engine_loaders import run_engine_loader_checks
    issues.extend(run_engine_loader_checks(root, vanilla_content))

    # --- ondes de spawn : patrouilles de drones actives sans base, zones de
    # taux ne designant aucun POI (core/spawn_waves.py, calibre sur vrais
    # playfields — geantes gazeuses [0,0] et listes mixtes jamais alertees) ---
    from .spawn_waves import scan as scan_spawn_waves
    for issue in scan_spawn_waves(root).issues:
        spawn_path = issue.file_path
        issues.append(LaunchIssue(
            check="spawn",
            path=spawn_path.relative_to(root).as_posix()
            if spawn_path else "",
            line=0, severity=issue.level,
            message=f"[{issue.code}] {issue.message}"))

    # --- defenses de faction : faction absente de Factions.ecf, groupe ou
    # categorie jamais fournie, prix min > max (core/faction_warfare.py) ---
    from .faction_warfare import scan as scan_warfare
    for issue in scan_warfare(root).issues:
        war_path = issue.file_path
        issues.append(LaunchIssue(
            check="warfare",
            path=war_path.relative_to(root).as_posix() if war_path else "",
            line=0, severity=issue.level,
            message=f"[{issue.code}] {issue.message}"))

    # --- PDA : declencheurs 'Check:' hors du vocabulaire connu (enum moteur
    # GameEventType + extras PDA + schema) — sans bloquer l'edition ---
    # --- jetons de quete : structure de TokenConfig + references
    # 'Token:<id>' introuvables (core/token_config.py) ---
    from .token_config import check_tokens
    for issue in check_tokens(root):
        token_path = issue.file_path
        issues.append(LaunchIssue(
            check="tokens",
            path=token_path.relative_to(root).as_posix() if token_path else "",
            line=0, severity=issue.level,
            message=f"[{issue.code}] {issue.message}"))

    # --- dialogues : Next_N/OptionNext_N vers un Name absent du scenario
    # ET de la vanilla (core/ecf/cross_reference_check.py) ; jamais bloquant
    # au boot : le moteur ignore la branche, d'ou severity warning ---
    config_dir = Path(root) / "Content" / "Configuration"
    ecf_files = sorted(config_dir.glob("*.ecf")) if config_dir.is_dir() else []
    if ecf_files:
        from .ecf.cross_reference_check import CrossRefContext, run_checks
        context = CrossRefContext(ecf_files=ecf_files, yaml_files=[],
                                  scenario_root=root)
        for ref in run_checks(context, ["dialogue_refs"]):
            issues.append(LaunchIssue(
                check="dialogues",
                path=ref.display_path or "",
                line=0, severity="warning",
                message=f"{ref.source_kind} [{ref.source_identity}] : "
                        f"{ref.ref_key}: {ref.ref_value} ({ref.detail})"))

    # --- scripts C# du scenario : compilation reelle (csc + assemblies du
    # jeu) — le boot du jeu n'affiche qu'une erreur a la fois ---
    from .pda.script_gen import check_scripts
    for issue in check_scripts(root):
        script_path = issue.file_path
        issues.append(LaunchIssue(
            check="scripts",
            path=script_path.relative_to(root).as_posix() if script_path else "",
            line=0, severity=issue.level,
            message=f"[{issue.code}] {issue.message}"))

    from .pda.event_types import unknown_pda_checks
    for pda_path, value, count in unknown_pda_checks(root):
        issues.append(LaunchIssue(
            check="pda",
            path=pda_path.relative_to(root).as_posix(),
            line=0, severity="warning",
            message=f"[W350] declencheur PDA inconnu : 'Check: {value}' "
                    f"({count} occurrence(s)) — ni l'enumeration du moteur ni "
                    f"un declencheur observe"))

    # --- conflit de factions : unites de defense spatiale, guerre totale,
    # POI desarmes, patrouilles hors modele (core/conflict_warfare.py) ---
    issues.extend(_check_conflict(root))

    # --- hygiene des configs (ECF mono-ligne, HitPoints sans type,
    # PlanetVessel en Immobile) + regles ECF du projet ---
    issues.extend(_check_hygiene(root, vanilla_content))
    issues.extend(_check_validation(root))

    # module correcteur affiche a cote de l'alerte ; vide = correction
    # manuelle (pas de passe automatisee pour cette famille)
    for issue in issues:
        if not issue.fix:
            issue.fix = _FIX_MODULES.get(issue.check, "")
    return issues


def check_save_pda(scenario_root: Path, save_dir: Path) -> list[LaunchIssue]:
    """Bilan PDA d'une SAUVEGARDE existante, a lancer avant de la recharger.

    Le jeu charge `Saves/Games/<partie>/PDA/` (copie faite a la creation) et
    non le scenario, et il reutilise l'etat des chapitres stocke dans le
    `.ply` du joueur : une tache ou une action dont le titre a change n'a plus
    d'ActionState. Vecu 12/12 (quete des artefacts de Frontier-FR) : six
    lancements perdus, « No ActionState found for action ... -- PDA updated? »
    puis NRE dans la fenetre du PDA a chaque chargement.
    """
    from core.config_hygiene import scan_pda_saved_state

    scenario_pda = Path(scenario_root) / "Extras" / "PDA" / "PDA.yaml"
    save_dir = Path(save_dir)
    issues: list[LaunchIssue] = []
    if not scenario_pda.is_file():
        return issues
    pda = save_dir / "PDA" / "PDA.yaml"          # celle que le jeu charge
    if pda.is_file() and pda.read_bytes() != scenario_pda.read_bytes():
        issues.append(LaunchIssue(
            check="save", path=str(pda), line=0, severity="warning",
            message="cette sauvegarde charge SA copie du PDA, differente de "
                    "celle du scenario : modifier le scenario ne change rien "
                    "a cette partie",
            fix="nouvelle partie pour tester le scenario, ou recopier "
                "Extras/PDA/ dans la sauvegarde SANS changer les titres des "
                "taches et actions des chapitres deja actives"))
    if not pda.is_file():
        pda = scenario_pda
    for ply in sorted((save_dir / "Players").glob("*.ply")):
        obsoletes = scan_pda_saved_state(pda, ply)
        if obsoletes:
            issues.append(LaunchIssue(
                check="save", path=str(ply), line=0, severity="error",
                message=f"{len(obsoletes)} tache(s)/action(s) PDA sans etat "
                        f"chez ce joueur ({', '.join(c[0] + '/' + c[1] for c in obsoletes[:3])}"
                        f"{' ...' if len(obsoletes) > 3 else ''}) : le moteur "
                        f"cherche l'etat par le hash du titre, le log dit "
                        f"« No ActionState found ... -- PDA updated? » puis la "
                        f"fenetre du PDA leve un NRE tant que le chapitre est "
                        f"actif",
                fix="repartir d'une nouvelle partie : l'etat d'un chapitre "
                    "active vit dans le .ply du joueur, un titre de tache ou "
                    "d'action change ne s'y recolle pas"))
    return issues
