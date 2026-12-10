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
"""Reparations mecaniques des configs ECF, sans parse+render.

Regles issues du vecu (fiches cerveau) :
- `{ ... }` sur UNE ligne = « config line N is malformed » puis NRE au
  chargement (empyrion-ecf-bloc-mono-ligne-malformed) : l'entete va sur sa
  ligne, l'accolade fermante seule sur la suivante ;
- `HitPoints:`/`Armor:` sans `, type: int` = valeur stockee en chaine,
  « Error converting property ... to an int value » au log et valeur
  IGNOREE silencieusement (empyrion-ecf-hitpoints-type-int-obligatoire).

Ecritures TEXTE BRUT (jamais parse+render : perte de blocs, cf.
re2fr-bilan-corrections-import-blocs), idempotentes, sauvegarde par
fichier via BackupStore.
"""
from pathlib import Path
import re
from collections import Counter

from core.ai_realism import read_text_raw, write_text_raw

# `{ ... }` ferme sur la meme ligne (hors commentaire)
_MONOLINE_RE = re.compile(r"^([ \t]*)\{([^{}]+)\}[ \t]*$")
# HitPoints/Armor numerique SANS `type:` sur la ligne
_INT_RE = re.compile(r"^([ \t]*)(HitPoints|Armor):[ \t]*([-0-9.]+)[ \t]*(#.*)?$")
_INT_FILES = ("BlocksConfig.ecf", "ItemsConfig.ecf")


def _apply(path: Path, text: str, eol: str, store) -> None:
    if store:
        store.snapshot(path)
    write_text_raw(path, text, eol)


def fix_ecf_monoline(scenario: Path, apply: bool = False, store=None) -> dict:
    """Separe l'entete et l'accolade fermante des blocs ECF mono-ligne."""
    rep = {"id": "ecf_monoline", "edits": 0, "files": 0, "details": []}
    conf = Path(scenario) / "Content" / "Configuration"
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        text, eol = read_text_raw(path)
        out, n = [], 0
        for ln in text.split("\n"):
            m = _MONOLINE_RE.match(ln)
            if m is None or ln.lstrip().startswith("#"):
                out.append(ln)
                continue
            ind, corps = m.group(1), m.group(2).strip()
            out.append(ind + "{ " + corps)
            out.append(ind + "}")
            n += 1
        if not n:
            continue
        if apply:
            _apply(path, "\n".join(out), eol, store)
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(path.name + " : " + str(n) + " bloc(s)")
    return rep


def fix_hitpoints_type(scenario: Path, apply: bool = False, store=None) -> dict:
    """Ajoute `, type: int` aux HitPoints/Armor qui n'en portent pas."""
    rep = {"id": "hitpoints_type", "edits": 0, "files": 0, "details": []}
    conf = Path(scenario) / "Content" / "Configuration"
    for name in _INT_FILES:
        path = conf / name
        if not path.is_file():
            continue
        text, eol = read_text_raw(path)
        out, n = [], 0
        for ln in text.split("\n"):
            m = _INT_RE.match(ln)
            if m is None or "type:" in ln:
                out.append(ln)
                continue
            ind, prop, val, comment = m.groups()
            out.append(ind + prop + ": " + val + ", type: int"
                       + (("  " + comment) if comment else ""))
            n += 1
        if not n:
            continue
        if apply:
            _apply(path, "\n".join(out), eol, store)
        rep["files"] += 1
        rep["edits"] += n
        rep["details"].append(name + " : " + str(n) + " propriete(s)")
    return rep


def scan_hitpoints_type(scenario: Path) -> list:
    """[(fichier, line, texte)] des HitPoints/Armor sans `type: int`."""
    conf = Path(scenario) / "Content" / "Configuration"
    out = []
    for name in _INT_FILES:
        path = conf / name
        if not path.is_file():
            continue
        for i, ln in enumerate(
                path.read_bytes().decode("utf-8", errors="replace")
                .replace("\r\n", "\n").split("\n"), 1):
            if _INT_RE.match(ln) and "type:" not in ln:
                out.append((name, i, ln.strip()))
    return out


def scan_ecf_monoline(scenario: Path) -> list:
    """[(fichier, line)] des blocs ECF ouverts et fermes sur la meme ligne."""
    conf = Path(scenario) / "Content" / "Configuration"
    out = []
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        for i, ln in enumerate(
                path.read_bytes().decode("utf-8", errors="replace")
                .replace("\r\n", "\n").split("\n"), 1):
            if not ln.lstrip().startswith("#") and _MONOLINE_RE.match(ln):
                out.append((path.name, i))
    return out


def scan_ecf_braces(scenario: Path) -> list:
    """[(fichier, ligne, detail)] des accolades desequilibrees d'un `.ecf`.

    Vecu 04/12 : une suppression de bloc laisse un `}` orphelin dans
    BAIConfig.ecf -> « ECF config Element contains an unexpected '}' in line
    188 -- ECF reading stopped » puis « Config file BAIConfig missing » : le
    fichier entier est ignore. Les scans existants restaient verts (ils
    decoupent sans verifier la profondeur). Comptage hors commentaires
    (`//`, `#`, `/* */`) et chaines ; le parcours detaille ne tourne que si
    les comptes bruts divergent (cas rare). Les trois gros fichiers sont
    deja couverts par `engine_loaders._check_brace_depth` (erreur) : ignores
    ici pour ne pas doubler l'issue.
    """
    conf = Path(scenario) / "Content" / "Configuration"
    out = []
    deja = {"Templates.ecf", "BlocksConfig.ecf", "ItemsConfig.ecf"}
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        if path.name in deja:
            continue
        texte = path.read_bytes().decode("utf-8", errors="replace")
        if texte.count("{") == texte.count("}"):
            continue
        pile, ligne, etat, i = [], 1, "", 0
        while i < len(texte):
            ch = texte[i]
            if ch == "\n":
                ligne += 1
                if etat == "ligne":
                    etat = ""
            elif etat == "ligne":
                pass
            elif etat == "bloc":
                if ch == "*" and texte[i + 1:i + 2] == "/":
                    etat, i = "", i + 1
            elif etat == "chaine":
                if ch == "\\":
                    i += 1
                elif ch == '"':
                    etat = ""
            elif ch == "/" and texte[i + 1:i + 2] == "/":
                etat, i = "ligne", i + 1
            elif ch == "/" and texte[i + 1:i + 2] == "*":
                etat, i = "bloc", i + 1
            elif ch == "#":
                etat = "ligne"
            elif ch == '"':
                etat = "chaine"
            elif ch == "{":
                pile.append(ligne)
            elif ch == "}":
                if pile:
                    pile.pop()
                else:
                    out.append((path.name, ligne, "accolade fermante en trop"))
            i += 1
        for l in pile[:3]:
            out.append((path.name, l, "accolade ouvrante non fermee"))
    return out


# ---------------------------------------------------------------------------
# References ECF : les deux crashs du 12/11 (playfield abandonne puis
# NullReferenceException dans DeployPciture, sans nom de fichier au log).
# ---------------------------------------------------------------------------
BASE_CONFIG = ("C:/Program Files (x86)/Steam/steamapps/common/Empyrion - "
               "Galactic Survival/Content/Configuration")


def _types_ecf(texte: str) -> set:
    """Types de blocs — l'element DOIT etre sur la ligne du `{`
    (`{ +Type ...`), c'est la seule forme que le chargeur accepte.

    Vecu 12/11 : des blocs ecrits `{` puis `+LootGroup Name: X` a la ligne
    suivante ont fait sortir le chargeur du tableau
    (`IndexOutOfRangeException` dans EcfFile.ParseLines) puis planter le jeu.
    Un scan tolerant (type sur la ligne suivante accepte) ne voyait rien :
    les blocs mal formes sont donc signales a part par `scan_ecf_openline`."""
    return set(re.findall(r"(?m)^\{ *\+?([A-Za-z]+)", texte))


def scan_ecf_openline(scenario: Path) -> list:
    """[(fichier, ligne)] des blocs dont la declaration n'est pas sur la ligne
    du `{` : forme rejetee par le chargeur (crash), vecu 12/11."""
    conf = Path(scenario) / "Content" / "Configuration"
    out = []
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        lignes = path.read_bytes().decode("utf-8", errors="replace").splitlines()
        for i, ln in enumerate(lignes, 1):
            if ln.strip() != "{":
                continue
            if i < len(lignes) and re.match(r"\s*\+?[A-Za-z]+\s+\w+\s*:", lignes[i]):
                out.append((path.name, i))
    return out


def scan_ecf_types(scenario: Path, base_config: Path | str = BASE_CONFIG) -> list:
    """[(fichier, [types en trop])] : un fichier de scenario contient un type de
    bloc absent du meme fichier en vanille.

    Vecu 12/11 : 10 blocs `+LootGroup` ecrits dans `Containers.ecf` (le fichier
    n'admet que `Container`) -> `IndexOutOfRangeException` dans
    `EcfFile.ParseLines` et crash du jeu."""
    conf = Path(scenario) / "Content" / "Configuration"
    base = Path(base_config)
    out = []
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        ref = base / path.name
        if not ref.is_file():
            continue                    # fichier propre au scenario
        trop = (_types_ecf(path.read_bytes().decode("utf-8", errors="replace"))
                - _types_ecf(ref.read_bytes().decode("utf-8", errors="replace")))
        if trop:
            out.append((path.name, sorted(trop)))
    return out


def scan_container_slots(scenario: Path) -> list:
    """[(fichier, id, index)] : entrees de conteneur au-dela de l'index 19.

    Le moteur boucle `for (i < 20)` sur `Group_i`/`Name_i` : ces lignes sont
    ecrites mais jamais lues (vecu 12/11 : 34 entrees, dont tout le butin rare
    des coffres Eden). Ce n'est pas un crash, mais du contenu mort."""
    conf = Path(scenario) / "Content" / "Configuration"
    path = conf / "Containers.ecf"
    if not path.is_file():
        return []
    out = []
    cid = 0
    for ln in path.read_bytes().decode("utf-8", errors="replace").splitlines():
        m = re.match(r"\{\s*\+?Container Id: (\d+)", ln)
        if m:
            cid = int(m.group(1))
            continue
        m = re.match(r"\s*(?:Name|Group)_(\d+):", ln)
        if m and int(m.group(1)) >= 20:
            out.append((path.name, cid, int(m.group(1))))
    return out


_LOOT_INTERNAL = {91, 93}          # tables internes Eleon (Progenitor)
_LOOT_EMPTY_OK = {1, 3, 13, 23, 25, 37, 47, 106}   # vides volontaires
_LOOT_JACKPOT = {36, 49}           # 1 seul tirage voulu (event, ultra rare)


def scan_loot_references(scenario: Path) -> list:
    """[(severite, chemin, message, correctif)] des references de butin.

    - `LootListOnDeath` doit pointer un conteneur existant ;
    - chaque `Group_x` doit exister dans LootGroups.ecf ;
    - chaque `Name_x` doit exister dans ItemsConfig/BlocksConfig ;
    - un conteneur partage par >= 10 classes avec moins de 8 entrees et un
      `Count` <= 2 donne un butin repetitif (warning, vecu 12/11 : 57 civils
      tiraient 1 entree parmi 3).
    """
    conf = Path(scenario) / "Content" / "Configuration"
    cont = conf / "Containers.ecf"
    if not cont.is_file():
        return []
    out = []

    universe = set()
    has_universe = False
    for nom in ("ItemsConfig.ecf", "BlocksConfig.ecf"):
        p = conf / nom
        if not p.is_file():
            continue
        has_universe = True
        for ln in read_text_raw(p)[0].splitlines():
            s = ln.split("#", 1)[0]
            m = re.match(r"\{\s*\+?(?:Item|Block) (?:Id:\s*\d+,\s*)?Name:\s*([^,\s]+)", s)
            if m:
                universe.add(m.group(1))

    groups = set()
    p = conf / "LootGroups.ecf"
    has_groups = p.is_file()
    if has_groups:
        for ln in read_text_raw(p)[0].splitlines():
            s = ln.split("#", 1)[0]
            m = re.match(r"\s*\{\s*\+?LootGroup Name:\s*([^\s,]+)", s)
            if m:
                groups.add(m.group(1))

    containers = {}
    cur = None
    for ln in read_text_raw(cont)[0].splitlines():
        s = ln.split("#", 1)[0].strip()
        m = re.match(r"\{\s*\+?Container Id:\s*(\d+)", s)
        if m:
            cur = {"count": 1, "entries": []}
            containers[int(m.group(1))] = cur
            continue
        if cur is None:
            continue
        m = re.match(r"Count:\s*\"?(\d+)", s)
        if m:
            cur["count"] = int(m.group(1))
            continue
        m = re.match(r"(Name|Group)_(\d+):\s*([^,\s]+)", s)
        if m:
            cur["entries"].append((m.group(1), int(m.group(2)), m.group(3)))

    missing_groups, missing_items = {}, {}
    for cid, c in containers.items():
        for typ, _idx, ref in c["entries"]:
            if typ == "Group" and has_groups and ref not in groups:
                missing_groups.setdefault(ref, []).append(cid)
            elif typ == "Name" and has_universe and ref not in universe:
                missing_items.setdefault(ref, []).append(cid)
    for ref, ids in missing_groups.items():
        out.append(("error", "Content/Configuration/Containers.ecf",
                    f"LootGroup '{ref}' inexistant, reference par le(s) "
                    f"conteneur(s) {', '.join(map(str, sorted(set(ids))[:6]))} : "
                    f"le groupe est ignore silencieusement",
                    "core/config_hygiene.py : creer le LootGroup ou corriger "
                    "le Group_x"))
    for ref, ids in missing_items.items():
        out.append(("error", "Content/Configuration/Containers.ecf",
                    f"item '{ref}' inexistant, reference par le(s) conteneur(s) "
                    f"{', '.join(map(str, sorted(set(ids))[:6]))} : l'entree "
                    f"est ignoree silencieusement",
                    "core/config_hygiene.py : corriger Name_x (ItemsConfig/"
                    "BlocksConfig)"))

    ecl = conf / "EClassConfig.ecf"
    loot_refs = {}
    if ecl.is_file():
        own = {}
        for nom, _debut, bloc in _entity_blocks(read_text_raw(ecl)[0].splitlines()):
            texte = "\n".join(bloc)
            m = re.search(r"LootListOnDeath:\s*(\d+)", texte)
            r = re.search(r",\s*Ref:\s*([A-Za-z0-9_]+)", bloc[0])
            own[nom] = (int(m.group(1)) if m else None,
                        r.group(1) if r else None)
        memo = {}

        def _resolve(nom, vus=()):
            if nom in memo:
                return memo[nom]
            if nom in vus or nom not in own:
                return None
            loot, ref = own[nom]
            if loot is None and ref:
                loot = _resolve(ref, vus + (nom,))
            memo[nom] = loot
            return loot

        for nom in own:
            ref = _resolve(nom)
            if ref is not None:
                loot_refs[ref] = loot_refs.get(ref, 0) + 1

    for ref, n in sorted(loot_refs.items()):
        if ref not in containers:
            out.append(("error", "Content/Configuration/EClassConfig.ecf",
                        f"{n} classe(s) pointent LootListOnDeath: {ref}, "
                        f"conteneur absent de Containers.ecf : aucun butin",
                        "core/config_hygiene.py : corriger l'ID ou creer le "
                        "conteneur"))

    blocks = conf / "BlocksConfig.ecf"
    block_refs = {}
    if blocks.is_file():
        own = {}
        cur, cur_lines, depth = None, [], 0

        def _block_fields(lines):
            texte = "\n".join(lines)
            lm = re.search(r"LootList:\s*(\d+)", texte)
            rm = re.search(r",\s*Ref:\s*([A-Za-z0-9_]+)", lines[0])
            return (int(lm.group(1)) if lm else None,
                    rm.group(1) if rm else None)

        for ln in read_text_raw(blocks)[0].splitlines():
            s = ln.split("#", 1)[0]
            if cur is None:
                m = re.match(r"\{\s*\+?Block (?:Id:\s*\d+,\s*)?Name:\s*([^\s,]+)", s)
                if m:
                    cur, cur_lines = m.group(1), [s]
                    depth = s.count("{") - s.count("}")
                    if depth <= 0:
                        own[cur] = _block_fields(cur_lines)
                        cur = None
                continue
            cur_lines.append(s)
            depth += s.count("{") - s.count("}")
            if depth <= 0:
                own[cur] = _block_fields(cur_lines)
                cur = None

        memo = {}

        def _resolve_block(nom, vus=()):
            if nom in memo:
                return memo[nom]
            if nom in vus or nom not in own:
                return None
            loot, ref = own[nom]
            if loot is None and ref:
                loot = _resolve_block(ref, vus + (nom,))
            memo[nom] = loot
            return loot

        for nom in own:
            ref = _resolve_block(nom)
            if ref is not None:
                block_refs.setdefault(ref, []).append(nom)

    for ref, names in sorted(block_refs.items()):
        if ref in _LOOT_INTERNAL:
            continue
        c = containers.get(ref)
        vue = ", ".join(names[:4]) + (" ..." if len(names) > 4 else "")
        if c is None:
            out.append(("error", "Content/Configuration/BlocksConfig.ecf",
                        f"{len(names)} bloc(s) conteneur(s) ({vue}) pointent "
                        f"LootList: {ref}, conteneur absent de Containers.ecf : "
                        f"aucun butin",
                        "core/config_hygiene.py : corriger le LootList ou creer "
                        "le conteneur"))
            continue
        entries = c["entries"]
        vide = not entries or all(t == "Group" and n == "empty"
                                  for t, _i, n in entries)
        if vide and ref not in _LOOT_EMPTY_OK:
            out.append(("warning", "Content/Configuration/Containers.ecf",
                        f"LootList {ref} ({vue}) est vide : les conteneurs de "
                        f"POI spawn sans butin",
                        "ajouter des Name_/Group_ ou declarer le conteneur "
                        "comme vide volontaire"))
        elif (not vide and c["count"] <= 1 and len(entries) < 8
              and ref not in _LOOT_EMPTY_OK and ref not in _LOOT_JACKPOT):
            out.append(("warning", "Content/Configuration/Containers.ecf",
                        f"LootList {ref} ({vue}) : Count 1 pour "
                        f"{len(entries)} entree(s), butin pauvre et repetitif",
                        "monter Count a 2 et ajouter des Group_x (outil "
                        "loot_prefabs_frontier.py)"))

    for cid, c in containers.items():
        n = loot_refs.get(cid, 0)
        if n >= 10 and len(c["entries"]) < 8 and c["count"] <= 2:
            out.append(("warning", "Content/Configuration/Containers.ecf",
                        f"conteneur {cid} partage par {n} classes avec "
                        f"{len(c['entries'])} entree(s) et Count {c['count']} : "
                        f"butin repetitif (meme tirage a chaque kill)",
                        "ajouter des Group_x dans les index libres (< 20) et "
                        "monter Count (outil loot_frontier.py)"))
    return out


# proprietes qui n'existent QUE dans SpawnZoneData (pas dans SpawnRateZoneData)
SPAWNZONE_ONLY = ("BiomesExcluded", "SpawnOnlyIfPoiIsAlien", "Entities")


def scan_spawnzone_schema(scenario: Path) -> list:
    """[(fichier, ligne)] : item de `SpawnRateZones:` portant une propriete de
    `SpawnZoneData`.

    Vecu 12/11 au soir : un en-tete `SpawnZones:` commente par erreur (ou avale
    par une edition de bloc) fait tomber ses items sous `SpawnRateZones:` ; le
    jeu tente de deserialiser des SpawnZoneData comme des SpawnRateZoneData :
    « Property 'BiomesExcluded' not found on type 'SpawnRateZoneData' »,
    playfield refuse (« unknown playfield type Undefined ») puis crash au
    chargement des planetes. Regle : les cles de SpawnZoneData n'ont rien a
    faire dans une section `SpawnRateZones:`."""
    pf = Path(scenario) / "Playfields"
    out = []
    for path in sorted(pf.glob("*/playfield*.yaml")) if pf.is_dir() else []:
        dans = False
        for i, ln in enumerate(path.read_bytes().decode("utf-8", errors="replace")
                               .splitlines(), 1):
            if re.match(r"^SpawnRateZones:\s*$", ln):
                dans = True
                continue
            if dans and re.match(r"^[A-Za-z_]", ln):
                dans = False
                continue
            if dans and re.match(r"^\s*(" + "|".join(SPAWNZONE_ONLY) + r"):", ln):
                out.append((path.parent.name, path.name, i))
                break
    return out


def scan_template_variant_recipes(scenario: Path) -> list:
    """[(fichier, ligne, nom)] des Templates qui CRAFTENT une variante.

    Variante = bloc dont `TemplateRoot:` pointe un AUTRE bloc et qui ne
    declare pas de categorie visible (`TechTreeNames` absent/vide/Hidden).
    Vecu 04/12 : les variantes T2 (`TurretMS...T2`, `...T2Retract`) avaient
    chacune leur Template EN PLUS du bloc groupe (`...T2Blocks`), donc une
    double entree dans le constructeur (objet craftable + choix au clic
    droit), contrairement aux variantes T1. Seul le bloc GROUPE a une
    recette ; la variante herite via `TemplateRoot`. Les Templates
    `Target: ""` (deconstruction seule) restent legitimes.
    """
    root = Path(scenario)
    conf = root / "Content" / "Configuration"
    blocks, templates = conf / "BlocksConfig.ecf", conf / "Templates.ecf"
    if not blocks.is_file() or not templates.is_file():
        return []
    infos = {}
    lignes = read_text_raw(blocks)[0].splitlines()
    i = 0
    while i < len(lignes):
        if not re.match(r"^\s*\{\s*\+?Block", lignes[i]):
            i += 1
            continue
        prof = lignes[i].count("{") - lignes[i].count("}")
        bloc = [lignes[i]]
        j = i
        while prof > 0 and j + 1 < len(lignes):
            j += 1
            corps = lignes[j].split("#", 1)[0]
            prof += corps.count("{") - corps.count("}")
            bloc.append(lignes[j])
        nom = re.search(r"Name:\s*([^,\s]+)", bloc[0])
        if nom:
            tr = next((m.group(1) for l in bloc
                       if (m := re.match(r"^\s*TemplateRoot:\s*(\S+)", l))), None)
            tn = next((m.group(1).strip() for l in bloc
                       if (m := re.match(r"^\s*TechTreeNames:\s*(.+)$", l))), "")
            cl = next((m.group(1) for l in bloc
                       if (m := re.match(r"^\s*Class:\s*(\S+)", l))), "")
            infos[nom.group(1)] = (tr, tn, cl)
        i = j + 1
    # les plantes/cristaux (`Class: PlantGrowing`) ont une recette de
    # culture/transformation legitime, pas un choix de variante.
    variantes = {n for n, (tr, tn, cl) in infos.items()
                 if tr and tr != n and cl != "PlantGrowing"
                 and tn.strip('" ') in ("", "Hidden")}
    if not variantes:
        return []
    out = []
    lignes = read_text_raw(templates)[0].splitlines()
    i = 0
    while i < len(lignes):
        m = re.match(r"^\s*\{\s*\+?Template Name:\s*(\S+)", lignes[i].split("#", 1)[0])
        if not m or m.group(1) not in variantes:
            i += 1
            continue
        prof = lignes[i].count("{") - lignes[i].count("}")
        bloc = [lignes[i]]
        j = i
        while prof > 0 and j + 1 < len(lignes):
            j += 1
            corps = lignes[j].split("#", 1)[0]
            prof += corps.count("{") - corps.count("}")
            bloc.append(lignes[j])
        cible = next((re.search(r'^\s*Target:\s*("[^"]*"|\S*)', l)
                      for l in bloc if re.match(r"^\s*Target:", l)), None)
        stations = ({"LargeC"} if cible is None else
                    {x.strip() for x in cible.group(1).strip('"').split(",") if x.strip()})
        # seules les stations de CONSTRUCTION creent la double entree ;
        # les recettes de transformation (FoodP...) sur les plantes ou les
        # stades de pousse restent legitimes.
        if stations & {'LargeC', 'AdvC', 'SmallC', 'HoverC', 'BaseC', 'SurvC'}:
            out.append((templates.name, i + 1, m.group(1)))
        i = j + 1
    return out


TECH_HEADERS_MAX = 9


def scan_tech_tree_headers(scenario: Path) -> list:
    """[(fichier, categorie, detail)] des categories dont les niveaux
    DISTINCTS depassent 9.

    Vecu 04/12 : l'ecran F3 ne rend que **9 en-tetes de niveau** par
    categorie ; au-dela, les noeuds restent places dans la grille mais les
    derniers en-tetes (20/25) ne sont pas dessines. Le CV de Frontier avait
    11 niveaux distincts (8 et 11 hors echelle) : le joueur ne voyait que
    jusqu'a 15 et croyait l'arbre tronque. La vanilla a exactement 9
    jalons (1/3/5/7/10/12/15/20/25) : rester a <= 9 niveaux distincts.
    """
    from core.tech_tree import load_tech_tree   # import local : cycle evite
    root = Path(scenario)
    conf = root / "Content" / "Configuration"
    blocks, items = conf / "BlocksConfig.ecf", conf / "ItemsConfig.ecf"
    if not blocks.is_file():
        return []
    tree = load_tech_tree(blocks, items if items.is_file() else None,
                          vanilla_root="")
    niveaux: dict = {}
    for node in tree.nodes:
        for cat in node.categories:
            if cat == "Hidden":
                continue
            niveaux.setdefault(cat, set()).add(node.unlock_level)
    out = []
    for cat, levels in sorted(niveaux.items()):
        if len(levels) > TECH_HEADERS_MAX:
            out.append((blocks.name, cat, f"{len(levels)} niveaux distincts: "
                        + ", ".join(str(x) for x in sorted(levels))))
    return out


def scan_poi_near_range(scenario: Path) -> list:
    """[(playfield, fichier, ligne, detail)] des `SpawnPOINearRange` dont le
    Min depasse le Max.

    Vecu 04/12 (GS_ConflictArid, planet size 3) : `[5000, 1500]` — le placeur
    lit alors `Min` seul (anneau a 5000) ; tous les candidats sortent de la
    carte, le POI echoue apres 2000 essais et ses `SpawnPOINear` enfants
    echouent en cascade (« could not be placed »). Aucune erreur au log pour
    la valeur elle-meme. Regle : ecrire `[min, max]` avec min <= max.
    """
    pf = Path(scenario) / "Playfields"
    out = []
    for path in sorted(pf.glob("*/playfield*.yaml")) if pf.is_dir() else []:
        for i, ln in enumerate(path.read_bytes().decode("utf-8", errors="replace")
                               .splitlines(), 1):
            if ln.lstrip().startswith("#"):
                continue
            m = re.search(r"SpawnPOINearRange:\s*\[\s*(-?\d+)\s*,\s*(-?\d+)\s*\]", ln)
            if m and int(m.group(1)) > int(m.group(2)):
                out.append((path.parent.name, path.name, i,
                            f"[{m.group(1)}, {m.group(2)}]"))
    return out


PDA_SEQ_KEYS = ("ChapterActivation", "Rewards", "Tasks", "RewardedChapters")


def scan_pda_sequences(scenario: Path) -> list:
    """[(fichier, ligne, cle)] : cle de chapitre PDA qui devrait etre une
    SEQUENCE mais porte un mapping.

    Vecu 12/11 : un `ChapterActivation:` ecrit en mapping (« Check: » au lieu
    de « - Check: ») fait jeter YamlDotNet « Expected 'SequenceStart', got
    'MappingStart' » : ce n'est pas le chapitre qui est perdu, c'est TOUT le
    PDA, donc plantage au chargement de la partie."""
    p = Path(scenario) / "Extras" / "PDA" / "PDA.yaml"
    if not p.is_file():
        return []
    lignes = p.read_bytes().decode("utf-8", errors="replace").splitlines()
    out = []
    for i, ln in enumerate(lignes):
        m = re.match(r"^(\s*)([A-Za-z]+):\s*$", ln)
        if not m or m.group(2) not in PDA_SEQ_KEYS:
            continue
        for j in range(i + 1, min(i + 4, len(lignes))):
            s = lignes[j].strip()
            if not s:
                continue
            if not s.startswith("- "):
                out.append((p.name, j + 1, m.group(2)))
            break
    return out


def scan_pda_activations(scenario: Path) -> list:
    """[(fichier, ligne, chapitre, check)] des activations de chapitre PDA
    (`ChapterActivation`) dont le Check exige une cible mais n'en porte pas
    (NearPoi / DialogOption sans `Names:` ni `Types:`).

    Vecu 14/11 : 13 activations mortes importees du pack RE2/ATL et de la
    vanille — le moteur genere alors des actions `CAA_*_T:-_N:-` qui ne
    peuvent jamais se declencher et crachent en boucle dans le log client
    ("Cannot create 'NearPoi' action ... no 'Names' specified" a chaque
    evaluation du PDA, "Cannot process 'DialogOption' event" a chaque
    dialogue). La donnee est ignoree : le chapitre ne s'activera jamais.
    """
    p = Path(scenario) / "Extras" / "PDA" / "PDA.yaml"
    if not p.is_file():
        return []
    lignes = p.read_bytes().decode("utf-8", errors="replace").splitlines()
    out = []
    chap = "?"
    i = 0
    n = len(lignes)
    while i < n:
        l = lignes[i]
        m = re.match(r"^  - ChapterTitle: *(\S+)", l)
        if m:
            chap = m.group(1)
            i += 1
            continue
        if re.match(r"^\s+ChapterActivation:\s*$", l):
            base = len(l) - len(l.lstrip())
            i += 1
            while i < n:
                l2 = lignes[i]
                m2 = re.match(r"^(\s*)- Check: *(\w+)", l2)
                if not m2:
                    mc = re.match(r"^  - ChapterTitle: *(\S+)", l2)
                    if mc:
                        chap = mc.group(1)
                    if l2.strip() and (len(l2) - len(l2.lstrip())) <= base                             and not l2.strip().startswith("-"):
                        break
                    i += 1
                    continue
                entree = [l2]
                j = i + 1
                while j < n:
                    l3 = lignes[j]
                    if re.match(r"^\s+- Check: ", l3):
                        break
                    if l3.startswith("  - ChapterTitle: "):
                        break
                    if l3.strip() and (len(l3) - len(l3.lstrip())) <= base                             and not l3.strip().startswith("-"):
                        break
                    entree.append(l3)
                    j += 1
                if _activation_sans_cible(m2.group(2), entree):
                    out.append((p.name, i + 1, chap, m2.group(2)))
                i = j
                continue
            continue
        i += 1
    return out


def _activation_sans_cible(check: str, entree: list) -> bool:
    """Vrai si ce check d'activation exige une cible et n'en porte pas.

    Generalise l'ancien test limite a `NearPoi`/`DialogOption` : la liste des
    checks qui exigent `Names`/`Types` vient du schema PDA, pas d'une liste
    recopiee. Vecu 27/11 — `BiomeChanged` sans `Names` crachait a chaque
    evaluation du PDA « Needs 'Names' with at least one biome name »
    (`CAA_BiomeChanged_T:-_N:-`), ce que l'ancien scan laissait passer.
    """
    from core.pda import schema
    if check not in schema.CHECKS:
        return False
    spec = schema.check_spec(check)
    if not (spec.uses_names or spec.uses_types):
        return False
    if spec.uses_names and spec.uses_types:
        return not any(re.search(r"^\s+(Names|Types):", x) for x in entree)
    champ = "Names" if spec.uses_names else "Types"
    return not any(re.search(r"^\s+" + champ + r":", x) for x in entree)


def scan_regen_policy(scenario: Path) -> list:
    """[(playfield, ligne, POI, valeur, voulue)] des POI hors politique.

    Politique (core/regen_policy.py) : vaisseaux, ancres `SpawnPOINear` et
    marchands intacts ; mines a 72 h ; tout le reste definitif. Un regen
    laisse a 720 rend les ressources infinies — le jeu ne s'en plaint pas,
    c'est le design qui fuit.
    """
    from core.regen_policy import scan as _scan
    return _scan(Path(scenario))


_ENTITY_RE = re.compile(r"^\{ *\+?Entity Name: *([A-Za-z0-9_]+)")
_ENTITY_MATERIAL_RE = re.compile(r"^\s*Material:\s*([A-Za-z0-9_]+)")
_MATERIAL_NAME_RE = re.compile(r"^\{ *\+?Material Name: *([A-Za-z0-9_]+)", re.M)


def scan_entity_materials(scenario: Path) -> list:
    """[(fichier, ligne, entite, materiau)] des entites dont le `Material:`
    n'est defini nulle part dans le `MaterialConfig.ecf` du scenario.

    Vecu 12/11 : 24 entites de RE2-FR portaient `Material: Mechanical`, absent
    des 49 materiaux du scenario (et de la vanille, 1.19 comme 1.20). Le
    moteur ne trouve alors aucune definition et retombe sur un comportement
    par defaut, **sans rien ecrire au log** : la resistance aux degats de ces
    creatures n'est plus celle prevue (cas d'ecole : la correction v1.20 des
    shotguns passe par le materiau de Mechanoid / TurretRobotV2 /
    AssaultCyborgCommando, qui ne nous atteint donc pas).

    Une entite qui herite son materiau par `Ref:` n'est pas signalee : seules
    les declarations explicites sont controlees.
    """
    conf = Path(scenario) / "Content" / "Configuration"
    matieres = conf / "MaterialConfig.ecf"
    entites = conf / "EClassConfig.ecf"
    if not matieres.is_file() or not entites.is_file():
        return []
    definis = set(_MATERIAL_NAME_RE.findall(
        matieres.read_bytes().decode("utf-8", errors="replace")))
    if not definis:
        return []
    out = []
    entite = ""
    texte = entites.read_bytes().decode("utf-8", errors="replace")
    for i, ligne in enumerate(texte.replace("\r\n", "\n").split("\n"), 1):
        trouve = _ENTITY_RE.match(ligne)
        if trouve:
            entite = trouve.group(1)
            continue
        materiau = _ENTITY_MATERIAL_RE.match(ligne)
        if materiau and materiau.group(1) not in definis:
            out.append((entites.name, i, entite, materiau.group(1)))
    return out


_DIALOGUE_RE = re.compile(r"\{\s*\+?Dialogue Name: ([^\n]+)")
_FUNCTIONS_RE = re.compile(r'\s*Functions:\s*"(.*)"\s*$')
_VARIABLE_RE = re.compile(r'\s*Variable_\d+:\s*"(\w+)"')
_DECL_RE = re.compile(
    r"\b(?:out\s+)?(?:int|var|long|float|double|bool|string)\s+(\w+)\b")
# un identifiant C# ne commence jamais par un chiffre : sans [A-Za-z_], les
# tables compactes du demontage (`1167=1167`) etaient prises pour des
# auto-affectations et signalees comme variables non declarees.
_SELF_RE = re.compile(r"\b([A-Za-z_]\w*)\s*=\s*\1\b")
# un champ Functions doit DECLARER des membres de classe : tout le reste
# (appel nu, statement) finit au niveau classe -> CS1520/CS0501
_FUNC_DECL_OK = ('void ', 'bool ', 'int ', 'float ', 'double ', 'string ',
                 'static ', 'Dictionary<', 'List<', 'string[] ', 'int[] ',
                 # retours interface de l'API mod (Frontier_TransVaisseau
                 # rendait IStructure : faux positif bare_call, vecu 09/12)
                 'IStructure ', 'IEntity ', 'IContainer ', 'ILcd ',
                 'IPlayer ', '//')
_DICT_KEY_RE = re.compile(r"\{\s*(\d+)\s*,")


def _cles_par_dictionnaire(code: str) -> list:
    """Compteurs de cles de CHAQUE litteral `Dictionary<...>() { ... }` du
    code. Le corps est delimite par comptage d'accolades, pour ne pas
    melanger les cles de dictionnaires voisins."""
    out: list = []
    for m in re.finditer(r"Dictionary<[^>]+>\s*\([^)]*\)\s*\{", code):
        i = m.end() - 1
        prof, j = 0, i
        while j < len(code):
            if code[j] == "{":
                prof += 1
            elif code[j] == "}":
                prof -= 1
                if prof == 0:
                    break
            j += 1
        cles: dict = {}
        for km in _DICT_KEY_RE.finditer(code[i + 1:j]):
            cles[km.group(1)] = cles.get(km.group(1), 0) + 1
        out.append(cles)
    return out


def scan_dialogue_functions(scenario: Path) -> list:
    """[(dialogue, type, detail)] : blocs Functions invalides.

    Vecus 17/11 (log 034353, classe Frontier_AppAtelier morte, console
    vide + figage au F) :
    - 'bare_call' : un Functions contenant un APPEL nu (OpenHtmlWindow(...))
      au lieu d'une declaration — le compilateur le prend pour un
      constructeur (CS0501). Le declencheur d'entree = champ Execute: ;
    - 'dup_key' : deux entrees de Dictionary de meme id dans un meme bloc
      (un bloc et un item peuvent partager un numero : Key 600 ->
      ArgumentException a l'execution, vente container morte) ;
    - 'quotes' : plus de 2 guillemets sur la ligne — un guillemet dans la
      valeur casse le delimiteur ECF : « line N is malformed -- ECF
      reading aborted », TOUT ce qui suit n est pas charge (vecu 17/11
      log 045650 : etats Frontier introuvables alors que presents) ;
    - 'output_char' : une apostrophe DANS une interpolation d'Output. Les
      Output sont emis en `$"..."` et ne passent PAS par la conversion
      apostrophe->guillemet : `{...('x', 0)}` forme un litteral caractere
      multi-caracteres (CS1012, tout l arbre meurt). Vecu 17/11 : ecran
      vide sur les deux consoles."""
    path = Path(scenario) / "Content" / "Configuration" / "Dialogues.ecf"
    if not path.is_file():
        return []
    out: list = []
    dlg = ""
    for i, ln in enumerate(path.read_bytes().decode(
            "utf-8", errors="replace").splitlines(), 1):
        m = _DIALOGUE_RE.match(ln)
        if m:
            dlg = m.group(1).strip()
            continue
        if ln.lstrip().startswith("Output:"):
            prof, dedans = 0, ""
            for ch in ln:
                if ch == "{":
                    prof, dedans = prof + 1, ""
                elif ch == "}" and prof:
                    prof -= 1
                    if "'" in dedans:
                        out.append((dlg, "output_char", f"ligne {i}"))
                elif prof:
                    dedans += ch
            continue
        m = _FUNCTIONS_RE.match(ln)
        if not m:
            continue
        v = m.group(1)
        if ln.count('"') != 2:
            out.append((dlg, "quotes", f"ligne {i} : "
                        f"{ln.count(chr(34))} guillemets"))
        code = v.lstrip()
        while True:
            if code.startswith("//"):
                nl = code.find("<nl>")
                code = code[nl + 4:].lstrip() if nl >= 0 else ""
            elif code.startswith("<nl>"):
                code = code[4:].lstrip()
            else:
                break
        if code and not code.startswith(_FUNC_DECL_OK):
            out.append((dlg, "bare_call", code[:40]))
        # ids dupliques PAR DICTIONNAIRE (un Dictionary.Add en double leve
        # ArgumentException a l'execution). Compter sur tout le bloc donnait
        # des faux positifs des qu'un bloc portait plusieurs dictionnaires
        # (prix + noms + cles de stock, vecu 18/11) : le vrai risque est une
        # cle repetee DANS LE MEME litteral.
        for cles in _cles_par_dictionnaire(v):
            for k, n in cles.items():
                if n > 1:
                    out.append((dlg, "dup_key", f"id {k} x{n}"))
    return out


def scan_ecf_valeurs_coupees(scenario: Path) -> list:
    """[(fichier, ligne)] : valeur ECF non refermee sur sa propre ligne.

    Vecu 17/11 (log 120714) : un generateur a introduit un SAUT DE LIGNE au
    milieu d'une valeur `Functions: "..."`. Le jeu repond
    « ECF config line N is malformed -- ECF reading aborted! » puis
    `Dialogue start state ... not found` : console VIDE, sans aucune erreur
    C#. On verifie donc que toute ligne Functions/Output/Execute se termine
    bien par son guillemet fermant (nombre de guillemets pair)."""
    conf = Path(scenario) / "Content" / "Configuration"
    dlg = conf / "Dialogues.ecf"
    if not dlg.is_file():
        return []
    cle = re.compile(r"^\s*(?:Functions|Output|Execute|Output_\d+):\s*\"")
    out: list = []
    for i, ln in enumerate(dlg.read_bytes().decode(
            "utf-8", errors="replace").replace("\r\n", "\n").split("\n"), 1):
        s = ln.rstrip()
        if not cle.match(s):
            continue
        if s.count('"') % 2:
            out.append((dlg.name, i))
    return out


def _racines_dialogue(blocs_tex: str) -> set:
    """Etats d'entree de NOS arbres : le `DialogueState` de chaque bloc
    Frontier_*.

    Vecu 17/11 soir : un regex `Name: ...\\n(?:.*?\\n)?  DialogueState:`
    ne tolere qu'UNE ligne entre les deux champs. Le bloc de la console
    d'atelier en a TROIS (CustomIcon, Class, DialogueState) : sa racine
    n'etait jamais trouvee, donc `scan_dialogue_dup_vars` et
    `scan_dialogue_fonctions_manquantes` ne parcouraient pas cet arbre et
    laissaient passer 15 CS0102 + 1 CS0103 (console VIDE en jeu). On lit
    desormais tout le corps du bloc."""
    out: set = set()
    for m in re.finditer(r"\{ \+?Block Id: \d+, Name: Frontier_\w+\n"
                         r"(.*?)(?=\n\{ |\Z)", blocs_tex, re.S):
        ds = re.search(r"^  DialogueState: (\S+)", m.group(1), re.M)
        if ds:
            out.add(ds.group(1))
    return out


def scan_dialogue_etats_manquants(scenario: Path) -> list:
    """[(etat, cible)] : un OptionNext/Next pointe vers un etat INEXISTANT.

    Vecu 18/11 : le jeu a charge un `Dialogues.ecf` PARTIEL (une regen
    ecrivait pendant la session) -> log « Dialogue state definition for
    Frontier_AppAtelier_TriOk not found! » x4, options mortes, sans autre
    message. Un fichier tronque casse TOUJOURS les derniers etats : ce
    scan le voit dans le fichier lui-meme, regen comprise."""
    conf = Path(scenario) / "Content" / "Configuration"
    path = conf / "Dialogues.ecf"
    if not path.is_file():
        return []
    tex = path.read_bytes().decode("utf-8", errors="replace"
                                  ).replace("\r\n", "\n")
    noms = set(re.findall(r"\{ \+Dialogue Name: (\S+)", tex))
    # mots-cles du moteur, pas des etats ; `undefined` est une sentinelle
    # du vanilla. On ne controle que NOS arbres (Frontier_*) : le vanilla
    # porte ses propres references cassees (RP_Tut_3_Guide_...).
    hors = {"End", "Return", "undefined"}
    out: list = []
    for m in re.finditer(r"\{ \+Dialogue Name: (\S+)\n(.*?)"
                         r"(?=\n\{ \+Dialogue|\Z)", tex, re.S):
        if not m.group(1).startswith("Frontier_"):
            continue
        for c in re.findall(r"^  (?:OptionNext|Next)_\d+: (\S+)",
                            m.group(2), re.M):
            c = c.strip().rstrip(",").strip('"')
            if c not in hors and c not in noms:
                out.append((m.group(1), c))
    return out


def scan_dialogue_blocs_non_fermes(scenario: Path) -> list:
    """[nom] des etats dont l'accolade fermante MANQUE.

    Vecu 18/11 : une edition du generateur avait supprime le `}` final du
    noeud Appro. Le parseur ECF voit alors le `{ +Dialogue` suivant comme
    IMBRIQUE dans le bloc precedent : les etats suivants n'existent pas
    pour le moteur -> « Dialogue state definition for X not found! » en
    cascade, alors que le fichier les contient et que tous les scans
    precedents etaient verts (ils decoupent sur `+Dialogue Name:` sans
    verifier l'equilibre des accolades)."""
    conf = Path(scenario) / "Content" / "Configuration"
    path = conf / "Dialogues.ecf"
    if not path.is_file():
        return []
    tex = path.read_bytes().decode("utf-8", errors="replace"
                                  ).replace("\r\n", "\n")
    out: list = []
    for m in re.finditer(r"\{ \+Dialogue Name: (\S+)\n", tex):
        i = m.start()
        prof, j = 0, i
        while j < len(tex):
            ch = tex[j]
            if ch == "{":
                if prof > 0 and tex.startswith("{ +Dialogue Name:", j):
                    out.append(m.group(1))   # bloc jamais referme
                    break
                prof += 1
            elif ch == "}":
                prof -= 1
                if prof == 0:
                    break
            j += 1
    return out


def scan_dialogue_fonctions_manquantes(scenario: Path) -> list:
    """[(arbre, fonction)] : fonction Frontier_* appelee dans un arbre mais
    declaree nulle part dans cet arbre.

    Vecu 17/11 (log 110340) : `Frontier_Cle` utilisee par Frontier_Stock et
    Frontier_Retirer sans que sa declaration ait ete inseree -> CS0103
    « The name 'Frontier_Cle' does not exist », arbre mort, console VIDE.
    Le compilateur fusionne les Functions des etats d'un arbre en une seule
    classe : une declaration suffit, ou qu'elle soit dans l'arbre."""
    conf = Path(scenario) / "Content" / "Configuration"
    dlg, blocs = conf / "Dialogues.ecf", conf / "BlocksConfig.ecf"
    if not dlg.is_file() or not blocs.is_file():
        return []
    tex = dlg.read_bytes().decode("utf-8", errors="replace"
                                  ).replace("\r\n", "\n")
    etats: dict = {}
    for m in re.finditer(
            r"\{ \+Dialogue Name: (\S+)\n(.*?)(?=\n\{ \+Dialogue|\Z)",
            tex, re.S):
        cibles = [c.strip().strip('"') for c in
                  re.findall(r"^  (?:OptionNext|Next)_\d+: (\S+)",
                             m.group(2), re.M) if c.strip() != "End"]
        etats[m.group(1)] = (cibles, m.group(2))
    racines = _racines_dialogue(blocs.read_bytes().decode(
        "utf-8", errors="replace").replace("\r\n", "\n"))
    # types de retour du C# dialogue : les primitives, mais aussi les
    # interfaces Eleon.Modding (IStructure, IContainer...) et les generiques
    # utilises par les nouvelles fonctions de demontage.
    decl = re.compile(
        r"\b(?:void|int|bool|float|double|string|"
        r"[A-Z]\w*(?:<[^>]+>)?)\s+(Frontier_\w+)\s*\(")
    appel = re.compile(r"\b(Frontier_\w+)\s*\(")
    out: list = []
    for racine in sorted(racines):
        vus, pile, ordre = set(), [racine], []
        while pile and len(vus) < 20000:
            n = pile.pop()
            if n in vus or n not in etats:
                continue
            vus.add(n)
            ordre.append(n)
            pile.extend(etats[n][0])
        corps = "\n".join(etats[n][1] for n in ordre)
        declarees = set(decl.findall(corps))
        appelees = set(appel.findall(corps))
        for f in sorted(appelees - declarees):
            out.append((racine, f))
    return out


def scan_dialogue_dup_vars(scenario: Path) -> list:
    """[(etat, variable, etats)] : variable declaree DEUX fois dans le meme
    arbre de dialogue.

    Vecu 17/11 : `Frontier_DV2` declare dans le hub T2 et dans le noeud du
    container VENTE -> CS0102 « already contains a definition », la classe
    de l'arbre ne compile plus : la console commerce s'ouvre VIDE, sans
    aucun autre message en jeu. Deux arbres differents (T1/T2) peuvent
    legitimement declarer le meme nom. On parcourt donc depuis les racines
    declarees par NOS blocs (DialogueState des blocs Frontier_*)."""
    conf = Path(scenario) / "Content" / "Configuration"
    dlg, blocs = conf / "Dialogues.ecf", conf / "BlocksConfig.ecf"
    if not dlg.is_file() or not blocs.is_file():
        return []
    # CRLF : un fichier ecrit sous Windows casse les regex ancrees sur \n
    # (read_text normalise, read_bytes non) — vecu 17/11
    tex = dlg.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")
    etats: dict = {}
    for m in re.finditer(r"\{ \+Dialogue Name: (\S+)\n(.*?)(?=\n\{ \+Dialogue|\Z)",
                         tex, re.S):
        cibles = [c.strip().strip('"') for c in
                  re.findall(r"^  (?:OptionNext|Next)_\d+: (\S+)",
                             m.group(2), re.M) if c.strip() != "End"]
        etats[m.group(1)] = (cibles,
                             re.findall(r'  Variable_\d+: "([^"]+)"', m.group(2)))
    racines = _racines_dialogue(blocs.read_bytes().decode(
        "utf-8", errors="replace").replace("\r\n", "\n"))
    out: list = []
    for racine in sorted(racines):
        vus, pile, ordre = set(), [racine], []
        while pile and len(vus) < 20000:
            n = pile.pop()
            if n in vus or n not in etats:
                continue
            vus.add(n)
            ordre.append(n)
            pile.extend(etats[n][0])
        props: dict = {}
        for n in ordre:
            for v in etats[n][1]:
                props.setdefault(v, []).append(n)
        for v, ou in props.items():
            if len(ou) > 1:
                out.append((racine, v, ou[:3]))
    return out


def scan_dialogue_vars(scenario: Path) -> list:
    """[(dialogue, variable)] : variable lue par la fonction C# generee mais
    jamais declaree (ni `int/var ... =` dans le bloc Functions, ni
    `Variable_N:` du noeud dialogue).

    Vecu 16/11 : Frontier_VendreContainer incrementait `vendus` et `total`
    sans les declarer -> CS0103, l'etat Frontier_TraderHub2 ne compile PLUS,
    la vente du container ne fait rien (aucun message en jeu) et chaque
    echec inonde le log client de 324 « Cannot process 'DialogOption' »
    (evenements PDA en attente rejetes tant que le script est casse)."""
    # le compilateur FUSIONNE les Variable_N et les Functions de tous les
    # etats d'un ARBRE dans une classe : une variable declaree dans le hub
    # est donc visible dans tous ses noeuds. On modelise pareil — un scan
    # par noeud signalait a tort Frontier_Spent2 (declaree par le hub T2
    # en Variable_4, lue par Frontier_VendreContainer) : vecu 18/11.
    conf = Path(scenario) / "Content" / "Configuration"
    path, blocs = conf / "Dialogues.ecf", conf / "BlocksConfig.ecf"
    if not path.is_file():
        return []
    tex = path.read_bytes().decode("utf-8", errors="replace"
                                  ).replace("\r\n", "\n")
    etats: dict = {}
    for m in re.finditer(r"\{ \+Dialogue Name: (\S+)\n(.*?)(?=\n\{ \+Dialogue|\Z)",
                         tex, re.S):
        corps = m.group(2)
        etats[m.group(1)] = (
            [c.strip().strip('"') for c in re.findall(
                r"^  (?:OptionNext|Next)_\d+: (\S+)", corps, re.M)
             if c.strip() != "End"],
            re.findall(r'  Variable_\d+: "([^"]+)"', corps),
            re.findall(r'^  Functions: "([^"]*)"', corps, re.M))
    racines = (_racines_dialogue(blocs.read_bytes().decode(
        "utf-8", errors="replace").replace("\r\n", "\n"))
        if blocs.is_file() else set(etats))
    out: list = []
    for racine in sorted(racines):
        vus, pile = set(), [racine]
        while pile:
            n = pile.pop()
            if n in vus or n not in etats:
                continue
            vus.add(n)
            pile.extend(etats[n][0])
        if not vus:
            continue
        # champs visibles depuis n'importe quel etat de l'arbre
        arbre_decl = {v for n in vus for v in etats[n][1]}
        arbre_decl |= {d for n in vus for f in etats[n][2]
                       for d in _DECL_RE.findall(f)}
        for n in sorted(vus):
            for f in etats[n][2]:
                for nom in sorted(set(_SELF_RE.findall(f))):
                    if nom not in arbre_decl:
                        out.append((n, nom))
    return out


_GROUP_NAME_RE = re.compile(r"^GroupName:[ \t]*([^#]+)")


def scan_space_poi_groups(scenario: Path) -> list:
    """[(fichier, ligne, groupe)] des `GroupName` de playfields SPATIAUX dont
    le groupe ne correspond a aucun prefab du scenario.

    Vecu 13/11 (Frontier-FR) : `SpaceTradingStationStarter/space_dynamic.yaml`
    portait un bloc a moitie commente — la ligne `- Type:` etait en
    commentaire, mais `GroupName: JunkYardSpace` restait ACTIVE. Le moteur
    cree alors un POI sans type ni prefab et casse la creation de partie
    (`NullReferenceException at PackageSite.IncreaseStub <- FindDisk`), juste
    apres un `Blueprint group 'JunkYardSpace' not found or empty!`.

    Les playfields de SURFACE sont exclus : un groupe vide y est courant
    (`NullPOI`, `DroneBaseSetup*`) et reste benin. Mesure : 0 cas dans la
    vanille 1.20 et dans RE2-FR, 1 seul ici.
    """
    from core.epb_blueprint import read_header
    root = Path(scenario)
    prefabs = root / "Prefabs"
    if not prefabs.is_dir():
        return []
    groupes = set()
    for path in prefabs.rglob("*.epb"):
        entete = read_header(path)
        if entete and entete[0]:
            groupes.add(entete[0].strip())
    if not groupes:
        return []
    out = []
    for path in sorted((root / "Playfields").glob("*/space_dynamic.yaml")):
        for i, ligne in enumerate(read_text_raw(path)[0].splitlines(), 1):
            strip = ligne.strip()
            if strip.startswith("#"):
                continue
            trouve = _GROUP_NAME_RE.match(strip)
            if trouve:
                groupe = trouve.group(1).strip().strip("'").strip()
                if groupe and groupe not in groupes:
                    out.append((str(path.relative_to(root)), i, groupe))
    return out


_SWALLOW_ENTRY = re.compile(r"-\s*(?:GroupName|Prefab|Type)\s*:")
_SWALLOW_KEY = re.compile(r"\b(?:CountMinMax|Probability|Pos|Properties)\s*:")


def scan_poi_comment_swallow(scenario: Path) -> list:
    """[(fichier, ligne)] des entrees POI avalees par un COMMENTAIRE.

    Vecu 23/11 (HomeworldArkenian_Inst_Moon) : le script d'insertion des
    donjons du 15/11 avait perdu les sauts de ligne sur une entree — tout
    le bloc s'est retrouve apres le `#` du marqueur, donc les 2 donjons
    n'existaient plus, sans aucune erreur moteur. Un commentaire normal ne
    porte qu'UNE cle (`# - GroupName: X`) ; une ouverture d'entree PLUS une
    autre cle POI sur la meme ligne = entree aplatie.
    """
    root = Path(scenario)
    out = []
    for path in sorted((root / "Playfields").rglob("*.yaml")):
        for i, ligne in enumerate(read_text_raw(path)[0].splitlines(), 1):
            strip = ligne.strip()
            if not strip.startswith("#"):
                continue
            if _SWALLOW_ENTRY.search(strip) and _SWALLOW_KEY.search(strip):
                out.append((str(path.relative_to(root)), i))
    return out


def scan_sector_double_space(scenario: Path) -> list:
    """[(fichier, coordonnees, [playfields])] des secteurs qui portent PLUS
    d'un playfield SPATIAL.

    Le corpus vanille n'en met jamais deux dans un secteur (mesure : 0 sur
    360). En ajouter un second fait creer au moteur un POI sans donnees de
    playfield : `NullReferenceException at PackageSite.IncreaseStub <-
    FindDisk` et la creation de partie est impossible (vecu 13/11 : la
    reintegration avait pose `Lava_Orbit` et `LavaCollided2_Orbit` dans un
    secteur qui avait deja son orbite). Le crash est systematique et son
    point d'apparition varie avec la graine — d'ou ce controle.
    """
    root = Path(scenario)
    sectors = root / "Sectors" / "Sectors.yaml"
    if not sectors.is_file():
        return []
    espaces = {p.parent.name for p in (root / "Playfields").glob(
        "*/space_dynamic.yaml")}
    if not espaces:
        return []
    out = []
    coord = ""
    block = []
    for i, ligne in enumerate(read_text_raw(sectors)[0].splitlines(), 1):
        strip = ligne.strip()
        if _SECTOR_COORD_RE.match(ligne):
            _flush_double(coord, block, espaces, sectors, out)
            coord = strip.split("Coordinates:", 1)[1].strip()
            block = []
            continue
        if _SECTOR_ITEM_RE.match(ligne) and not strip.startswith("#"):
            row = _SECTOR_ROW_RE.search(strip)
            if row:
                block.append(((row.group(3) or row.group(4) or "").strip(), i))
    _flush_double(coord, block, espaces, sectors, out)
    return out


def _flush_double(coord, block, espaces, sectors, out) -> None:
    spatiaux = [nom for nom, _l in block if nom in espaces]
    if coord and len(spatiaux) > 1:
        out.append((sectors.name, coord, spatiaux))


# entree playfield d'un secteur : `          - ['0,0,0', NomSecteur, Playfield, '']`
# l'offset contient des virgules : on ne peut PAS decouper sur la virgule
_SECTOR_ITEM_RE = re.compile(r"^[ \t]{8,}-[ \t]*\[")
_SECTOR_ROW_RE = re.compile(
    r"\[\s*'[^']*'\s*,\s*(?:'([^']*)'|([^,\]]+))\s*,"
    r"\s*(?:'([^']*)'|([^,\]]+))")
_SECTOR_COORD_RE = re.compile(r"^[ \t]{6}- Coordinates:")


# Cles admises dans un bloc POI de `playfield.yaml` (format ancien), relevees
# sur les 140 playfield.yaml des scenarios vanille 1.20. Les deux sous-sections
# sont des types DIFFERENTS pour le deserialiseur : dans `Random:` (RandomPoiData)
# ni `Name` ni `Prefab` n'existent — les y mettre fait echouer le playfield
# entier (« Property 'Name' not found on type 'PoiData+RandomPoiData' » puis
# « Playfield X has unknown playfield type Undefined », vecu 13/11).
_POI_RANDOM_KEYS = frozenset("""
AuxiliaryPOIs AvoidFactionTerritory Biome BiomesExcluded CountMinMax DroneBaseSetup
DroneProb DroneSetupID DronesMinMax Faction FactionTerritory GroupName InitPower
IsAuxPOI IsCommandCenter IsImportant IsScalingCount LevelMod NoShieldReload POIDistance
PlaceAt Properties ReserveCount ResourceDistance SpawnPOIAvoid SpawnPOIAvoidDistance
SpawnPOINear SpawnPOINearDistance SpawnPOINearRange SpawnResource SpawnResourceRange
Territory TroopTransport Type UseEachGroupPoiOnlyOnce""".split())
_POI_FIXED_KEYS = frozenset("""
Armor Faction FixedPlayerStart InitPower IsCommandCenter Items LevelMod Mode Name
NoShieldReload PlayerArmor Pos Prefab Properties ResourceDistance Rot RotY
SpaceDefenseOverrideDefaults SpaceDefensePrice SpaceDefensePriceMinMax
SpaceDefenseProbability Spawn SpawnResource SpawnResourceRange Status Structure SubMode
Type""".split())
_POI_ITEM_RE = re.compile(r"^[ 	]{8,}- (\w+):")


def scan_static_probability(scenario: Path) -> list:
    """[(fichier, ligne)] des cles `Probability:` dans les sections POIs des
    `playfield_static.yaml` (Random ET Fixed).

    `Probability` n'existe PAS sur PoiData.RandomPoiData/FixedPoiData
    (deobfusque 1.20.1 : seul SpaceDefenseProbability existe, et les POIs
    spatiaux des space_dynamic.yaml sont d'une autre classe ou Probability
    est admis). Sans statut explicite le POI spawnerait toujours : la cle
    est refusee par YamlDotNet -> « Property 'Probability' not found on
    type 'PoiData+RandomPoiData' » -> « Issue with deserializing playfield
    data! » + NRE, scenario impossible a selectionner. Vecu 15/11 : 96
    statics avec des POIs ajoutes portant Probability: 1. Le corpus
    vanille n'a AUCUN Probability dans ses statics (verifie).
    """
    root = Path(scenario)
    out = []
    for path in sorted((root / "Playfields").glob("*/playfield_static.yaml")):
        section = None
        for i, ligne in enumerate(read_text_raw(path)[0].splitlines(), 1):
            if re.match(r"^POIs:", ligne):
                section = "POIs"
                continue
            if section and re.match(r"^[A-Za-z]", ligne):
                section = None
                continue
            if not section:
                continue
            strip = ligne.strip()
            if not strip or strip.startswith("#"):
                continue
            if re.match(r"^Probability:", strip):
                out.append((str(path.relative_to(root)), i))
    return out


def scan_poi_keys(scenario: Path) -> list:
    """[(fichier, ligne, section, cle)] des cles inconnues dans un bloc POI de
    `playfield.yaml`. Le deserialiseur refuse alors TOUT le playfield : « the
    game will not start correctly » + « unknown playfield type Undefined ».

    Les cles d'un item POI vivent a deux retraits : celui du `- Cle:` d'ouverture
    et celui des cles suivantes (+2). Plus profond = sous-liste (`Properties:`),
    ignoree.
    """
    root = Path(scenario)
    out = []
    for path in sorted((root / "Playfields").glob("*/playfield.yaml")):
        section = None
        indent_item = None
        for i, ligne in enumerate(read_text_raw(path)[0].splitlines(), 1):
            if re.match(r"^POIs:", ligne):
                section, indent_item = "POIs", None
                continue
            if re.match(r"^[A-Za-z]", ligne):
                section, indent_item = None, None
                continue
            strip = ligne.strip()
            if section is None or not strip or strip.startswith("#"):
                continue
            if strip in ("Random:", "Fixed:"):
                section, indent_item = strip[:-1], None
                continue
            if section not in ("Random", "Fixed"):
                continue
            trouve = re.match(r"^([ 	]*)(?:- )?(\w+):", ligne)
            if not trouve:
                continue
            indent = len(trouve.group(1))
            if indent_item is None:
                if not strip.startswith("- "):
                    continue
                indent_item = indent
            if indent not in (indent_item, indent_item + 2):
                continue
            cle = trouve.group(2)
            if cle in ("Key", "Value"):    # sous-liste Properties:, jamais un POI
                continue
            admises = _POI_RANDOM_KEYS if section == "Random" else _POI_FIXED_KEYS
            if cle not in admises:
                out.append((str(path.relative_to(root)), i, section, cle))
    return out


# Cles de NIVEAU RACINE admises dans un `playfield.yaml` (format legacy
# PlayfieldYamlData) : releve exhaustif sur le corpus 1.20 (166 fichiers :
# scenarios vanille + Frontier). Une cle inconnue fait echouer le
# deserialiseur YamlDotNet -> « Could not load <playfield>: the game will not
# start correctly » + « unknown playfield type Undefined » (vecu 30/11 :
# `Resources:` recopie du format space_dynamic dans un playfield.yaml legacy).
_PLAYFIELD_YAML_KEYS = frozenset("""
AllowBA AllowBlueprintBA AllowBlueprintCV AllowBlueprintHV AllowBlueprintSV
AllowCV AllowHV AllowMaxCPUTierBA AllowMaxCPUTierCV AllowMaxCPUTierHV
AllowMaxCPUTierSV AllowSV AsteroidResources AtmosphereBreathable
AtmosphereColor AtmosphereDensity AtmosphereEnabled AtmosphereFog
AtmosphereO2 AtmosphereParams BaseAttackCount BaseLevel Biome
BiomeStampTries BiomeTextureReplacements Build ChunkProviderId
CloudsBrightness CloudsDensity CloudsHorizonColor CloudsNightHorizonColor
CloudsNightZenithColor CloudsOpacity CloudsSharpness CloudsZenithColor
CreatureSpawning DayLength DayLightIntensity DayShadowStrength Description
Difficulty DroneBaseSetup DroneSpawning Emissive FixedResources
FogCloudIntensity FogColor FogIntensity FogStartDistance Gravity
GroundFogHeight GroundFogIntensity GroundShapes HumidityHeightFac
HumidityMasks HumidityMinMax HumidityNoiseFac IndestructibleTerrain Instance
IsOrbitPlayfield LandClaimZone LandWaterRatio LegacyBiome LightHorizonColor
LightZenithColor LocalEffect MainBiome Moons Music Nebula NightLightColor
NightLightIntensity NightShadowStrength OrbitUsesLightColor POIs PdaReferral
PfServerWeight PlanetAxis PlanetClass PlanetRotAxis PlanetSize PlanetType
PlayfieldLevel PlayfieldType Presets PvP Radiation RandomDroneBase
RandomPOIs RandomResources RealRadius RestrictToOrigin ScaledRadius SeaLevel
Seed SkyColor SkyHorizonColor Sovereignty SpawnRateZones SpawnZones
SpecialEffectsGlobal SpecialEffectsLocal Stars SubBiomes SunFlare
Temperature TemperatureDay TemperatureGradientRange TemperatureHeightRange
TemperatureMasks TemperatureMinMax TemperatureNight TemperatureNoiseFac
Terrain TerrainHeightMapMax TerrainLevel TroopsTransportContent UseFixed
UseRandom Water WindSpeed WorldName
""".split())


def scan_playfield_legacy_keys(scenario: Path) -> list:
    """[(fichier, ligne, cle)] des cles de niveau RACINE inconnues d'un
    `playfield.yaml` legacy : le playfield NE CHARGE PAS et le jeu refuse de
    demarrer (« the game will not start correctly »), sans que `yamlcheck` ni
    les scans de cles POI ne voient rien (la syntaxe est valide, la cle est
    seulement absente du type PlayfieldYamlData)."""
    root = Path(scenario)
    out = []
    for path in sorted((root / "Playfields").glob("*/playfield.yaml")):
        for i, ligne in enumerate(read_text_raw(path)[0].splitlines(), 1):
            m = re.match(r"^([A-Za-z][A-Za-z0-9_]*):", ligne)
            if m and m.group(1) not in _PLAYFIELD_YAML_KEYS:
                out.append((str(path.relative_to(root)), i, m.group(1)))
    return out


_RADIAL_RE = re.compile(r"^[ \t]*RadialInfo:[ \t]*\[([^\]]*)\]")


def scan_radial_band_units(scenario: Path) -> list:
    """[(fichier, ligne, min, max)] des bandes RadialInfo < 200 m centrees
    sur l'origine : valeurs ecrites en KILOMETRES lues en UNITES par le
    moteur.

    Vecu 02/12 (Frontier-FR) : 39 `-ERR- Did not find a position in space
    for POI using RadialInfo, switching to random position!` a chaque
    creation de partie. `DynamicSpacePlayfield.PublishProject` tire 100 fois
    un rayon dans [min,max] et rejette tout point a moins de 200 m d'un POI
    deja pose : une bande 3-5 (m) du centre est toujours dans la zone du
    champ d'asteroides pose en 0,0,0 -> 100 echecs, repli aleatoire. Le
    corpus (vanille comprise) ecrivait 3,5 pour 3,5 km. Correctif : x1000
    (3-5 -> 3000-5000). Le rayon 0-0 est legitime (position exacte, ex.
    balises a +-10000) : ignore."""
    root = Path(scenario)
    out = []
    for path in sorted((root / "Playfields").glob("*/space_dynamic.yaml")):
        for i, ligne in enumerate(read_text_raw(path)[0].splitlines(), 1):
            if ligne.lstrip().startswith("#"):
                continue
            m = _RADIAL_RE.match(ligne)
            if not m:
                continue
            champs = [c.strip() for c in m.group(1).split(",")]
            if len(champs) < 6:
                continue
            try:
                centre = [float(c) for c in champs[:3]]
                lo, hi = float(champs[4]), float(champs[5])
            except ValueError:
                continue
            if centre == [0.0, 0.0, 0.0] and 0 < hi < 200:
                out.append((str(path.relative_to(root)), i, lo, hi))
    return out


_PDA_TASK_KEYS = None      # rempli depuis le schema PDA (une seule source)


def _pda_task_keys() -> tuple:
    """Cles qui n'existent qu'au niveau TACHE. Source unique :
    `core.pda.schema.TASK_ADVANCED_KEYS` — une liste recopiee ici avait
    oublie `OnActivatePlayfieldOps` et laisse passer un chapitre fautif
    (vecu 23/11 : tout le PDA vide, « Property 'OnActivatePlayfieldOps' not
    found on type 'Eleon.Pda.ChapterData' »)."""
    global _PDA_TASK_KEYS
    if _PDA_TASK_KEYS is None:
        from core.pda.schema import TASK_ADVANCED_KEYS
        _PDA_TASK_KEYS = tuple(TASK_ADVANCED_KEYS)
    return _PDA_TASK_KEYS


def scan_pda_chapter_keys(scenario: Path) -> list:
    """[(fichier, ligne, cle)] des cles de NIVEAU CHAPITRE inconnues du
    schema `core/pda/schema.py`.

    Vecu 23/11 : `OnActivatePlayfieldOps` ecrit sous le chapitre (cle qui
    n'existe qu'au niveau tache) fait jeter TOUT le fichier par YamlDotNet —
    « Property 'OnActivatePlayfieldOps' not found on type
    'Eleon.Pda.ChapterData' » puis « No or incomplete PDA data » : le jeu
    tourne, le PDA est **vide**, aucune mission n'existe. Le controle
    `scan_pda_task_keys` ne l'a pas vu parce qu'il portait une liste
    recopiee ; celui-ci compare au schema complet, donc il attrape aussi les
    fautes de frappe sur les cles de chapitre.
    """
    from core.pda.schema import CHAPTER_FIELDS, CHAPTER_STRUCTURE_KEYS
    root = Path(scenario)
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    if not pda.is_file():
        return []
    connues = {f.key for f in CHAPTER_FIELDS} | set(CHAPTER_STRUCTURE_KEYS)
    out = []
    for i, ligne in enumerate(read_text_raw(pda)[0].splitlines(), 1):
        strip = ligne.strip()
        if not strip or strip.startswith("#") or not strip.endswith(":"):
            continue
        if len(ligne) - len(ligne.lstrip()) != 4:      # 4 = cle de chapitre
            continue
        cle = strip[:-1]
        if cle in _pda_task_keys():                    # deja vu par scan_pda_task_keys
            continue
        if cle not in connues:
            out.append((str(pda.relative_to(root)), i, cle))
    return out


def scan_pda_task_level_keys(scenario: Path) -> list:
    """[(fichier, ligne, cle)] des cles de NIVEAU CHAPITRE ou ACTION ecrites
    au niveau TACHE.

    Vecu 26/11 au premier lancement du chapitre d'accueil Frontier : un
    `Description:` place sous `TaskTitle` (alors que TaskData n'a pas cette
    propriete) fait jeter TOUT le PDA — « Property 'Description' not found on
    type 'Eleon.Pda.TaskData' ». Les scans existants ne voyaient pas ce sens :
    `scan_pda_task_keys` ne cherche que les cles de tache ecrites TROP HAUT,
    `scan_pda_chapter_keys` ne regarde que l'indentation 4.

    L'indentation seule ne suffit PAS pour ce controle : l'indentation 8 sert
    aussi aux `Names:`/`Types:` des `ChapterActivation` et aux `Faction:` des
    `Rewards`. On passe donc par le parseur (enfants directs d'un
    `TaskTitle`), et la ligne remontee est cherchee dans le texte.
    """
    from core.pda.schema import TASK_ADVANCED_KEYS, TASK_FIELDS, TASK_STRUCTURE_KEYS
    from core.yamllite.parser import parse_yaml_text

    root = Path(scenario)
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    if not pda.is_file():
        return []
    connues = ({f.key for f in TASK_FIELDS} | set(TASK_STRUCTURE_KEYS)
               | set(TASK_ADVANCED_KEYS))
    texte = read_text_raw(pda)[0]
    lignes = texte.splitlines()
    out = []
    try:
        doc = parse_yaml_text(texte)
    except Exception:                      # YAML casse : d'autres scans le disent
        return []
    for noeud in doc.nodes:
        if getattr(noeud, "key", None) != "Chapters":
            continue
        for chap in noeud.children:
            for enfant in chap.children:
                if getattr(enfant, "key", None) != "Tasks":
                    continue
                for tache in enfant.children:
                    for cle in tache.children:
                        if getattr(cle, "key", None) in (None, "TaskTitle"):
                            continue
                        if cle.key in connues:
                            continue
                        # localiser la ligne pour le rapport (`raw` est la
                        # ligne source complete de l'entree)
                        motif = (getattr(cle, "raw", "") or "").rstrip("\r\n")
                        ligne = next((i for i, l in enumerate(lignes, 1)
                                      if l.rstrip() == motif), 0)
                        out.append((str(pda.relative_to(root)), ligne, cle.key))
    return out


_PDA_PROXIMITY_CHECKS = ("NearPoi", "NearUnit", "NearResource")

def scan_pda_proximity_dialogue_loop(scenario: Path,
                                     prefix: str = "") -> list:
    """[(fichier, ligne, chapitre)] des chapitres dont l'ACTIVATION est une
    proximite ET qui ouvrent un dialogue de chapitre (`StartMessage: dlg;`).

    Vecu 23/11 en jeu : le check `NearPoi` reste vrai tant que le joueur est
    dans le rayon, donc le `StartMessage: dlg;` rejoue a chaque evaluation —
    le dialogue se rouvre en boucle des qu'on le ferme et qu'on bouge. Idiome
    correct : un chapitre-palier sans dialogue (`RepeatConditions` +
    `ChapterData ... Activatable Never` sur lui-meme) qui chaine le chapitre
    de mission porteur du dialogue.

    Le corpus Frontier n'a aucun cas reel (0 avant l'arc) : le scan tourne
    sur tout le fichier, pas seulement sur `prefix`.
    """
    root = Path(scenario)
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    if not pda.is_file():
        return []
    lignes = read_text_raw(pda)[0].splitlines()
    debuts = [i for i, l in enumerate(lignes, 1)
              if l.startswith("  - ChapterTitle: ")]
    fins = [d - 1 for d in debuts[1:]] + [len(lignes)]
    out = []
    for debut, fin in zip(debuts, fins):
        jeton = lignes[debut - 1].split(":", 1)[1].strip()
        if not jeton.startswith(prefix):
            continue
        dans_activation = False
        proximite = False
        dialogue = False
        for ligne in lignes[debut - 1:fin]:
            strip = ligne.strip()
            indent = len(ligne) - len(ligne.lstrip())
            if indent == 4 and strip == "ChapterActivation:":
                dans_activation = True
                continue
            if indent <= 4 and strip and not strip.startswith("-"):
                dans_activation = False
            if dans_activation and re.match(
                    r"-\s*Check:\s*(NearPoi|NearUnit|NearResource)\s*$", strip):
                proximite = True
            if indent == 4 and strip.startswith("StartMessage: dlg;"):
                dialogue = True
        if proximite and dialogue:
            out.append((str(pda.relative_to(root)), debut, jeton))
    return out


# `StartMessage`/`CompletedMessage` d'un dialogue : `dlg;<Nom>[;<Nom>;<sec>]|`
_PDA_DLG_RE = re.compile(r"^(?:StartMessage|CompletedMessage):[ \t]*dlg;([^|]*)")


def scan_pda_missing_dialogues(scenario: Path, prefix: str = "pda_FL") -> list:
    """[(fichier, ligne, nom)] des dialogues cites par NOS chapitres
    (`prefix`) et absents de `Dialogues.ecf`.

    Vecu 23/11 : un `CompletedMessage: dlg;FL2_Choice|` (ou un `Check:
    DialogOption` / `Names:`) sans bloc correspondant ne produit AUCUNE erreur
    au chargement : la mission se valide dans le vide, le joueur ne voit
    jamais le choix ni son epilogue. `yamlcheck` ne le voit pas non plus.

    Le scan est limite au prefixe de l'arc : le contenu RE2 d'origine contient
    deja des references mortes (`SM_UCH_FindATrace_*`), on n'ajoute donc
    aucune erreur de baseline.
    """
    root = Path(scenario)
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    ecf = root / "Content" / "Configuration" / "Dialogues.ecf"
    if not pda.is_file() or not ecf.is_file():
        return []
    connus = set(re.findall(r"(?m)^\{ \+Dialogue Name: (\w+)",
                            read_text_raw(ecf)[0]))
    out = []
    dedans = False
    noms_attendus = False
    indent_noms = 0
    for i, ligne in enumerate(read_text_raw(pda)[0].splitlines(), 1):
        entete = re.match(r"^  - ChapterTitle: (\S+)", ligne)
        if entete:
            dedans = entete.group(1).startswith(prefix)
            noms_attendus = False
            continue
        if re.match(r"^[A-Za-z_]", ligne):        # cle de niveau 0
            dedans = False
            continue
        if not dedans:
            continue
        strip = ligne.strip()
        m = _PDA_DLG_RE.match(strip)
        if m:
            for nom in m.group(1).split(";"):
                nom = nom.strip()
                if nom and not nom.isdigit() and nom not in connus:
                    out.append((str(pda.relative_to(root)), i, nom))
            noms_attendus = False
            continue
        if strip == "Check: DialogOption":
            noms_attendus = True
            continue
        if noms_attendus and strip == "Names:":
            indent_noms = len(ligne) - len(ligne.lstrip())
            continue
        if noms_attendus and indent_noms and strip.startswith("- "):
            if len(ligne) - len(ligne.lstrip()) <= indent_noms:
                noms_attendus = False
                continue
            nom = strip[2:].strip().strip("'\"")
            if nom and nom not in connus:
                out.append((str(pda.relative_to(root)), i, nom))
            continue
        noms_attendus = False
    return out


def scan_pda_task_keys(scenario: Path) -> list:
    """[(fichier, ligne, cle)] des cles de NIVEAU TACHE ecrites au niveau
    chapitre dans `Extras/PDA/PDA.yaml`.

    Vecu 13/11 : `OnCompletePdaDataOps` place sous le chapitre fait jeter tout
    le PDA par le deserialiseur (« Property 'OnCompletePdaDataOps' not found
    on type 'Eleon.Pda.ChapterData' » puis « No or incomplete PDA data ») : le
    jeu tourne mais AUCUNE mission n'existe. Ces cles n'existent qu'au niveau
    tache (indentation 8 espaces ; `schema.TASK_ADVANCED_KEYS`).
    """
    root = Path(scenario)
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    if not pda.is_file():
        return []
    out = []
    for i, ligne in enumerate(read_text_raw(pda)[0].splitlines(), 1):
        strip = ligne.strip()
        if strip.startswith("#") or not strip.endswith(":"):
            continue
        cle = strip[:-1]
        if cle not in _pda_task_keys():
            continue
        indent = len(ligne) - len(ligne.lstrip())
        if indent <= 4:              # 4 = chapitre ; 8 = tache
            out.append((str(pda.relative_to(root)), i, cle))
    return out


# Cles de tache portant une liste d'ops (`OpName: parametres`).
_PDA_OPS_KEYS = ("OnActivatePlayerOps", "OnActivatePlayfieldOps",
                 "OnActivateUIOps", "OnDeactivatePlayerOps",
                 "OnDeactivatePlayfieldOps", "OnDeactivateUIOps",
                 "OnCompletePlayerOps", "OnCompletePlayfieldOps",
                 "OnCompleteUIOps", "OnCompletePdaDataOps")


def scan_pda_ops_unquoted(scenario: Path) -> list:
    """[(fichier, ligne, texte)] des items d'ops PDA laisses NUS alors qu'ils
    contiennent `: ` (`- InventoryOp: X`).

    Vecu 28/11 (contrat de Livraison) : un item nu `Op: valeur` se lit comme
    un MAPPING YAML, pas comme une chaine — le YamlDotNet du jeu leve une
    YamlException (« Exception during deserialization ») et rejette TOUT le
    fichier : PDA vide, plus aucune mission. Prouve contre le jeu lui-meme
    (client 1.20) : cochee (`'...'`), repliee (`>-`) ou sans espace apres le
    deux-points passent ; nue echoue. Le corpus n'a jamais d'op nue (265
    cochees, 4 repliees). Nos parseurs yamllite, eux, relisent la ligne telle
    quelle : le round-trip byte-identique masquait le defaut.
    """
    root = Path(scenario)
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    if not pda.is_file():
        return []
    out = []
    indent_ops = 0
    motif_cle = re.compile("(?:" + "|".join(_PDA_OPS_KEYS) + "):")
    for i, ligne in enumerate(read_text_raw(pda)[0].splitlines(), 1):
        strip = ligne.strip()
        indent = len(ligne) - len(ligne.lstrip())
        if indent_ops and indent <= indent_ops:      # fin de la liste d'ops
            indent_ops = 0
        if motif_cle.fullmatch(strip):
            indent_ops = indent
            continue
        if not indent_ops or not strip.startswith("- "):
            continue
        item = strip[2:].strip()
        if not item or item[0] in "'\"[]>|":         # cochée, repliée, liste
            continue
        if ": " in item or item.endswith(":"):
            out.append((str(pda.relative_to(root)), i, item))
    return out


def scan_pda_reward_stack(scenario: Path) -> list:
    """[(fichier, ligne, item, count, pile)] des recompenses d'ITEM dont le
    `Count` depasse la pile de l'objet (`StackSize`, herite du `Ref`).

    Vecu 02/12 (Frontier-FR) : `PentaxidCrystal` a une pile de 50 et les lots
    a paliers en donnaient 60/60/120 -> le moteur logue a chaque chargement du
    PDA « Malformed item reward specification in chapter '...': count too
    high » (client 1.20.1 : `reward.Count > max stack`). La recompense est mal
    formee ; il faut la decouper en plusieurs entree <= pile (60 -> 50 + 10).
    """
    root = Path(scenario)
    conf = root / "Content" / "Configuration" / "ItemsConfig.ecf"
    pda = root / "Extras" / "PDA" / "PDA.yaml"
    if not (conf.is_file() and pda.is_file()):
        return []
    from core.ecf.model import EcfBlock
    from core.ecf.parser import parse_ecf_file
    defs = {}
    for node in parse_ecf_file(conf).nodes:
        if not isinstance(node, EcfBlock):
            continue
        nom = node.get_property("Name")
        if not nom:
            continue
        pile = node.get_property("StackSize")
        ref = node.get_property("Ref") or ""
        try:
            direct = int(float(pile)) if pile is not None else None
        except ValueError:
            direct = None
        defs[str(nom).strip()] = (str(ref).strip().strip('"'), direct)
    piles = {}

    def _pile(nom, vus=()):
        if nom in piles:
            return piles[nom]
        if nom in vus or nom not in defs:
            return None
        ref, direct = defs[nom]
        val = direct if direct is not None else _pile(ref, vus + (nom,))
        if val is not None:
            piles[nom] = val
        return val

    for nom in defs:
        _pile(nom)
    out = []
    lignes = read_text_raw(pda)[0].splitlines()
    for i, ligne in enumerate(lignes):
        m = re.match(r"^\s*- Item:[ \t]*([A-Za-z0-9_]+)[ \t]*$", ligne)
        if not m or m.group(1) not in piles:
            continue
        for k in (i + 1, i + 2):
            c = (re.match(r"^\s*Count:[ \t]*(\d+)[ \t]*$", lignes[k])
                 if k < len(lignes) else None)
            if c:
                if int(c.group(1)) > piles[m.group(1)]:
                    out.append((str(pda.relative_to(root)), i + 1,
                                m.group(1), int(c.group(1)),
                                piles[m.group(1)]))
                break
    return out


def scan_sectors_header(scenario: Path) -> list:
    """[(fichier, 0, "SolarSystems")] si le `Sectors.yaml` n'a plus son
    en-tete. Le jeu ne parse alors plus la galaxie et refuse de lancer :
    « Property 'Name' not found on type ...StubTreeRegistryCollection » puis
    « No sectors specified ». Vecu 13/11 : une reecriture du fichier avait
    perdu les 7 premieres lignes (`GalaxyMode`, `Sectors: []`,
    `SolarSystems:`). `yamlcheck` ne le voit pas : le YAML reste valide.
    """
    root = Path(scenario)
    sectors = root / "Sectors" / "Sectors.yaml"
    if not sectors.is_file():
        return []
    texte = read_text_raw(sectors)[0]
    if not re.search(r"^SolarSystems:", texte, re.M):
        return [(sectors.name, 0, "SolarSystems")]
    return []


def scan_sun_warp_targets(scenario: Path) -> list:
    """[(fichier, ligne, systeme)] des systemes `SolarSystems` qui portent
    un playfield soleil (`Sun*`) mais AUCUN secteur `SpaceWarpTarget`.

    Le routeur warp vise a l'arrivee les portes `<Systeme> [Sun Right]`...
    autour du soleil : sans secteur SpaceWarpTarget dans le systeme,
    « Sector for playfield 'X [Sun Right]' not found » puis
    DirectoryNotFoundException et NRE/ArgumentNullException en boucle a
    chaque frame — obligation de quitter (vecu 15/11 : systeme SoS converti
    du legacy, qui n'avait pas de portes). Sont exclus : les systemes
    d'instance (marque `# INSTANCE`, atteints par teleport PDA, jamais au
    warp) et les systemes au style flow ancien (secteurs lignes directes,
    sans secteur imbrique `- Coordinates:` — corpus de test historique).
    """
    root = Path(scenario)
    sectors = root / "Sectors" / "Sectors.yaml"
    if not sectors.is_file():
        return []
    out = []
    nom = ""
    ligne_nom = 0
    soleil = False
    porte = False
    imbrique = False

    def flush():
        nonlocal nom, ligne_nom, soleil, porte, imbrique
        if nom and imbrique and soleil and not porte:
            out.append((sectors.name, ligne_nom, nom))
        nom, ligne_nom, soleil, porte, imbrique = "", 0, False, False, False

    for i, ligne in enumerate(
            read_text_raw(sectors)[0].splitlines(), 1):
        m = re.match(r"^ {2,4}- Name: *(.+?)\s*$", ligne)
        if m:
            flush()
            nom = m.group(1).strip().strip("'\"")
            ligne_nom = i
            continue
        if not nom:
            continue
        if _SECTOR_COORD_RE.match(ligne):
            imbrique = True
        if "INSTANCE" in ligne.upper() and "#" in ligne:
            porte = True  # systeme d'instance : jamais atteint au warp
            continue
        if _SECTOR_ITEM_RE.match(ligne) and not ligne.strip().startswith("#"):
            row = _SECTOR_ROW_RE.search(ligne.strip())
            if row:
                type_pf = (row.group(3) or row.group(4) or "").strip()
                if type_pf.casefold().startswith("sun"):
                    soleil = True
                elif type_pf.startswith("SpaceWarpTarget"):
                    porte = True
    flush()
    return out


def scan_sector_composition(scenario: Path) -> list:
    """[(fichier, ligne, secteur, code)] des secteurs `SpaceWarpTarget`
    qui portent une SECONDE entree playfield.

    Le corpus vanilla n'y met que la porte de warp (0 cas sur 360 secteurs) ;
    y poser une lune ou une orbite charge le secteur en playfields
    concurrents au meme offset (vecu 13/11 : 26 secteurs ainsi composes apres
    reintegration de playfields orphelins — la consequence en jeu n'est pas
    prouvee, RE2-FR en porte 59 et se lance, d'ou un simple avertissement).
    """
    root = Path(scenario)
    sectors = root / "Sectors" / "Sectors.yaml"
    if not sectors.is_file():
        return []
    out = []
    coord = ""
    block = []

    def flush():
        if not coord or len(block) < 2:
            return
        if not any(n.casefold().startswith("spacewarptarget")
                   for _l, n in block):
            return
        for line, name in block:
            if not name.casefold().startswith("spacewarptarget"):
                out.append((sectors.name, line, coord, "warp"))
                return

    for i, ligne in enumerate(
            read_text_raw(sectors)[0].split("\n"), 1):
        strip = ligne.strip()
        if _SECTOR_COORD_RE.match(ligne):
            flush()
            coord = strip.split("Coordinates:", 1)[1].strip()
            block = []
            continue
        if _SECTOR_ITEM_RE.match(ligne) and not strip.startswith("#"):
            row = _SECTOR_ROW_RE.search(strip)
            if row:
                name = row.group(3) or row.group(4) or ""
                block.append((i, name.strip()))
    flush()
    return out


def scan_blocs_frontier_loc(scenario: Path) -> list:
    """[(bloc, cle)] : blocs `Frontier_*` dont la cle `Info:` manque dans
    Extras/Localization.csv -> le jeu affiche le nom technique (vecu 18/11 :
    regen_apps n'ecrivait pas la localisation, et la regen commerce purgeait
    ensuite ces cles).

    Limite volontairement a NOS blocs : trois blocs vanilla du corpus
    (RadarTracker, TrapDoor, HeavyWindowA) pointent vers la cle d'un AUTRE
    bloc, cas legitime qu'un scan global signalerait a tort."""
    root = Path(scenario)
    blocks = root / "Content" / "Configuration" / "BlocksConfig.ecf"
    loc = root / "Extras" / "Localization.csv"
    if not blocks.is_file() or not loc.is_file():
        return []
    cles = {ln.split(",", 1)[0].strip().strip('"')
            for ln in loc.read_bytes().decode("utf-8-sig",
                                              errors="replace").splitlines()}
    texte = blocks.read_bytes().decode("utf-8-sig", errors="replace")
    out = []
    for m in re.finditer(r"\{\s*\+?Block Id: \d+, Name: (Frontier_\w+)"
                         r"\r?\n(.*?)(?=\r?\n\{ |\Z)", texte, re.S):
        cle = re.search(r"^  Info: ([^\s,]+)", m.group(2), re.M)
        if cle and cle.group(1) not in cles:
            out.append((m.group(1), cle.group(1)))
    return out


def scan_deco_showuser(scenario: Path) -> list:
    """[(bloc, showuser)] : decorations de biome rendues visibles.

    Un bloc `Shape: Deco` (plante/arbre/rocher de biome) avec
    `ShowUser` != No est enregistre comme bloc joueur : le chargement du
    playfield passe alors dans `InstancingManager.AddPrefab(BlockId)` et
    crashe en NullReferenceException (vecu 18/11 : HollywoodJuniperDesktop
    passe en Yes -> crash au chargement d'Akua).

    `IsTerrainDecoration: true` n'est PAS un critere : les deployables
    visibles (tentes, lampes, AutoMiningDevice) le portent legitimement.
    """
    root = Path(scenario)
    blocks = root / "Content" / "Configuration" / "BlocksConfig.ecf"
    if not blocks.is_file():
        return []
    texte = blocks.read_bytes().decode("utf-8-sig", errors="replace")
    champs: dict = {}
    out = []
    for m in re.finditer(r"\{\s*\+?\s*(?:Block\s+)?(?:Id:\s*\d+,\s*)?"
                         r"Name:\s*(\S+)\s*[,\n](.*?)(?=\n\{\s|\Z)",
                         texte, re.S):
        nom, corps = m.group(1), m.group(2)
        d = {}
        for k in ("Shape", "ShowUser", "Ref", "IsTerrainDecoration"):
            mm = re.search(r"^\s*" + k + r":\s*([^\n#]*)", corps, re.M)
            if mm:
                d[k] = mm.group(1).strip().strip('"')
        if "Ref" in d and d["Ref"] in champs:
            base = dict(champs[d["Ref"]])
            base.update(d)
            d = base
        champs[nom] = d
        shape = (d.get("Shape") or "").lower()
        visible = (d.get("ShowUser") or "").lower() not in ("no", "nobutcsv")
        if visible and shape == "deco":
            out.append((nom, d.get("ShowUser") or "defaut"))
    return out

_CUSTOM_MODEL = "@modelsFrontier/"
_DAMAGE_KEY = "Mesh-Damage-"


def scan_driller_radius(scenario: Path) -> list:
    """[(item, radius)] : items Class: Driller avec Radius > 5.

    Le moteur plafonne le rayon de creusement des Driller a 5 : toute
    valeur superieure est refusee au chargement (log client 5232 :
    "Driller id=1481: Radius must be less or equal 5", vecu 23/11 avec
    Radius: 8) et le forage reste silencieusement au cap.
    """
    path = Path(scenario) / "Content" / "Configuration" / "ItemsConfig.ecf"
    if not path.is_file():
        return []
    out: list = []
    item = None
    child_class = None
    radius = None
    depth = 0
    for ln in (path.read_bytes().decode("utf-8-sig", errors="replace")
               .replace("\r\n", "\n").split("\n")):
        code = re.sub(r"#.*", "", ln)
        s = code.strip()
        if depth == 1 and re.match(r"\{\s*Child\b", s):
            depth = 2
            child_class = None
            radius = None
            continue
        if depth == 2 and s == "}":
            if child_class == "Driller" and radius is not None and radius > 5:
                out.append((item, radius))
            depth = 1
            child_class = None
            radius = None
            continue
        if depth == 1 and s == "}":
            item = None
            depth = 0
            continue
        if depth == 0 and s.startswith("{"):
            m = re.search(r"\bName:\s*([^,\s]+)", s)
            item = m.group(1) if m else None
            depth = 1
            continue
        if depth == 2:
            m = re.match(r"Class:\s*(\w+)", s)
            if m:
                child_class = m.group(1)
            m = re.match(r"Radius:\s*(\d+)", s)
            if m:
                radius = int(m.group(1))
    return out


def _blocks_config(scenario: Path) -> dict:
    """{nom: {"line": n, "keys": {cle: valeur}, "ref": nom|None}} des blocs
    de `BlocksConfig.ecf`, lus en texte brut (pas de parse+render)."""
    path = Path(scenario) / "Content" / "Configuration" / "BlocksConfig.ecf"
    if not path.is_file():
        return {}
    texte = path.read_bytes().decode("utf-8-sig", errors="replace")
    out: dict = {}
    cur = None
    for i, ln in enumerate(texte.replace("\r\n", "\n").split("\n"), 1):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("{") and cur is None:
            m = re.search(r"(?:^|[{,]\s*)\+?(?:Block\s+)?Name:\s*([^,\s]+)", s)
            if m:
                cur = {"line": i, "keys": {}, "ref": None}
                out[m.group(1)] = cur
                # Ref peut etre sur la ligne d'entete (cas le plus courant)
                mr = re.search(r"(?:^|[{,]\s*)Ref:\s*([^,\s]+)", s)
                if mr:
                    cur["ref"] = mr.group(1)
                    cur["keys"]["Ref"] = mr.group(1)
            continue
        if s.startswith("}"):
            cur = None
            continue
        if cur is None:
            continue
        m = re.match(r"([A-Za-z][\w-]*):\s*([^#]*)", s)
        if m:
            cle, val = m.group(1), m.group(2).strip().strip('"')
            cur["keys"][cle] = val
            if cle == "Ref":
                cur["ref"] = val
    return out


def scan_custom_model_damage(scenario: Path) -> list:
    """[(bloc, ligne, ref)] des blocs a modele custom qui HERITENT de
    `Mesh-Damage-N` sans le redefinir.

    Le Ref (generateur vanilla) pointe `Mesh/D0..D3`, absents de nos prefabs
    custom : au chargement le moteur logue « Damage model 'Mesh-Damage-N'
    not found on block X » et la liste des modeles de degats reste vide — le
    bloc ne peut plus etre retire au multi-outil (vecu 20/11, GeneratorMST4).
    Le correctif pointe les cles sur le noeud `Mesh` du prefab custom.
    """
    blocks = _blocks_config(scenario)
    out = []
    for nom, blk in blocks.items():
        if not (blk["keys"].get("Model") or "").startswith(_CUSTOM_MODEL):
            continue
        if any(k.startswith(_DAMAGE_KEY) for k in blk["keys"]):
            continue
        ref, vus = blk["ref"], set()
        while ref and ref in blocks and ref not in vus:
            vus.add(ref)
            if any(k.startswith(_DAMAGE_KEY) for k in blocks[ref]["keys"]):
                out.append((nom, blk["line"], ref))
                break
            ref = blocks[ref]["ref"]
    return out


def scan_dark_faction_palette(scenario: Path) -> list:
    """[(bloc, ligne)] des blocs qui empruntent `TextureTable: 5`.

    La palette 5 est celle de Rise of the Dark Faction (textures 296-305,
    flesh/symelit) : l'appliquer a un bloc d'un autre scenario REMPLACE la
    palette vanilla proposee par le pinceau (vecu 22/11, HullFullLarge :
    le pinceau des grandes coques n'offrait plus que les textures RDF).
    """
    return [(nom, blk["line"]) for nom, blk in _blocks_config(scenario).items()
            if blk["keys"].get("TextureTable") == "5"]


def fix_custom_model_damage(scenario: Path, apply: bool = False, store=None) -> dict:
    """Pointe `Mesh-Damage-1..4` sur le noeud `Mesh` des blocs a modele custom
    qui heritaient des chemins vanilla (`Mesh/D0..D3`)."""
    rep = {"id": "custom_model_damage", "edits": 0, "files": 0, "details": []}
    cibles = {nom for nom, _line, _ref in scan_custom_model_damage(scenario)}
    if not cibles:
        return rep
    path = Path(scenario) / "Content" / "Configuration" / "BlocksConfig.ecf"
    text, eol = read_text_raw(path)
    lignes = text.split("\n")
    out, cur, n = [], None, 0
    for ln in lignes:
        s = ln.strip()
        if s.startswith("{") and cur is None:
            m = re.search(r"(?:^|[{,]\s*)\+?(?:Block\s+)?Name:\s*([^,\s]+)", s)
            if m:
                cur = m.group(1)
                out.append(ln)
                if cur in cibles:
                    ind = re.match(r"[ \t]*", ln).group(0) + "  "
                    for k in range(1, 5):
                        out.append(f"{ind}{_DAMAGE_KEY}{k}: Mesh/D{k - 1}")
                    n += 4
                continue
        if s.startswith("}"):
            cur = None
        out.append(ln)
    if n:
        if apply:
            _apply(path, "\n".join(out), eol, store)
        rep["files"] = 1
        rep["edits"] = n
        rep["details"].append(f"BlocksConfig.ecf : {n} cle(s) ajoutee(s)")
    return rep


# ---------------------------------------------------------------------------
# Cles ECF dupliquees dans un bloc (vecu 21/11, Frontier_WindTurbineIdle) :
# le parseur du jeu ajoute chaque propriete dans un dictionnaire par nom et
# lève « ArgumentException: An item with the same key has already been
# added » puis NRE au demarrage — le scenario ne charge pas. Notre parseur
# interne tolere les doublons : le controle prelaunch est le seul garde-fou.
# ---------------------------------------------------------------------------

_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s*:")


def _header_keys(header: str) -> list:
    """Cles de la ligne d'entete d'un bloc `{ ... Name: X, Ref: Y`.

    Un `Name` AVANT la premiere virgule est l'identifiant de l'element
    (`{ Block Name: X`, `{ Element Name: X`, `{ +Dialogue Name: X`) et non
    une propriete stockee : le meme nom peut donc exister dans le corps
    sans etre un doublon (BAIConfig.ecf : 215 faux positifs sinon)."""
    header = header.split("#", 1)[0]
    ident, _, props = header.partition(",")
    keys = [k for k in re.findall(r"([A-Za-z0-9_]+)\s*:", ident) if k != "Name"]
    return keys + re.findall(r"([A-Za-z0-9_]+)\s*:", props)


def scan_ecf_duplicate_keys(scenario: Path) -> list:
    """[(fichier, line, cle)] des proprietes declarees DEUX fois dans le
    meme bloc ECF (meme niveau d'accolades)."""
    conf = Path(scenario) / "Content" / "Configuration"
    out = []
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        lines = (path.read_bytes().decode("utf-8", errors="replace")
                 .replace("\r\n", "\n").split("\n"))
        stack = []
        for i, raw in enumerate(lines, 1):
            ln = raw.strip()
            if ln.startswith("#") or not ln:
                continue
            if _MONOLINE_RE.match(raw):
                counter = Counter(_header_keys(_MONOLINE_RE.match(raw).group(2)))
                out.extend((path.name, i, k) for k, c in counter.items() if c > 1)
                continue
            if ln.startswith("{"):
                stack.append(Counter(_header_keys(ln)))
                continue
            if ln.startswith("}"):
                if stack:
                    stack.pop()
                continue
            m = _KEY_RE.match(raw)
            if not m or not stack:
                continue
            key = m.group(1)
            stack[-1][key] += 1
            if stack[-1][key] == 2:
                out.append((path.name, i, key))
    return out


def fix_ecf_duplicate_keys(scenario: Path, apply: bool = False, store=None) -> dict:
    """Supprime les lignes de proprietes dupliquees (la PREMIERE occurrence
    gagne), bloc par bloc et niveau par niveau."""
    rep = {"id": "ecf_duplicate_keys", "edits": 0, "files": 0, "details": []}
    conf = Path(scenario) / "Content" / "Configuration"
    for path in sorted(conf.glob("*.ecf")) if conf.is_dir() else []:
        lines = (path.read_bytes().decode("utf-8", errors="replace")
                 .replace("\r\n", "\n").split("\n"))
        stack, drop = [], set()
        for i, raw in enumerate(lines, 1):
            ln = raw.strip()
            if ln.startswith("#") or not ln:
                continue
            if _MONOLINE_RE.match(raw):
                continue
            if ln.startswith("{"):
                stack.append(Counter(_header_keys(ln)))
                continue
            if ln.startswith("}"):
                if stack:
                    stack.pop()
                continue
            m = _KEY_RE.match(raw)
            if not m or not stack:
                continue
            stack[-1][m.group(1)] += 1
            if stack[-1][m.group(1)] > 1:
                drop.add(i)
        if not drop:
            continue
        out = [ln for i, ln in enumerate(lines, 1) if i not in drop]
        if apply:
            _apply(path, "\n".join(out), "\r\n", store)
        rep["files"] += 1
        rep["edits"] += len(drop)
        rep["details"].append(path.name + " : " + str(len(drop)) + " cle(s)")
    return rep


# ---- Decon : feuilles et templates sans rendement (vecu 25/11) ------------
# Semantique moteur (SymbolService.CleanActivator, verifiee le 25/11) : un
# objet est decompose en `Inputs` seulement si son template n'est pas
# "feuille" — feuille si `DeconOverride: Stop`, `BaseItem: true`, ou tous
# inputs terminaux (BaseItem ou sans template) ; une feuille est rendue a
# l'identique, rendement NUL. Sans `Continue`, nos templates familles (inputs
# tous BaseItem) ne rendaient rien, sans aucune erreur au log.

_DECON_BLOCK_RE = re.compile(r"\{\s*\+?(Template|Item|Block)\b[^,}]*,?\s*Name:\s*([^\s,}]+)")


def _decon_blocs(texte: str) -> dict:
    """{nom: (type, corps)} des blocs de premier niveau, commentaires ignores."""
    texte = texte.replace("\r\n", "\n")
    hors = []          # # et " " neutralises (meme longueurs)
    i, n, inq = 0, len(texte), False
    buf = list(texte)
    while i < n:
        c = texte[i]
        if inq:
            if c == '"':
                inq = False
            elif c != "\n":
                buf[i] = " "
        elif c == "#":
            while i < n and texte[i] != "\n":
                buf[i] = " "
                i += 1
            continue
        elif c == '"':
            inq = True
            buf[i] = " "
        i += 1
    net = "".join(buf)
    out, prof, debut = {}, 0, None
    for i, c in enumerate(net):
        if c == "{":
            if prof == 0:
                debut = i
            prof += 1
        elif c == "}":
            prof -= 1
            if prof == 0 and debut is not None:
                blk = texte[debut:i + 1]
                ent = re.match(r"\s*\{\s*\+?\w+\b[^,}]*,?\s*Name:\s*([^\s,}]+)", blk)
                if ent:
                    out[ent.group(1)] = blk
                debut = None
    return out


def _decon_inputs(corps: str) -> list:
    m = re.search(r"\{\s*Child\s+Inputs(.*?)\}", corps, re.S)
    return re.findall(r"^\s*([A-Za-z_]\w*)\s*:", m.group(1), re.M) if m else []


def scan_decon_feuilles(scenario: Path) -> list:
    """[(nom, raison)] des objets (hors terrain, hors objets de test) dont le
    template rend l'objet LUI-MEME au lieu de ses ingredients :
    - 'stop'    : DeconOverride: Stop explicite ;
    - 'vide'    : template sans aucun input, soit avec Continue (temps NaN),
      soit en recette decon pure `Target: ""` (rendement nul) ; une recette
      gratuite vanilla (Target non vide, sans Continue) est une feuille
      ACCEPTEE (decon sans effet, pas d'exploit possible) ;
    - 'feuille' : sans Continue et tous les inputs sont terminaux (BaseItem
      ou sans template).
    Les BaseItem eux-memes sont des terminaux VOLONTAIRES : non signales.
    """
    conf = Path(scenario) / "Content" / "Configuration"
    fich_tpl = conf / "Templates.ecf"
    if not fich_tpl.is_file():
        return []
    tpl = {n: c for n, c in _decon_blocs(
        fich_tpl.read_bytes().decode("utf-8", errors="replace")).items()}
    objets = {}
    for nom_fich in ("BlocksConfig.ecf", "ItemsConfig.ecf"):
        p = conf / nom_fich
        if p.is_file():
            objets.update(_decon_blocs(
                p.read_bytes().decode("utf-8", errors="replace")))
    terrain = set()
    base = Path(BASE_CONFIG) / "BlocksConfig.ecf"
    if base.is_file():
        for m in re.finditer(r"\{\s*\+?Block Id:\s*(\d+),\s*Name:\s*([^\s,}]+)",
                             base.read_bytes().decode("utf-8", errors="replace")):
            if int(m.group(1)) <= 255:
                terrain.add(m.group(2))

    def est_baseitem(corps):
        return bool(re.search(r"(?m)^\s*BaseItem:\s*true\b", corps))

    def decon(corps):
        m = re.search(r"(?m)^\s*DeconOverride:\s*(\w+)", corps)
        return m.group(1) if m else ""

    out = []
    for nom, corps in objets.items():
        if nom in terrain:
            continue
        if re.match(r"^(Test|OreTemplate|ComponentsTemplate|FoodTemplate)", nom) \
                or nom.endswith("Template") or nom.startswith("SpawnEgg"):
            continue
        t = tpl.get(nom)
        if t is None:
            continue                    # sans template : scan dedie ailleurs
        if est_baseitem(t):
            continue                    # terminal volontaire
        ov = decon(t)
        if ov == "Stop":
            out.append((nom, "stop"))
        elif not _decon_inputs(t):
            # recette gratuite vanilla (Target non vide, pas de Continue) :
            # feuille acceptee (decon sans effet, pas d'exploit possible)
            if ov == "Continue" or re.search(r'(?m)^\s*Target:\s*""\s*$', t):
                out.append((nom, "vide"))
        elif ov != "Continue":
            decomposable = any(
                i in tpl and not est_baseitem(tpl[i]) for i in _decon_inputs(t))
            if not decomposable:
                out.append((nom, "feuille"))
    return out


def scan_decon_cycles(scenario: Path) -> list:
    """[(chemin,)] des boucles de decomposition (A -> B -> ... -> A) dans
    Templates.ecf : la recursion du deconstructeur ne termine pas ->
    stack overflow -> le client crash NATIVEMENT, sans message
    (vecu 25/11 soir : CrushedStone -> RockDust -> CrushedStone,
    WoodLogs -> WoodPlanks -> WoodLogs, 2 auto-references NPC).

    Un template est consideré decomposable si : pas `BaseItem`, pas
    `Stop`, inputs non vides, et (`Continue` ou au moins un input dont le
    template existe sans etre `BaseItem`). Les BaseItem sont les
    terminateurs de la recursion.
    """
    conf = Path(scenario) / "Content" / "Configuration"
    fich = conf / "Templates.ecf"
    if not fich.is_file():
        return []
    tpl = _decon_blocs(fich.read_bytes().decode("utf-8", errors="replace"))

    def est_base(corps):
        return bool(re.search(r"(?m)^\s*BaseItem:\s*true\b", corps))

    def ov(corps):
        m = re.search(r"(?m)^\s*DeconOverride:\s*(\w+)", corps)
        return m.group(1) if m else ""

    graphe = {}
    for nom, corps in tpl.items():
        if est_base(corps) or ov(corps) == "Stop":
            continue
        ins = _decon_inputs(corps)
        if not ins:
            continue
        if ov(corps) != "Continue" and not any(
                i in tpl and not est_base(tpl[i]) for i in ins):
            continue                        # feuille : pas de recursion
        graphe[nom] = ins

    cycles, vus = [], set()

    def dfs(nom, chemin):
        if nom in chemin:
            cycles.append(tuple(chemin[chemin.index(nom):] + [nom]))
            return
        if nom in vus or nom not in graphe:
            return
        vus.add(nom)
        for i in graphe[nom]:
            dfs(i, chemin + [nom])

    for n in list(graphe):
        dfs(n, [])
    return [(c,) for c in cycles]



def scan_lootgroup_param1_float(scenario: Path) -> list:
    """[(fichier, ligne, groupe, item)] : `Item_N:` d'un LootGroup dont
    `param1` est un DECIMAL.

    Vecu 02/12 (crash client) : dans un CONTENEUR, `param1` est la
    probabilite (0..1, decimal) et `param2` la quantite ; dans un LOTGROUP,
    c'est l'INVERSE — `param1` = quantite (entier ou "min,max"), `param2` =
    probabilite. Des lors que param1 vaut `0.50`, le chargeur leve
    « Parsing int error '0.50' », abandonne le groupe, puis le conteneur qui
    le cite leve « Missing lootgroup 'X' in container N » et la structure
    qui contient ce conteneur finit en NullReferenceException dans
    ActivityManager.createTileEntity.
    """
    root = Path(scenario)
    path = root / "Content" / "Configuration" / "LootGroups.ecf"
    if not path.is_file():
        return []
    out = []
    groupe = None
    for i, ligne in enumerate(
            read_text_raw(path)[0].splitlines(), 1):
        m = re.match(r"\{\s*\+?LootGroup\s+Name:\s*(\S+)", ligne)
        if m:
            groupe = m.group(1)
            continue
        if ligne.startswith("}"):
            groupe = None
            continue
        if groupe is None:
            continue
        m = re.match(r"\s*Item_\d+:\s*([^,]+),\s*param1:\s*([^,]+)", ligne)
        if m and "." in m.group(2):
            out.append((str(path.relative_to(root)), i, groupe,
                        m.group(1).strip()))
    return out


def scan_egroup_unknown_classes(scenario: Path) -> list:
    """[(fichier, ligne, groupe, classe)] des membres d'un EGroup dont la
    classe n'existe pas dans `EClassConfig.ecf`.

    Vecu 03/12 (crash au lancement du scenario) : la passe de realisme a
    ajoute les groupes de RE2-FR `PolarisDronePatrol` (Eden_*) et
    `PirateHoverPatrol` (DroneHover*) a Frontier-FR, qui ne definit aucune de
    ces classes. Au chargement de la config : « Missing entity class internal
    id=... in group=... in entity groups » puis exception — le scenario ne
    demarre pas, avant meme le choix du playfield. Les cles de groupe
    (`Faction:`, `SpawnInSameDirection:`) ne sont pas des classes : seuls les
    membres de la forme `Nom: "min, max"` sont verifies.
    """
    root = Path(scenario)
    conf = root / "Content" / "Configuration"
    eclass = conf / "EClassConfig.ecf"
    groups = conf / "EGroupsConfig.ecf"
    if not eclass.is_file() or not groups.is_file():
        return []
    classes = set(re.findall(r"\{\s*\+?Entity Name:\s*([A-Za-z0-9_]+)",
                             read_text_raw(eclass)[0]))
    out = []
    groupe = None
    for i, ligne in enumerate(read_text_raw(groups)[0].splitlines(), 1):
        if ligne.lstrip().startswith("#"):
            continue
        m = re.match(r"\{\s*\+?EGroup\s+Name:\s*(\S+)", ligne)
        if m:
            groupe = m.group(1)
            continue
        if ligne.lstrip().startswith("}"):
            groupe = None
            continue
        if groupe is None:
            continue
        m = re.match(r'\s*([A-Za-z0-9_]+)\s*:\s*"', ligne)
        if m and m.group(1) not in classes:
            out.append((str(groups.relative_to(root)), i, groupe, m.group(1)))
    return out


# Sections de `DroneBaseSetup:` ou `Name:` designe une CLASSE d'entite :
# `- FreeDrones:` (liste), `StockDescription > Name:` et les stocks planetaires
# `- Name: X` suivis d'un `Type: FighterDrone/TroopTransport`.
_DB_HEAD_RE = re.compile(r"^DroneBaseSetup:\s*(?:#.*)?$")
_DB_FREE_RE = re.compile(r"^(\s+)- FreeDrones:\s*(?:#.*)?$")
_DB_LIST_RE = re.compile(r"^\s+- Name:\s*\[([^\]]*)\]")
_DB_SCALAR_RE = re.compile(r"^\s+- Name:\s*([A-Za-z0-9_]+)\s*$")
_DB_TYPE_RE = re.compile(
    r"^\s+Type:\s*(?:FighterDrone|TroopTransport)\s*$")
_DB_STOCK_RE = re.compile(r"^\s+StockDescription:\s*(?:#.*)?$")
_DB_NAME_RE = re.compile(
    r"^\s+Name:\s*(?:\[([^\]]*)\]|([A-Za-z0-9_]+))\s*$")


def scan_playfield_spawn_classes(scenario: Path) -> list:
    """[(fichier, ligne, classe)] des classes d'entites citees par un
    `DroneBaseSetup:` de playfield et absentes de `EClassConfig.ecf`.

    Vecu 03/12 : la passe de conflit ecrivait les drones spatiaux de RE2-FR
    (`DroneSpaceZiraxLaser/Plasma`, `...PolarisBeamLaser`, `...TraderRailgun`,
    `Eden_SpaceDroneBanditT1`) dans les 56 playfields spatiaux de Frontier-FR,
    qui ne definit aucune de ces classes : 494 references mortes, sans aucun
    controle (les scans ne verifiaient que `Entities:/Names:`).
    """
    root = Path(scenario)
    eclass = root / "Content" / "Configuration" / "EClassConfig.ecf"
    if not eclass.is_file():
        return []
    classes = set(re.findall(r"\{\s*\+?Entity Name:\s*([A-Za-z0-9_]+)",
                             read_text_raw(eclass)[0]))
    out = []
    for path in sorted((root / "Playfields").glob("*/*.yaml")):
        if path.name not in ("playfield_static.yaml", "playfield_dynamic.yaml",
                             "space_dynamic.yaml", "playfield.yaml"):
            continue
        lignes = read_text_raw(path)[0].splitlines()
        # pile des cles ouvertes dans DroneBaseSetup (indent, nom) : le
        # contexte d'un `Name:` est la derniere cle, pas l'indentation brute
        # (FreeDrones a 6 esp, SpaceVessels a 8, leurs items a 10).
        pile = []
        for i, brute in enumerate(lignes):
            if brute.lstrip().startswith("#"):
                continue
            ligne = brute.split("#", 1)[0].rstrip()
            if not ligne.strip():
                continue
            ind = len(ligne) - len(ligne.lstrip())
            if ind == 0 and ligne[0].isalpha():
                pile = [(0, "DroneBaseSetup")] if _DB_HEAD_RE.match(ligne) else []
                continue
            while pile and pile[-1][0] >= ind:
                pile.pop()
            if not pile:
                continue
            libre = _DB_FREE_RE.match(ligne)
            cle = re.match(r"^(\s*)([A-Za-z_]\w*):\s*(?:#.*)?$", ligne)
            if libre:
                pile.append((ind, "FreeDrones"))
                continue
            if cle and not ligne.lstrip().startswith("-"):
                pile.append((ind, cle.group(2)))
                continue
            ctx = pile[-1][1]
            m = _DB_LIST_RE.match(ligne) if ctx == "FreeDrones" else None
            if ctx == "StockDescription":
                m = _DB_NAME_RE.match(ligne)
            if m:
                # `- Name: []` (liste vide) : groupe 2 absent du motif
                champ = next((g for g in m.groups() if g), "")
                for jeton in champ.split(","):
                    nom = jeton.strip().strip("'\"")
                    if nom and nom not in classes:
                        out.append((str(path.relative_to(root)), i + 1, nom))
                continue
            m = _DB_SCALAR_RE.match(ligne)
            if m and any(_DB_TYPE_RE.match(x)
                         for x in lignes[i + 1:i + 6]):
                if m.group(1) not in classes:
                    out.append((str(path.relative_to(root)), i + 1,
                                m.group(1)))
    return out


def scan_factions_force_attack(scenario: Path) -> list:
    """[(fichier, ligne, faction, cible)] des cibles d'un `ForceAttack:`
    absentes des factions declarees dans le meme fichier.

    Vecu 03/12 : `pass_force_attack` ecrivait `Eden_Defender` (faction joueur
    de RE2) dans Frontier, qui ne la declare pas -> au demarrage
    « -ERR- Faction.ecf: faction with name 'Eden_Defender' not found », et la
    relation d'attaque est ignoree (pas de crash). Le nom de la faction
    joueur depend du scenario : ne jamais l'ecrire en dur.
    """
    root = Path(scenario)
    path = root / "Content" / "Configuration" / "Factions.ecf"
    if not path.is_file():
        return []
    texte = read_text_raw(path)[0]
    noms = set(re.findall(
        r'\{\s*Faction Id:\s*\d+,\s*Name:\s*"([A-Za-z0-9_]+)"', texte))
    out = []
    faction = None
    for i, ligne in enumerate(texte.splitlines(), 1):
        if ligne.lstrip().startswith("#"):
            continue
        m = re.match(r'\{\s*Faction Id:\s*\d+,\s*Name:\s*"([A-Za-z0-9_]+)"',
                     ligne)
        if m:
            faction = m.group(1)
            continue
        if ligne.lstrip().startswith("}"):
            faction = None
            continue
        m = re.match(r"\s*ForceAttack:\s*(.*)$", ligne)
        if not (m and faction):
            continue
        valeur = m.group(1).split("#", 1)[0].strip().strip('"')
        for jeton in valeur.split(","):
            cible = jeton.strip()
            if cible and cible not in noms:
                out.append((str(path.relative_to(root)), i, faction, cible))
    return out


def _template_blocks(texte: str) -> list:
    """[(debut, fin, nom, target)] des blocs `Template` (accolades comptees,
    commentaires retires). `Target` absent = `LargeC` (defaut du moteur) ;
    `Target: ""` = ensemble vide."""
    lignes = texte.splitlines()
    out = []
    i = 0
    while i < len(lignes):
        ligne = lignes[i].split("#", 1)[0].rstrip()
        m = re.match(r"\{\s*\+?Template Name:\s*(\S+)", ligne)
        if not m:
            i += 1
            continue
        nom, prof, j = m.group(1), ligne.count("{") - ligne.count("}"), i
        while prof > 0 and j + 1 < len(lignes):
            j += 1
            corps = lignes[j].split("#", 1)[0]
            prof += corps.count("{") - corps.count("}")
        corps = chr(10).join(lignes[i:j + 1])
        cible = re.search(r'(?m)^[ \t]*Target:[ \t]*("[^"]*"|\S*)', corps)
        if cible is None:
            stations = {"LargeC"}
        else:
            stations = {x.strip() for x in
                        cible.group(1).strip('"').split(",") if x.strip()}
        out.append((i, j, nom, stations))
        i = j + 1
    return out


def scan_template_duplicate_outputs(scenario: Path) -> list:
    """[(fichier, ligne, nom, stations)] des Templates qui produisent le
    MEME objet pour une station commune.

    Vecu 03/12 : `ActivatorSettings.BatchBuildDevice` construit un
    dictionnaire `sortie -> template` PAR STATION ; deux templates de meme
    sortie sur une station commune levent « An item with the same key has
    already been added » a chaque creation de tile entity (constructeur de
    la capsule de depart : 2x key 2048, 1x 8794). Frontier en portait 40
    noms dupliques (jusqu'a 5 copies). Des variantes de MEME nom pour des
    stations DISJOINTES restent legitimes.
    """
    root = Path(scenario)
    path = root / "Content" / "Configuration" / "Templates.ecf"
    if not path.is_file():
        return []
    blocs = _template_blocks(read_text_raw(path)[0])
    par_nom = {}
    out = []
    for debut, fin, nom, stations in blocs:
        vus = par_nom.setdefault(nom, [])
        for d0, f0, st0 in vus:
            communes = stations & st0
            if communes:
                out.append((str(path.relative_to(root)), debut + 1, nom,
                            tuple(sorted(communes))))
                break
        vus.append((debut, fin, stations))
    return out


# ---------------------------------------------------------------------------
# IA : cles et valeurs lues par le moteur (client 1.20, decompile)
# ---------------------------------------------------------------------------
# Registre ToolboxOptions (MemoryHelper : "EAI" + nom). Un nom inconnu leve
# « AI class not found! » et l'entite ne s'initialise pas.
AI_TASKS = frozenset("""
Swim Territorial AttackLocal Approach ApproachAttack ApproachSpot
WanderDistance Wander FollowLeader RangedAttackTarget FleeOnHurt ReturnHome
RunawayFromEntity TurretAttackTarget TurretAimTarget TurretFindBestTarget
TurretActivateAll TraderTalksTo EntityTalksTo DroneRangePatrol
ManagerRangePatrol DroneAttackTarget ManagerVesselAttack DroneFindTargetIfHurt
DroneHuntAfterLostDetection DronePathPatrol ManagerPathPatrol
DroneSentryPatrol ManagerTroopTransport ManagerFreighter ManagerShipFighter
ManagerFreeFighter ManagerGroundBase ManagerDroneGuardArea
ManagerPlanetVessel ManagerSpaceVessel ManagerVesselCaptured
TargetEntitiesAround TargetDroneDetection TargetPlanetVesselDetection
TargetOnHurt TargetEntity TargetEntity500m AttackManeuverCVCircle
AttackBomberJetFly AttackInterceptorJetFly ManagerHelicopterAttack
ManagerFighterBays AttackShipFighterLauncher ManagerShipFighterDetection
ManagerRelationship ManagerOverride ManagerSimpleDetectionForPOI
""".split())
AI_TARGETS = frozenset({"EntitiesAround", "DroneDetection",
                        "PlanetVesselDetection", "OnHurt", "Entity",
                        "Entity500m"})
# BAISensorTarget.SelectStream ne teste QUE ces 9 sous-chaines ; les autres
# tokens d'AttackableTypes sont ignores en silence.
AI_ATTACKABLE = frozenset({"Animal", "Player", "HV", "SV", "CV", "PlayerBike",
                           "BA", "NPCFighter", "EnemyDrone"})
AI_MOVEMENT = frozenset({"GroundMovement", "BigSizeFly", "SmallSizeFly",
                         "SmallSizeSwim"})
AI_MISSIONS = frozenset({"SpacePatrol", "Freighter", "Immobile"})
_ENTITY_HEAD_RE = re.compile(r"^\{\s*\+?Entity Name:\s*([A-Za-z0-9_]+)")
_AITASK_RE = re.compile(r"^\s*AITask-(\d+):\s*([A-Za-z0-9_]+)")
_AITARGET_RE = re.compile(r"^\s*AITarget-(\d+):\s*([A-Za-z0-9_]+)")
_MOVEMENT_RE = re.compile(r"^\s*MovementController:\s*(\S+)")
_BEHAVIOR_RE = re.compile(r"^\s*BehaviorName:\s*(\S+)")
_ATTACKABLE_RE = re.compile(r"AttackableTypes:\s*([^#]+)")
_MISSION_RE = re.compile(r"^\s*Mission:\s*(\S+)")
_HINT_KEYS = ("IsHunting", "IsScavenger")


def _entity_blocks(lignes):
    """[(nom, ligne 1-based, lignes du bloc)] des `{ +?Entity Name`."""
    out, cur, prof = [], None, 0
    for i, ln in enumerate(lignes):
        s = ln.split("#", 1)[0]
        m = _ENTITY_HEAD_RE.match(s)
        if m and cur is None:
            cur = [m.group(1), i + 1, [s]]
            prof = s.count("{") - s.count("}")
            if prof <= 0:
                out.append(cur)
                cur = None
            continue
        if cur is not None:
            cur[2].append(s)
            prof += s.count("{") - s.count("}")
            if prof <= 0:
                out.append(cur)
                cur = None
    return out


def _child_at_depth(bloc):
    """[(ligne, enfant ouvert)] pour situer une propriete dans un `Child`."""
    pile, out = [], []
    for ln in bloc:
        m = re.match(r"\s*\{\s*Child\s+([A-Za-z0-9_]+)", ln)
        if m:
            pile.append(m.group(1))
            out.append((ln, pile[-1]))
            continue
        out.append((ln, pile[-1] if pile else ""))
        for ch in re.findall(r"\}", ln):
            if pile:
                pile.pop()
    return out


_ENGINE_BEHAVIORS = None


def _engine_behaviors() -> set:
    """Arbres de comportement reellement embarques par le client : chaines
    `Behaviors/...` de `resources.assets` (source du resolveur du moteur).

    Vecu 04/12 : un pool BAIConfig sur `Behaviors/Activities/AnimalMeleeAttack`
    (le vrai chemin est `Actions/`) fait loguer « Behavior does not exists » a
    chaque chargement de playfield. Set vide si le client n'est pas a
    l'emplacement standard : le controle est alors ignore, jamais bloquant.
    """
    global _ENGINE_BEHAVIORS
    if _ENGINE_BEHAVIORS is None:
        asset = (Path(BASE_CONFIG).parent.parent / "Client" / "Empyrion_Data"
                 / "resources.assets")
        noms = set()
        if asset.is_file():
            import mmap
            with open(asset, "rb") as f, mmap.mmap(
                    f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                noms = {m.decode("ascii", "ignore") for m in
                        re.findall(rb"Behaviors/[A-Za-z0-9_/]+", mm)}
        _ENGINE_BEHAVIORS = noms
    return _ENGINE_BEHAVIORS


_BASE_ATTACK_ENTITIES = ("ZiraxMinigunBaseAttack", "ZiraxShotgunBaseAttack")


def scan_is_hunting_inconnu(scenario: Path,
                            vanille: set | None = None) -> list:
    """[(genre, fichier, ligne, detail)] des IsHunting > 0 sur une espece
    qui n'a pas IsHunting > 0 dans la VANILLE.

    Vecu 09/12 : IsHunting: 100 ajoute sur 6 especes RE2 (Spinosaurus,
    WoodWalker, MegalonopsBrown, AlienBug02, AlienBug03, TotalHorror)
    dont la variante de chasse PlanetLife n'existe pas dans le client
    (aucun chemin Behaviors/PlanetLife dans resources.assets) : behavior
    null -> NRE JoinDrive a l'entree du playfield des qu'un PNJ de
    l'espece spawn (AlienBug03 dans Contact Point Alpha).
    `vanille` permet d'injecter le corpus en test."""
    racine = Path(scenario)
    eclass = racine / 'Content' / 'Configuration' / 'EClassConfig.ecf'
    if not eclass.is_file():
        return []
    if vanille is None:
        van_file = Path(BASE_CONFIG) / 'EClassConfig.ecf'
        vanille = set()
        if van_file.is_file():
            for nom, _debut, bloc in _entity_blocks(
                    read_text_raw(van_file)[0].splitlines()):
                for ln in bloc:
                    if re.match(r'\s*IsHunting:\s*[1-9]', ln):
                        vanille.add(nom)
                        break
    out = []
    for nom, debut, bloc in _entity_blocks(
            read_text_raw(eclass)[0].splitlines()):
        if nom in vanille:
            continue
        for k, ln in enumerate(bloc):
            if re.match(r'\s*IsHunting:\s*[1-9]', ln):
                out.append(('is_hunting_inconnu',
                            str(eclass.relative_to(racine)), debut + k,
                            f'{nom}: IsHunting sur une espece sans '
                            'variante de chasse PlanetLife dans le '
                            'client (behavior null, NRE JoinDrive au '
                            'chargement)'))
                break
    return out


def scan_is_hunting_inconnu(scenario: Path,
                            vanille: set | None = None) -> list:
    """[(genre, fichier, ligne, detail)] des IsHunting > 0 sur une espece
    qui n'a pas IsHunting > 0 dans la VANILLE.

    Vecu 09/12 : IsHunting: 100 ajoute sur 6 especes RE2 (Spinosaurus,
    WoodWalker, MegalonopsBrown, AlienBug02, AlienBug03, TotalHorror)
    dont la variante de chasse PlanetLife n'existe pas dans le client
    (aucun chemin Behaviors/PlanetLife dans resources.assets) : behavior
    null -> NRE JoinDrive a l'entree du playfield des qu'un PNJ de
    l'espece spawn (AlienBug03 dans Contact Point Alpha).
    `vanille` permet d'injecter le corpus en test."""
    racine = Path(scenario)
    eclass = racine / 'Content' / 'Configuration' / 'EClassConfig.ecf'
    if not eclass.is_file():
        return []
    if vanille is None:
        van_file = Path(BASE_CONFIG) / 'EClassConfig.ecf'
        vanille = set()
        if van_file.is_file():
            for nom, _debut, bloc in _entity_blocks(
                    read_text_raw(van_file)[0].splitlines()):
                for ln in bloc:
                    if re.match(r'\s*IsHunting:\s*[1-9]', ln):
                        vanille.add(nom)
                        break
    out = []
    for nom, debut, bloc in _entity_blocks(
            read_text_raw(eclass)[0].splitlines()):
        if nom in vanille:
            continue
        for k, ln in enumerate(bloc):
            if re.match(r'\s*IsHunting:\s*[1-9]', ln):
                out.append(('is_hunting_inconnu',
                            str(eclass.relative_to(racine)), debut + k,
                            f'{nom}: IsHunting sur une espece sans '
                            'variante de chasse PlanetLife dans le '
                            'client (behavior null, NRE JoinDrive au '
                            'chargement)'))
                break
    return out


def scan_base_attack_vision(scenario: Path) -> list:
    """[(fichier, ligne, detail)] des troupes de debarquement qui ne voient
    ou ne ciblent pas le joueur.

    Les deux classes de soldats laches par un transport de base attaquent
    les structures : leur `VisionSensor` vanilla ne contient que
    `VisibleSubTypes: "BA"`. Elles ignorent donc le defenseur (et ne
    reagissent pas a ses tirs). Le correctif est de reprendre la liste de
    `ZiraxMinigun` (le soldat qui attaque) : `VisibleTypes` ET
    `AttackableTypes` avec `Player`, **SANS `BA`**.

    Vecu 10/12/2026 : la premiere version du correctif ajoutait `BA` aux
    deux listes ; la base etant toujours a portee, l'IA s'y verrouillait
    et n'engageait jamais le joueur. `BA` est donc un DEFAUT ici (les
    robots de combat AssaultMech/Mechanoid, eux, gardent `BA` : ils ne
    sont pas concernes par ce scan).
    """
    root = Path(scenario)
    eclass = root / "Content" / "Configuration" / "EClassConfig.ecf"
    if not eclass.is_file():
        return []
    lignes = read_text_raw(eclass)[0].splitlines()
    out = []
    for nom, debut, bloc in _entity_blocks(lignes):
        if nom not in _BASE_ATTACK_ENTITIES:
            continue
        texte = "\n".join(bloc)
        vis = re.search(r'VisibleTypes:\s*"([^"]*)"', texte)
        cible = re.search(r'AttackableTypes:\s*"([^"]*)"', texte)
        types = {t.strip() for t in vis.group(1).split(",")} if vis else set()
        cibles = {t.strip() for t in cible.group(1).split(",")} if cible else set()
        manques = []
        if vis is None:
            if "VisibleSubTypes" in texte:
                manques.append("Player absent de VisibleTypes (capteur BA-only)")
            else:
                manques.append("VisionSensor/VisibleTypes absent")
        else:
            if "Player" not in types:
                manques.append("Player absent de VisibleTypes")
            if "BA" in types:
                manques.append("BA dans VisibleTypes (l'IA vise la base)")
        if cible is None:
            manques.append("TargetSensor absent (joueur non ciblable)")
        else:
            if "Player" not in cibles:
                manques.append("Player absent d'AttackableTypes")
            if "BA" in cibles:
                manques.append("BA dans AttackableTypes (l'IA vise la base)")
        # Arme en main : une arme anti-blocs (Class EMPAttackBlocks /
        # AttackBlocks) ne peut PAS toucher une entite (vecu 10/12 : les
        # troupes portaient 3 armes, dont deux anti-blocs, et restaient
        # passives sous le feu du joueur). Les autres soldats Zirax n'en
        # portent qu'UNE : c'est le modele a suivre.
        arme = re.search(r'ItemsOnEnterGame:\s*(.+)', texte)
        if arme is not None:
            liste = arme.group(1).split('#')[0]
            noms = [x.strip().strip('"') for x in liste.split(',') if x.strip()]
            anti_bloc = [n for n in noms if "AttackBlocks" in n or "DestroyBlocks" in n]
            if anti_bloc:
                manques.append("arme anti-blocs dans ItemsOnEnterGame ("
                               + ", ".join(anti_bloc) + ") : ne peut pas "
                               "toucher le joueur")
            elif len(noms) > 1:
                manques.append("plusieurs armes dans ItemsOnEnterGame "
                               "(l'arme en main n'est pas garantie)")
        if manques:
            line = debut
            for k, ln in enumerate(bloc):
                if "VisionSensor" in ln or "VisibleSubTypes" in ln:
                    line = debut + k
                    break
            out.append((str(eclass.relative_to(root)), line,
                        f"{nom}: {', '.join(manques)}"))
    return out


# Transports d'attaque a 1 point dans la VANILLE (Zirax) : hors controle.
_VANILLA_CHEAP_TRANSPORTS = ("TroopTransport", "TroopTransportSmall")
_FRIEND_ALERT_RE = re.compile(r"\s*FriendAlert(?:Radius|Probability):\s*([\d.]+)")


def scan_base_attack_stability(scenario: Path) -> list:
    """[(fichier, ligne, detail)] des deux amplificateurs scenario du bug de
    recyclage des cibles IA (client 1.20.1, vecu 08/12 : « ArgumentNullException
    ... Parameter name: key » en boucle pendant une attaque de base,
    docs/limites_moteur.md).

    Une cible partagee entre allis part DEUX fois dans la file de retrait du
    capteur quand elle est aussi a plus de 1,2 x la portee de detection ; son
    jeton, rendu deux fois au pool, finit dans deux capteurs et le minuteur
    IA plante sur le jeton vide. Le partage configurable est
    `FriendAlertRadius/Probability` (defaut moteur 0, absent de la vanille).
    L'autre levier est le nombre de transports par attaque : cout vanille
    16 points (petit) et 24 (grand) — a 4 points, un prix 30 achetait 7
    transports et 35 soldats.
    """
    root = Path(scenario)
    conf = root / "Content" / "Configuration"
    out = []
    eclass = conf / "EClassConfig.ecf"
    if eclass.is_file():
        lignes = read_text_raw(eclass)[0].splitlines()
        for nom, debut, bloc in _entity_blocks(lignes):
            for k, ln in enumerate(bloc):
                m = _FRIEND_ALERT_RE.match(ln)
                if m and float(m.group(1)) > 0:
                    out.append((str(eclass.relative_to(root)), debut + k,
                                f"{nom}: FriendAlert {m.group(1)}"))
                    break
    fw = conf / "FactionWarfare.ecf"
    if not fw.is_file():
        return out
    categorie = None
    for i, ln in enumerate(read_text_raw(fw)[0].splitlines(), 1):
        if ln.lstrip().startswith("#"):
            continue
        if re.match(r"\s*\{\s*Element Name:\s*\w+", ln):
            categorie = ""
        elif categorie is None:
            continue
        elif ln.startswith("}"):
            categorie = None
        elif categorie == "" and re.match(r"\s*Category:\s", ln):
            categorie = ln.split(":", 1)[1].strip().strip('"')
        m = re.match(r"\s*CommandPointsLvl1:\s*([\d.]+)", ln)
        if (m and "Transport" in categorie
                and categorie not in _VANILLA_CHEAP_TRANSPORTS
                and float(m.group(1)) < 12):
            out.append((str(fw.relative_to(root)), i,
                        f"{categorie}: CommandPointsLvl1 {m.group(1)} "
                        f"(vanille 16)"))
    return out


def scan_ai_config(scenario: Path, behavior_names: set | None = None) -> list:
    """[(genre, fichier, ligne, detail)] des cles IA que le moteur refuse ou
    ignore en silence.

    Valeurs verifiees dans le client 1.20 : registre `ToolboxOptions` pour
    `AITask`/`AITarget`, `BAISensorTarget` (9 tokens), `BAIController` (4
    mouvement), `ToolboxEventArgs` (3 `Mission`). Un `AITask-N` inconnu leve
    « AI class not found! » (entite non initialisee) ; un trou dans la
    numerotation coupe toutes les taches suivantes. Un arbre absent de
    `resources.assets` (BAIConfig ou EClass) logue « Behavior does not
    exists » ; `behavior_names` permet d'injecter le corpus en test.
    """
    root = Path(scenario)
    out = []
    connus = behavior_names if behavior_names is not None else _engine_behaviors()
    conf = root / "Content" / "Configuration"
    eclass = conf / "EClassConfig.ecf"
    if eclass.is_file():
        lignes = read_text_raw(eclass)[0].splitlines()
        for nom, debut, bloc in _entity_blocks(lignes):
            taches = {}
            for k, ln in enumerate(bloc):
                m = _AITASK_RE.match(ln)
                if m:
                    taches[int(m.group(1))] = m.group(2)
                    if m.group(2) not in AI_TASKS:
                        out.append(("ai_task_unknown", str(eclass.relative_to(root)),
                                    debut + k, f"{nom}: AITask-{m.group(1)} {m.group(2)}"))
                m = _AITARGET_RE.match(ln)
                if m and m.group(2) not in AI_TARGETS:
                    out.append(("ai_target_unknown", str(eclass.relative_to(root)),
                                debut + k, f"{nom}: AITarget-{m.group(1)} {m.group(2)}"))
                m = _MOVEMENT_RE.match(ln)
                if m and m.group(1) not in AI_MOVEMENT:
                    out.append(("ai_movement", str(eclass.relative_to(root)),
                                debut + k, f"{nom}: {m.group(1)}"))
                m = _ATTACKABLE_RE.search(ln)
                if m:
                    morts = [t.strip() for t in m.group(1).strip().strip('"').split(",")
                             if t.strip() and t.strip() not in AI_ATTACKABLE]
                    if morts:
                        out.append(("ai_attackable", str(eclass.relative_to(root)),
                                    debut + k, f"{nom}: {', '.join(morts)}"))
            nums = sorted(taches)
            if nums and nums != list(range(1, len(nums) + 1)):
                out.append(("ai_task_gap", str(eclass.relative_to(root)),
                            debut, f"{nom}: AITask {nums}"))
            # IsHunting/IsScavenger lus dans le Child Hints uniquement
            ctx = _child_at_depth(bloc)
            for k, (ln, enfant) in enumerate(ctx):
                for cle in _HINT_KEYS:
                    if re.match(r"\s*" + cle + r"\s*:", ln) and enfant != "Hints":
                        out.append(("ai_hint_level", str(eclass.relative_to(root)),
                                    debut + k, f"{nom}: {cle} hors Hints"))
    bai = conf / "BAIConfig.ecf"
    if eclass.is_file() and bai.is_file():
        pool = set(re.findall(r'(?m)^\s*Name:\s*"([^"]+)"',
                              read_text_raw(bai)[0]))
        vus, inconnus = set(), set()
        for i, ln in enumerate(read_text_raw(eclass)[0].splitlines(), 1):
            m = _BEHAVIOR_RE.match(ln)
            if not m:
                continue
            if connus and m.group(1) not in connus and m.group(1) not in inconnus:
                inconnus.add(m.group(1))
                out.append(("ai_behavior_unknown",
                            str(eclass.relative_to(root)), i, m.group(1)))
            if m.group(1) not in pool and m.group(1) not in vus:
                vus.add(m.group(1))
                out.append(("ai_behavior_pool",
                            str(bai.relative_to(root)), 0,
                            m.group(1)))
    if bai.is_file() and connus:
        dans_pool = False
        for i, ln in enumerate(read_text_raw(bai)[0].splitlines(), 1):
            m = re.match(r"\s*\{\s*Element Name:\s*(\w+)", ln)
            if m:
                dans_pool = m.group(1) == "BehaviorPoolPreload"
                continue
            m = re.match(r'\s*Name:\s*"([^"]+)"', ln)
            if dans_pool and m and m.group(1) not in connus:
                out.append(("ai_behavior_unknown", str(bai.relative_to(root)),
                            i, m.group(1)))
    for path in sorted((root / "Playfields").glob("*/*.yaml")):
        if path.name not in ("playfield_static.yaml", "playfield_dynamic.yaml",
                             "space_dynamic.yaml", "playfield.yaml"):
            continue                  # _old / _debug / backups : non charges
        bloc = None
        for i, ln in enumerate(read_text_raw(path)[0].splitlines(), 1):
            if ln.lstrip().startswith("#"):
                continue
            if bloc is not None:
                if ln.strip() and len(ln) - len(ln.lstrip()) <= bloc:
                    bloc = None
                else:
                    continue          # contenu d'un `Description: |`
            entete = re.match(r"^(\s*)[A-Za-z_]+:\s*[|>]", ln)
            if entete:
                bloc = len(entete.group(1))
                continue
            m = _MISSION_RE.match(ln)
            if m and m.group(1) not in AI_MISSIONS:
                out.append(("ai_mission", str(path.relative_to(root)), i,
                            m.group(1)))
    return out


def scan_poi_group_blueprints(scenario: Path) -> list:
    """[(fichier, ligne, groupe, prefab)] des `BlueprintFileNames` d'un
    `_PoiGroupsConfig.yaml` dont le .epb manque OU dont l'en-tete n'a pas de
    nom interne : le moteur logue « Blueprint with filename 'X' not found!
    Referenced in _PoiGroupsConfig.yaml » et ignore le groupe.

    Vecu 03/12 : `BA_EmptyPlane.epb` existe mais son en-tete `Name` est vide
    (prefab legacy) — le jeu refuse de l'indexer comme blueprint.
    """
    from core.epb_blueprint import read_header

    root = Path(scenario)
    out = []
    for cfg in (root / "Prefabs").glob("_PoiGroupsConfig*.yaml"):
        groupe = None
        for i, ligne in enumerate(read_text_raw(cfg)[0].splitlines(), 1):
            if ligne.lstrip().startswith("#"):
                continue
            m = re.match(r"^\s*-\s*GroupName:\s*(\S+)", ligne)
            if m:
                groupe = m.group(1)
            m = re.search(r"BlueprintFileNames:\s*\[([^\]]*)\]", ligne)
            if not (m and groupe):
                continue
            for jeton in m.group(1).split(","):
                nom = jeton.strip().strip("'\"")
                if not nom:
                    continue
                epb = root / "Prefabs" / (nom + ".epb")
                entete = read_header(epb) if epb.is_file() else None
                if not entete or not entete[0]:
                    out.append((str(cfg.relative_to(root)), i, groupe, nom))
    return out
