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

"""Bilan « avant lancement » : construction du scenario synthetique,
declenchement de chaque famille de checks (doublons Sectors, fichiers
etrangers, playfields absents avec fallback vanille, prefabs manquants)
et construction du dialogue."""

import os
from pathlib import Path

from core.config_hygiene import (scan_base_attack_stability,
                                 scan_loot_references)
from core.launch_check import run_launch_checks

# format reel : sequence INDENTEE sous SolarSystems (yamllite exige
# l'indentation, vecu sur le premier jet du test)
SECTORS_OK = """SolarSystems:
  - Name: Sys1
    Sectors:
      - ['0, 0, 0', Soleil1, Sun, '']
      - ['100, 0, 0', Planete1, Pf1, '']
      - ['200, 0, 0', Lune1, Pf1Moon, '']
"""


def _build_scenario(tmp_path: Path, sectors_text: str = SECTORS_OK) -> Path:
    (tmp_path / "Sectors").mkdir()
    (tmp_path / "Sectors" / "Sectors.yaml").write_text(
        sectors_text, encoding="utf-8")
    for name in ("Pf1", "Pf1Moon"):
        pf = tmp_path / "Playfields" / name
        pf.mkdir(parents=True)
        (pf / "playfield_static.yaml").write_text(
            "PlayfieldType: Temperate\n"
            "- PrefabName: XyFortress, Percent: 0.5\n", encoding="utf-8")
    (tmp_path / "Prefabs").mkdir()
    (tmp_path / "Prefabs" / "XyFortress.epb").write_bytes(b"")
    return tmp_path


def _errors(issues):
    return [i for i in issues if i.severity == "error"]


def test_good_scenario_no_issues(tmp_path):
    root = _build_scenario(tmp_path)
    issues = run_launch_checks(root, "")
    assert _errors(issues) == []


def test_untested_start_is_flagged(tmp_path):
    """Vecu 05/11 (Lava, StarterRandom_Arid_V2) : un depart non valide en jeu
    peut faire planter le client au menu Nouvelle partie. Le bilan l'affiche
    — mais seulement quand le cache du module de departs existe."""
    sectors = SECTORS_NO_WARP.replace(
        "['0, 0, 0', Planete1, Pf1, '', '', '', '']",
        "['0, 0, 0', Planete1, Pf1,'Human:1', '', '', '']")
    scenario = _build_scenario(tmp_path, sectors_text=sectors)
    # sans cache : aucun jugement
    assert not [i for i in run_launch_checks(scenario, "")
                if "non valide" in i.message]
    # le module de departs a ete ouvert (cache cree) et le depart joue
    from core.starters import mark_validated, validated_cache_path
    mark_validated(scenario, [])          # cree le cache, rien dedans
    assert validated_cache_path().is_file()
    issues = run_launch_checks(scenario, "")
    untested = [i for i in issues if "non valide" in i.message]
    assert len(untested) == 1
    assert untested[0].severity == "warning"
    assert "Pf1" in untested[0].message


def test_missing_sectors_yaml(tmp_path):
    issues = run_launch_checks(tmp_path, "")
    assert [i.check for i in _errors(issues)] == ["sectors"]
    assert "introuvable" in _errors(issues)[0].message


SECTORS_NO_WARP = """SolarSystems:
  - Name: Sys1
    Sectors:
      - Coordinates: [0, 0, 0]
        Playfields:
          - ['0,0,0', Soleil1, SunRandom, '']
      - Coordinates: [30, 0, 0]
        Playfields:
          - ['0, 0, 0', Planete1, Pf1, '', '', '', '']
"""


def test_planet_sector_without_warp_target_is_flagged(tmp_path):
    """Reintegration d'orphelins : un secteur de planete sans playfield
    d'arrivee laisse la carte systeme SANS cible de warp — « Selectionner »
    ne fait rien (vecu 22/10). Le bilan doit le dire avant le lancement."""
    root = _build_scenario(tmp_path, SECTORS_NO_WARP)
    sun = root / "Playfields" / "SunRandom"
    sun.mkdir()
    (sun / "playfield_static.yaml").write_text("PlayfieldType: Sun\n",
                                              encoding="utf-8")
    orbit = root / "Playfields" / "Starter_OrbitEasy"
    orbit.mkdir()
    (orbit / "space_dynamic.yaml").write_text("PlayfieldType: Space\n",
                                              encoding="utf-8")
    issues = run_launch_checks(root, "")
    routes = [i for i in issues if "cible de warp" in i.message]
    assert len(routes) == 1
    assert "Planete1" in routes[0].message and "Sys1" in routes[0].message


def test_duplicate_playfield_across_systems(tmp_path):
    # le crash du jeu porte sur le NOM (2e champ), vecu « Duplicate
    # playfield name 'Parthix' » — pas sur le dossier (3e champ)
    sectors = SECTORS_OK + (
        "  - Name: Sys2\n"
        "    Sectors:\n"
        "      - ['0, 0, 0', Lune1, Pf1Moon, '']\n")
    root = _build_scenario(tmp_path, sectors)
    dup = [i for i in _errors(run_launch_checks(root, ""))
           if "plusieurs systemes" in i.message]
    assert len(dup) == 1 and "'Lune1'" in dup[0].message


def test_stray_bak_in_sectors_is_error(tmp_path):
    root = _build_scenario(tmp_path)
    (root / "Sectors" / "Sectors.yaml.bak").write_text("x\n", encoding="utf-8")
    issues = run_launch_checks(root, "")
    stray = [i for i in issues if i.check == "sectors" and ".bak" in i.path]
    assert len(stray) == 1 and stray[0].severity == "error"


def test_missing_playfield_folder_with_vanilla_fallback(tmp_path):
    # Pf2 reference mais absent du scenario -> erreur...
    sectors = SECTORS_OK + (
        "      - ['300, 0, 0', Planete2, Pf2, '']\n")
    root = _build_scenario(tmp_path, sectors)
    errs = [i for i in _errors(run_launch_checks(root, ""))
            if i.check == "playfields"]
    assert len(errs) == 1 and "Pf2" in errs[0].message
    # ...mais passe si la vanille fournit le template (scenario a generateur)
    vanilla = tmp_path / "vanilla"
    (vanilla / "Playfields" / "Pf2").mkdir(parents=True)
    issues = run_launch_checks(root, str(vanilla))
    assert [i for i in _errors(issues) if i.check == "playfields"] == []


def test_missing_prefab(tmp_path):
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1"
    (pf / "playfield_static.yaml").write_text(
        "PlayfieldType: Temperate\n"
        "- PrefabName: GhostBase, Percent: 0.5\n", encoding="utf-8")
    errs = [i for i in _errors(run_launch_checks(root, ""))
            if i.check == "prefabs"]
    assert len(errs) == 1
    assert "GhostBase" in errs[0].message and errs[0].line == 2
    # resolu par la vanille
    vanilla = tmp_path / "vanilla"
    (vanilla / "Prefabs").mkdir(parents=True)
    (vanilla / "Prefabs" / "GhostBase.epb").write_bytes(b"")
    assert [i for i in _errors(run_launch_checks(root, str(vanilla)))
            if i.check == "prefabs"] == []


def _write_epb(path, name: str = "", groups: str = "") -> None:
    """En-tete .epb minimal (magic, version 31, proprietes 7=Name et
    21=Groupes) : suffisant pour `read_header`, sans donnees de blocs."""
    import struct
    props = b""
    for key, value in ((7, name), (21, groups)):
        props += (struct.pack("<i", key) + b"\x00\x00\x00" + b"\x00"
                  + struct.pack("<B", len(value)) + value.encode())
    data = (struct.pack("<I", 2022986309) + struct.pack("<I", 31) + b"\x02"
            + struct.pack("<iii", 1, 1, 1) + struct.pack("<HH", 1, 2)
            + props + struct.pack("<H", 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_prefab_check_reads_prefab_syntax_and_ignores_comments(tmp_path):
    # la copie de travail reference par `Prefab:` (pas `PrefabName:`) et les
    # entrees commentees decrivent ce qui est DESACTIVE (YAML-009)
    root = _build_scenario(tmp_path)
    _write_epb(root / "Prefabs" / "FileStem.epb", name="InternalName",
               groups="Alpha")
    pf = root / "Playfields" / "Pf1"
    (pf / "playfield_static.yaml").write_text(
        "Playfields:\n"
        "- Prefab: InternalName\n"          # nom interne de l'en-tete
        "- PrefabName: FileStem\n"          # nom de fichier
        "- Prefab: GhostBase\n"             # fantome : erreur
        "- Prefab: # Desactive\n", encoding="utf-8")
    errs = [i for i in run_launch_checks(root, "") if i.check == "prefabs"]
    # le .epb factice est illisible pour le mapping -> 1 warning supplementaire
    assert len(errs) == 2
    assert "GhostBase" in errs[0].message and errs[0].line == 4
    assert "illisibles" in errs[1].message


def test_poi_groups_are_read_from_prefab_headers(tmp_path):
    # bplib export exige une partie en cours ; les groupes sont dans l'en-tete
    root = _build_scenario(tmp_path)
    _write_epb(root / "Prefabs" / "Base.epb", name="Base", groups="Alpha,Beta")
    pf = root / "Playfields" / "Pf1"
    (pf / "playfield_static.yaml").write_text(
        "Random:\n"
        "- GroupName: Beta\n"               # declare par l'en-tete
        "- GroupName: GhostGrp\n"           # introuvable -> avertissement
        "- GroupName: # Desactive\n", encoding="utf-8")
    issues = [i for i in run_launch_checks(root, "")
              if i.check == "poi_groups"]
    assert len(issues) == 1
    assert "GhostGrp" in issues[0].message
    assert issues[0].severity == "warning"
    assert "1 playfield" in issues[0].message


def test_poi_group_declared_by_poi_groups_config(tmp_path):
    root = _build_scenario(tmp_path)
    (root / "Prefabs").mkdir(parents=True, exist_ok=True)
    (root / "Prefabs" / "_PoiGroupsConfig.yaml").write_text(
        "---\n  PoiGroups:\n    - GroupName: UnionGroup\n"
        "      Filters:\n          BlueprintFileNames: [ Base ]\n",
        encoding="utf-8")
    (root / "Playfields" / "Pf1" / "playfield_static.yaml").write_text(
        "- GroupName: UnionGroup\n", encoding="utf-8")
    assert [i for i in run_launch_checks(root, "")
            if i.check == "poi_groups"] == []


def test_poi_group_may_name_a_local_setup_block(tmp_path):
    # vecu 22/10 : `DroneBaseSetup:` en tete de playfield_static, puis
    # `Random:` -> `GroupName: DroneBaseSetup` : ce n'est pas un groupe de
    # prefab, l'alerte serait un faux positif
    from core.launch_check import _index_setups
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1"
    (pf / "playfield_static.yaml").write_text(
        "POIs:\n"
        "  Random:\n"
        "    - GroupName: DroneBaseSetup\n"
        "DroneBaseSetup:\n"
        "  Random:\n"
        "    - GroupName: DroneBaseSetup\n"
        "      Difficulty: 6\n", encoding="utf-8")
    assert "dronebasesetup" in _index_setups(pf.parent)
    assert [i for i in run_launch_checks(root, "")
            if i.check == "poi_groups"] == []


def test_poi_group_may_name_a_local_setup_variant(tmp_path):
    # vecu 05/11 (RE2-FR) : le bloc `DroneBaseSetup:` declare ses VARIANTES
    # (`- GroupName: DroneBaseSetupXen`) et les POI les appellent par ce nom
    # (`DroneBaseSetup: DroneBaseSetupXen`) : setup local, pas un groupe de
    # prefab -> aucune alerte
    from core.launch_check import _index_setups
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1"
    (pf / "playfield_static.yaml").write_text(
        "POIs:\n"
        "  Random:\n"
        "    - GroupName: DroneBaseSetupXen\n"
        "      DroneBaseSetup: DroneBaseSetupXen\n"
        "DroneBaseSetup:\n"
        "  Random:\n"
        "    - GroupName: DroneBaseSetupXen\n"
        "      Difficulty: 6\n", encoding="utf-8")
    assert "dronebasesetupxen" in _index_setups(pf.parent)
    assert [i for i in run_launch_checks(root, "")
            if i.check == "poi_groups"] == []


def test_egroup_references(tmp_path):
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "EGroupsConfig.ecf").write_text(
        "{ EGroup Name: ZiraxPatrol\n}\n", encoding="utf-8")
    pf = root / "Playfields" / "Pf1"
    (pf / "playfield_static.yaml").write_text(
        "PlayfieldType: Temperate\n"
        "  Entities:\n"
        "    - Names: [ZiraxPatrol, GhostGroup]\n"
        "      Amount: 10\n", encoding="utf-8")
    errs = [i for i in _errors(run_launch_checks(root, ""))
            if i.check == "egroups"]
    assert len(errs) == 1 and "GhostGroup" in errs[0].message
    # Names: hors contexte Entities = ignore (reference predates le check)
    (pf / "playfield_static.yaml").write_text(
        "PlayfieldType: Temperate\n"
        "  Names: [GhostGroup]\n", encoding="utf-8")
    assert [i for i in _errors(run_launch_checks(root, ""))
            if i.check == "egroups"] == []


def test_galaxy_index_duplicates_and_gaps(tmp_path):
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "GalaxyConfig.ecf").write_text(
        "{ GalaxyConfig Name: X, StarClass: A\n"
        "}\n"
        "{ Child StarRegion_1\n"
        "}\n"
        "{ Child StarRegion_3\n"
        "}\n"
        "{ Child Territory_2\n"
        "}\n"
        "{ Child Territory_2\n"
        "}\n", encoding="utf-8")
    errs = [i for i in _errors(run_launch_checks(root, ""))
            if i.check == "galaxy"]
    # 1 trou StarRegion_2 + doublon Territory_2 + trou Territory_1
    assert len(errs) == 3
    assert any("DOUBLON" in e.message and "Territory_2" in e.message
               for e in errs)
    assert any("discontinue" in e.message and "StarRegion" in e.message
               for e in errs)
    # pas de blocs indexes = pas de check (scenarios a generateur)
    (conf / "GalaxyConfig.ecf").write_text(
        "{ GalaxyConfig Name: X, StarClass: A\n}\n", encoding="utf-8")
    assert [i for i in _errors(run_launch_checks(root, ""))
            if i.check == "galaxy"] == []


def test_bin_caches_orphan_and_stale(tmp_path):
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1"
    stale_bin = pf / "playfield_static.yaml.bin"
    stale_bin.write_bytes(b"x")
    os.utime(stale_bin, (10**9, 10**9))          # tres vieux
    yaml_f = pf / "playfield_static.yaml"
    # .bin ANCIEN devant yaml recent : le jeu recompilera = pas un signal
    assert not [i for i in run_launch_checks(root, "") if i.check == "caches"]
    # meme date = signature de la copie mtime conserve (vecu 05/10)
    st = yaml_f.stat()
    os.utime(stale_bin, (st.st_atime, st.st_mtime))
    caches = [i for i in run_launch_checks(root, "") if i.check == "caches"]
    assert len(caches) == 1 and "mtime" in caches[0].message
    # orphelin
    (pf / "playfield_dynamic.yaml.bin").write_bytes(b"x")
    caches = [i for i in run_launch_checks(root, "") if i.check == "caches"]
    assert any("orphelin" in i.message for i in caches)


def test_value_shapes(tmp_path):
    # dictionnaire vanille : une valeur dont la FAMILLE contredit tout ce
    # que la vanille observe sort en warning ; quotée = tolérée (le jeu
    # strip et parse), booleen dans une prop-chaine = toléré
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    vanilla = tmp_path / "vanilla" / "Content" / "Configuration"
    vanilla.mkdir(parents=True)
    (vanilla / "BlocksConfig.ecf").write_text(
        "{ Block Id: 400, Name: RefB\n"
        "  Health: 100\n"
        "  ShowUser: Yes\n"
        "}\n", encoding="utf-8")
    (conf / "BlocksConfig.ecf").write_text(
        "{ Block Id: 401, Name: TestB\n"
        "  Health: abc\n"            # typo : non-numerique ou vanilla=num
        "  Mass: 42\n"               # sain
        "  ShowUser: true\n"          # booleen sur prop-chaine : tolere
        '  Count: "1,2"\n'           # quoté : toléré
        "}\n", encoding="utf-8")
    # vanilla_content = le dossier CONTENT (contrat de get_vanilla_content_path)
    issues = [i for i in run_launch_checks(root, str(tmp_path / "vanilla" / "Content"))
              if i.check == "values"]
    assert len(issues) == 1
    assert "Health" in issues[0].message and "abc" in issues[0].message
    assert issues[0].severity == "warning"


def test_dedi_boot_helpers(tmp_path):
    # yaml jetable : ports hors gamme, sauvegarde jetable, scenario cible
    from core.dedi_boot_check import (_parse_log_issues, build_test_yaml)
    yaml_text = build_test_yaml("RE2-RPG")
    assert "33000" in yaml_text and "_TestChargementEditeur" in yaml_text
    assert "CustomScenario: RE2-RPG" in yaml_text
    # parsing du log : erreurs dedupliquees, lignes saines ignorees
    log = ("11-19:30:31 -ERR- Blueprint group 'FarrSpaceDef' not found or empty!\n"
           "11-19:30:40 -LOG- Server started listening on port 33000\n"
           "11-19:30:41 -EXC- did not find expected key\n"
           "11-19:30:31 -ERR- Blueprint group 'FarrSpaceDef' not found or empty!\n")
    issues = _parse_log_issues(log)
    assert len(issues) == 2
    assert any("FarrSpaceDef" in i for i in issues)
    assert any("did not find expected key" in i for i in issues)


def test_dedi_running_garde_fou_survit_aux_accents_systeme(monkeypatch):
    """tasklist parle la page de code du systeme : sur un Windows FR en
    utf-8 strict, le thread de lecture echouait, stdout revenait a None et
    is_dedi_running() repondait TOUJOURS False — le garde-fou « un dedi
    tourne deja » etait inoperant (vecu 28/11)."""
    import subprocess
    import sys
    from core import dedi_boot_check as mod

    vrai_run = subprocess.run

    def run_comme_tasklist(cmd, **kw):
        if cmd[0] == "tasklist":
            cmd = [sys.executable, "-c",
                   "import sys; sys.stdout.buffer.write("
                   "b'Information\\xff EmpyrionDedicated.exe\\n')"]
        return vrai_run(cmd, **kw)

    monkeypatch.setattr(mod.subprocess, "run", run_comme_tasklist)
    assert mod.is_dedi_running() is True


def test_dedi_boot_helper_checks_the_loaded_scenario(tmp_path):
    # vecu 22/10 : scenario introuvable -> le jeu GENERe un Sectors.yaml par
    # defaut (43 playfields), demarre, et le bilan disait « pret »
    from core.dedi_boot_check import DediBootResult, check_loaded_scenario
    expected = tmp_path / "Content" / "Scenarios" / "RE2 ATL"
    root = expected.parent.as_posix()
    copied = (f"22-07:36:47 -LOG- Copying Sectors.yaml from {root}/RE2 ATL"
              "/Sectors to C:\\Jeu\\Saves\\Games\\x\\Sectors")
    ok = DediBootResult(ready=True, playfields=928)
    check_loaded_scenario(ok, copied, expected)
    assert ok.ready is True and ok.issues == []

    generated = DediBootResult(ready=True, playfields=43)
    check_loaded_scenario(
        generated,
        f"22-07:36:47 -LOG- Generating Sectors.yaml in {root}"
        "/__Inexistant__/Sectors\n"
        "22-07:36:48 -LOG- Loaded sector file x with 43 playfields", expected)
    assert generated.ready is False
    assert any("GENere" in i for i in generated.issues)

    other = DediBootResult(ready=True, playfields=928)
    check_loaded_scenario(
        other, f"Copying Sectors.yaml from {root}/RE2-RPG/Sectors", expected)
    assert other.ready is False and any("!=" in i for i in other.issues)


def test_dedi_boot_refuses_a_missing_scenario(tmp_path, monkeypatch):
    from core import dedi_boot_check as mod
    game = tmp_path / "Jeu"
    (game / "DedicatedServer").mkdir(parents=True)
    (game / "DedicatedServer" / "EmpyrionDedicated.exe").write_text(
        "", encoding="utf-8")
    launched = []
    monkeypatch.setattr(mod.subprocess, "Popen",
                        lambda *a, **k: launched.append(a))
    result = mod.run_dedi_boot_check(game, "RE2 ATL")
    assert result.ready is False
    assert launched == []
    assert any("scenario introuvable" in i for i in result.issues)


def test_temp_scenario_install_copies_and_is_replaceable(tmp_path):
    # le moteur ne charge que Content/Scenarios : la copie de travail y est
    # installee le temps du boot, marquee pour ne jamais ecraser un vrai
    # scenario homonyme
    from core import dedi_boot_check as mod
    game = tmp_path / "Jeu"
    source = tmp_path / "travail"
    (source / "Sectors").mkdir(parents=True)
    (source / "Sectors" / "Sectors.yaml").write_text("SolarSystems:\n",
                                                     encoding="utf-8")
    dest, problem = mod.install_temp_scenario(game, source)
    assert problem == "" and dest is not None
    assert (dest / "Sectors" / "Sectors.yaml").is_file()
    assert (dest / mod._MARKER).is_file()

    # relance : le dossier marque est remplace, pas empile
    dest2, problem = mod.install_temp_scenario(game, source)
    assert problem == "" and dest2 == dest
    assert (dest2 / mod._MARKER).is_file()


def test_temp_scenario_install_refuses_a_foreign_folder(tmp_path):
    from core import dedi_boot_check as mod
    game = tmp_path / "Jeu"
    foreign = mod.scenario_root(game, mod.TEMP_SCENARIO)
    foreign.mkdir(parents=True)
    (foreign / "Sectors").mkdir()
    (foreign / "Sectors" / "Sectors.yaml").write_text("x: 1\n",
                                                      encoding="utf-8")
    dest, problem = mod.install_temp_scenario(game, tmp_path / "travail")
    assert dest is None
    assert "non cree par" in problem
    assert (foreign / "Sectors" / "Sectors.yaml").is_file()   # rien efface


def test_dedi_boot_on_working_copy_installs_then_cleans(tmp_path,
                                                        monkeypatch):
    # chemin complet sans jeu reel : Popen simule, le log simule atteste le
    # scenario jetable, et la copie installee doit avoir disparu a la fin
    from core import dedi_boot_check as mod
    game = tmp_path / "Jeu"
    (game / "DedicatedServer").mkdir(parents=True)
    (game / "DedicatedServer" / "EmpyrionDedicated.exe").write_text(
        "", encoding="utf-8")
    source = tmp_path / "travail"
    source.mkdir()
    (source / "Sectors").mkdir()
    (source / "Sectors" / "Sectors.yaml").write_text("SolarSystems:\n",
                                                     encoding="utf-8")

    class FakeProc:
        pid = 4242
        def poll(self):
            return None

    source_log = mod.scenario_root(game, mod.TEMP_SCENARIO)

    def fake_popen(args, **kwargs):
        log = Path(args[args.index("-logFile") + 1])
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(
            f"Copying Sectors.yaml from {source_log.as_posix()}/Sectors to "
            "C:/Saves/x\nLoaded sector file x with 128 playfields\n"
            "Server started listening on port 33000\n", encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(mod.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(mod, "_kill_tree", lambda pid: None)
    result = mod.run_dedi_boot_check(game, "", timeout_s=5.0,
                                     source_root=source)
    assert result.ready is True
    assert result.playfields == 128
    assert result.issues == []
    assert not source_log.exists()          # copie jetable supprimee


def test_dialog_export_csv(qapp, tmp_path, monkeypatch):
    # le bouton export ecrit l'arbre complet en CSV point-virgule BOM
    from core.launch_check import LaunchIssue
    from gui.launch_check_dialog import LaunchCheckDialog
    dlg = LaunchCheckDialog(None, working_root=str(tmp_path))
    assert dlg.btn_export.isEnabled() is False          # rien a exporter
    dlg._on_done([LaunchIssue("sectors", "Sectors/x.bak", 0, "error",
                              "fichier etranger")], [], 5, True)
    assert dlg.btn_export.isEnabled() is True
    out = tmp_path / "bilan.csv"
    monkeypatch.setattr(
        "gui.launch_check_dialog.QFileDialog.getSaveFileName",
        staticmethod(lambda *a, **k: (str(out), "")))
    dlg._export_csv()
    assert out.is_file()
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")               # BOM Excel
    lines = raw.decode("utf-8-sig").strip().splitlines()
    assert len(lines) == 2                              # entete + 1 ligne
    assert "Fichier" in lines[0] and "x.bak" in lines[1]


def test_dialog_construction(qapp, tmp_path):
    from gui.launch_check_dialog import LaunchCheckDialog
    dlg = LaunchCheckDialog(None, working_root=str(tmp_path))
    assert dlg.tree.columnCount() == 5      # + colonne Correction (fix)
    assert dlg.btn_run.isEnabled()


def test_dialog_results_slot(qapp, tmp_path):
    from core.launch_check import LaunchIssue
    from core.yaml_game_check import YamlFinding
    from gui.launch_check_dialog import LaunchCheckDialog
    dlg = LaunchCheckDialog(None, working_root=str(tmp_path))
    dlg._on_done([LaunchIssue("conflict", "Content/Configuration/FactionWarfare.ecf",
                              42, "error", "unites en double",
                              "core/conflict_warfare.py : pass_space_defense")],
                 [YamlFinding("Playfields/X/playfield_static.yaml", 3, 12,
                              "boom")], 42, True)
    assert dlg.tree.topLevelItemCount() == 2
    assert dlg.tree.topLevelItem(0).text(1) == "Bloquant"
    assert dlg.tree.topLevelItem(0).text(4) == \
        "core/conflict_warfare.py : pass_space_defense"
    assert str(42) in dlg.status_label.text()
    assert dlg.btn_run.isEnabled()
    # moteur saute : mention ajoutee, arbre conserve
    dlg._on_done([], [], 0, False)
    assert "Outils" in dlg.status_label.text() or "Tools" in dlg.status_label.text()
    dlg._on_fail(RuntimeError("x"))
    assert dlg.btn_run.isEnabled()


def test_dialog_connected_run(qapp, tmp_path, monkeypatch):
    # chemin CONNECTE (regle 09/10) : _run reel + thread + signal — le slot
    # direct planquait silencieusement (tuple vs arguments, vecu 11/10 au
    # premier smoke) ; on monkeypatche les moteur et checks pour la vitesse
    import core.yaml_game_check as mod_ygc
    import gui.launch_check_dialog as mod_dlg
    from core.launch_check import LaunchIssue

    root = _build_scenario(tmp_path)
    # run_launch_checks est importe EN TETE du module dialogue ; les deux
    # autres en fonction-level dans le worker (module source)
    monkeypatch.setattr(mod_dlg, "run_launch_checks",
                        lambda r, v: [LaunchIssue("sectors", "a.bak", 0,
                                                  "error", "etranger")])
    # balayage par planete : importe en tete lui aussi ; le vrai parcourrait
    # les prefabs du scenario de test
    monkeypatch.setattr(mod_dlg, "sweep_playfields", lambda r: [])
    monkeypatch.setattr(mod_ygc, "ensure_checker", lambda: Path("fake.exe"))
    monkeypatch.setattr(mod_ygc, "run_yaml_check",
                        lambda c, dirs, mode="yaml": ([], 7))

    dlg = mod_dlg.LaunchCheckDialog(None, working_root=str(root))
    dlg.chk_production.setChecked(False)
    # le boot dedie est coche par defaut (voulu a l'usage) : un test ne doit
    # jamais lancer un serveur
    dlg.chk_dedi.setChecked(False)
    dlg._run()
    deadline = __import__("time").time() + 30
    while dlg._running and __import__("time").time() < deadline:
        qapp.processEvents()
        __import__("time").sleep(0.02)
    assert not dlg._running
    assert dlg.tree.topLevelItemCount() == 1
    assert dlg.tree.topLevelItem(0).text(0) == "a.bak"
    # 7 fichiers x 2 modes moteur (yaml + ecf)
    assert "14" in dlg.status_label.text()
    assert dlg.btn_run.isEnabled()


def test_numeric_without_type_on_ref_block(tmp_path):
    """Vecu 18/10 : lignes numeriques nues sur des blocs Ref (5 ThrusterForce
    + 2 HitPoints materialisees par l'equilibrage) — lues en string par le
    jeu ('Error converting property'), propulseurs sans poussee, et
    INVISIBLES au boot dedie qui n'instancie pas le monde. Le bilan les
    signale ; blocs avec TemplateRoot ou sans Ref (la vanille ecrit elle-meme
    'Range: 200' nu) non signales."""
    from core.launch_check import _check_numeric_types
    cdir = tmp_path / "Content" / "Configuration"
    cdir.mkdir(parents=True)
    (cdir / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 455, Name: Thr, Ref: ThrBase\n"
        "  HitPoints: 4050\n"
        "}\n"
        "{ Block Id: 1, Name: Tpl\n"
        "  TemplateRoot: TBase\n"
        "  HitPoints: 100\n"
        "}\n"
        "{ Block Id: 2, Name: SansRef\n"
        "  HitPoints: 100\n"
        "}\n"
        "{ Block Id: 3, Name: Typed\n"
        "  HitPoints: 200, type: int, display: true\n"
        "}\n", encoding="utf-8")
    issues = _check_numeric_types(tmp_path)
    assert len(issues) == 1
    assert issues[0].check == "types"
    assert issues[0].severity == "warning"
    assert "HitPoints" in issues[0].message


# ---------------------------------------------------------------------------
# ondes de spawn (core/spawn_waves.py branche dans run_launch_checks) :
# patrouilles actives sans base -> warning W310 ; geantes gazeuses [0,0]
# volontaires et zones de taux a liste mixte -> JAMAIS alertees
# ---------------------------------------------------------------------------

ACTIVE_PATROL = """PlayfieldType: Temperate

DroneSpawning:
    Random:
        - DronesMinMax: [ 2, 3 ]
          CenterX: 100
"""


def test_launch_check_spawn_patrol_without_base(tmp_path):
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "EdenHive"
    pf.mkdir()
    (pf / "playfield_static.yaml").write_text(ACTIVE_PATROL,
                                              encoding="utf-8")
    issues = run_launch_checks(root, "")
    spawn = [i for i in issues if i.check == "spawn"]
    assert len(spawn) == 1
    assert spawn[0].severity == "warning"
    assert "[W310]" in spawn[0].message
    assert spawn[0].path == "Playfields/EdenHive/playfield_static.yaml"


def test_launch_check_spawn_clean_playfields(tmp_path):
    root = _build_scenario(tmp_path)
    assert [i for i in run_launch_checks(root, "") if i.check == "spawn"] == []


def _write_blocks_config(path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_ref_must_target_an_earlier_block(tmp_path):
    # le chargeur ECF resout les Ref au fil du fichier : cible APRES = fatal
    # client (vecu 27/10 : 352 NRE) ; l'ordre vanille place la cible avant
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    _write_blocks_config(conf / "BlocksConfig.ecf", (
        "{ Block Name: B\n"
        "  Ref: A\n"
        "}\n"
        "\n"
        "{ Block Name: A\n"
        "  Mass: 1, type: float\n"
        "}\n"))
    issues = [i for i in run_launch_checks(root, "") if i.check == "engine"
              and "Ref:" in i.message]
    assert len(issues) == 1 and "APRÈS" in issues[0].message

    # ordre correct : plus aucune alerte Ref
    _write_blocks_config(conf / "BlocksConfig.ecf", (
        "{ Block Name: A\n"
        "  Mass: 1, type: float\n"
        "}\n"
        "\n"
        "{ Block Name: B\n"
        "  Ref: A\n"
        "}\n"))
    issues = [i for i in run_launch_checks(root, "") if i.check == "engine"
              and "Ref:" in i.message]
    assert issues == []


def test_ref_target_must_exist(tmp_path):
    root = _build_scenario(tmp_path)
    _write_blocks_config(root / "Content" / "Configuration" / "BlocksConfig.ecf",
                         "{ Block Name: B\n  Ref: GhostBlock\n}\n")
    issues = [i for i in run_launch_checks(root, "")
              if i.severity == "error" and "GhostBlock" in i.message]
    # _check_blocks (bloc ignore) + _check_ref_order (cible manquante)
    assert len(issues) == 2
    assert all("GhostBlock" in i.message for i in issues)


def test_idmapping_flags_blocks_missing_from_config(tmp_path):
    from test_epb_blueprint import build_epb
    root = _build_scenario(tmp_path)
    _write_blocks_config(
        root / "Content" / "Configuration" / "BlocksConfig.ecf",
        "{ Block Name: BlockConnu\n  Mass: 1, type: float\n}\n")
    build_epb(root / "Prefabs" / "T.epb",
              mapping={1: "BlockConnu", 2: "BlockAbsent"})
    issues = [i for i in run_launch_checks(root, "")
              if i.check == "prefabs" and "BlockAbsent" in i.message]
    assert len(issues) == 1
    assert "1 prefab(s)" in issues[0].message
    assert "BlockConnu" not in issues[0].message


def test_idmapping_flags_library_blueprint_missing_vanilla_block(tmp_path):
    from test_epb_blueprint import build_epb
    root = _build_scenario(tmp_path)
    _write_blocks_config(
        root / "Content" / "Configuration" / "BlocksConfig.ecf",
        "{ Block Name: BlockConnu\n  Mass: 1, type: float\n}\n")
    steam = tmp_path / "steamapps"
    content = steam / "common" / "Game" / "Content"
    vconf = content / "Configuration"
    vconf.mkdir(parents=True)
    (vconf / "BlocksConfig.ecf").write_text(
        "{ Block Name: BlockVanille\n  Mass: 1, type: float\n}\n",
        encoding="utf-8")
    (content / "Prefabs").mkdir()
    bp = steam / "common" / "Game" / "Saves" / "Blueprints" / "BP"
    bp.mkdir(parents=True)
    build_epb(bp / "BP.epb",
              mapping={1: "BlockVanille", 2: "BlockAutreMod"})
    issues = [i for i in run_launch_checks(root, str(content))
              if "bibliotheque" in i.path]
    assert len(issues) == 1
    assert "BlockVanille" in issues[0].message
    assert "BlockAutreMod" not in issues[0].message


def test_block_groups_duplicates_and_unknown(tmp_path):
    root = _build_scenario(tmp_path)
    _write_blocks_config(
        root / "Content" / "Configuration" / "BlocksConfig.ecf",
        "{ Block Name: BlockA\n  Mass: 1, type: float\n}\n"
        "\n"
        "{ Block Name: BlockB\n  Mass: 1, type: float\n}\n")
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "BlockGroupsConfig.ecf").write_text(
        ' { BlockGroup Name: G1\n'
        '   MaxCount: 4\n'
        '   Blocks: "BlockA,BlockB"\n'
        ' }\n'
        '\n'
        ' { BlockGroup Name: G2\n'
        '   MaxCount: 2\n'
        '   Blocks: "BlockB,BlockGhost"\n'
        ' }\n', encoding="utf-8")
    issues = [i for i in run_launch_checks(root, "")
              if i.check == "blockgroups"]
    dup = [i for i in issues if "deja dans" in i.message]
    unk = [i for i in issues if "introuvable" in i.message]
    assert len(dup) == 1 and "'G1'" in dup[0].message and "'G2'" in dup[0].message
    assert len(unk) == 1 and "BlockGhost" in unk[0].message


def test_compound_without_subdesc_is_flagged(tmp_path):
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1"
    body = (
        "POIs:\n"
        "    - Name: [ SomePOI ]\n"
        "      Position:\n"
        "         PosXZMinMax: [750, 2500]\n"
        "      Compound:\n"
        "        CountMinMax: [1, 1]\n"
        "        Name: [CompoundX, CompoundX]\n"
        "        DistanceMinMax: [100, 150]\n")
    (pf / "space_dynamic.yaml").write_text(body, encoding="utf-8")
    issues = [i for i in run_launch_checks(root, "")
              if "Compound POI 'CompoundX'" in i.message]
    # le jeu logue par OCCURRENCE : la liste cite CompoundX deux fois
    assert len(issues) == 2

    # sous-descripteur declare : plus aucune alerte
    body += (
        "\n    - Type: BA_Alien\n"
        "      Name: [CompoundX]\n"
        "      IsCompoundSubDesc: True\n")
    (pf / "space_dynamic.yaml").write_text(body, encoding="utf-8")
    issues = [i for i in run_launch_checks(root, "")
              if "Compound POI 'CompoundX'" in i.message]
    assert issues == []


def test_compound_subdesc_after_properties_is_recognised(tmp_path):
    """Le sous-descripteur porte souvent un bloc `Properties:` (musique,
    RegenAfter) : une propriete imbriquee `- Key:` ne doit pas couper
    l'entree avant `IsCompoundSubDesc` (faux positif du 02/12 sur
    NitrogenIce_Orbit, BAOGhyst signale 4 fois alors qu'il est declare)."""
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1"
    body = (
        "POIs:\n"
        "    - Name: [ SomePOI ]\n"
        "      Compound:\n"
        "        Name: [CompoundY]\n"
        "\n"
        "    - Type: BA_Alien\n"
        "      GroupName: CompoundY\n"
        "      Name: [CompoundY]\n"
        "      Properties:\n"
        "        - Key: Music\n"
        "          Value: Lava\n"
        "      IsCompoundSubDesc: True\n")
    (pf / "space_dynamic.yaml").write_text(body, encoding="utf-8")
    issues = [i for i in run_launch_checks(root, "")
              if "Compound POI 'CompoundY'" in i.message]
    assert issues == []


def test_poi_group_comes_from_blueprint_group_name(tmp_path, monkeypatch):
    """Decouverte du 03/11, verifiee contre le chargement reel du jeu :
    GroupName = propriete 7, Tags = 21. `read_header` renvoie le GroupName en premier :
    il doit alimenter le pool de GROUPES, sinon tous les GroupName reels des
    playfields sont declares « inconnus » (842 faux positifs sur RE2 Beta
    avant correctif)."""
    from core import epb_blueprint
    from core.launch_check import _index_prefabs

    prefabs = tmp_path / "Prefabs"
    prefabs.mkdir()
    (prefabs / "BA_MonPrefab.epb").write_bytes(b"x")
    monkeypatch.setattr(epb_blueprint, "read_header",
                        lambda p: ("MonGroupePOI", "Tag1,Tag2"))

    playfields = tmp_path / "Playfields" / "Planete"
    playfields.mkdir(parents=True)
    (playfields / "playfield_static.yaml").write_text(
        "POIs:\n    Random:\n        - GroupName: MonGroupePOI\n", encoding="utf-8")

    names, groups = _index_prefabs(prefabs)
    assert "mongroupepoi" in groups          # GroupName (prop 7)
    assert "tag1" in groups and "tag2" in groups   # Tags (prop 21)

    from core.launch_check import _check_prefabs
    issues = [i for i in _check_prefabs(tmp_path / "Playfields", names, groups, "")
              if i.check == "poi_groups"]
    assert issues == []


def test_trash_requires_confirmation_and_deletes_with_it(qapp, tmp_path,
                                                         monkeypatch):
    """La corbeille du bilan : refus = rien ne bouge ; accord = .epb et
    .decals partent, la ligne disparait de l'arbre."""
    import gui.launch_check_dialog as mod_dlg
    from PyQt6.QtCore import Qt
    from core.prefab_usage import UsageReport

    prefabs = tmp_path / "Prefabs"
    prefabs.mkdir()
    epb = prefabs / "Orphan.epb"
    epb.write_bytes(b"x" * 1024)
    (prefabs / "Orphan.decals").write_text("d", encoding="utf-8")
    monkeypatch.setattr("core.fsutil.central_backup",
                        lambda p, kind="prefabs": tmp_path / "b.bak")

    dlg = mod_dlg.LaunchCheckDialog(None, working_root=str(tmp_path))
    dlg._on_unused_done(UsageReport(used=1, scanned=2, unused=[(epb, 1024)]))
    item = dlg.tree.topLevelItem(0)
    assert item.checkState(0) == Qt.CheckState.Unchecked   # jamais pre-coche
    item.setCheckState(0, Qt.CheckState.Checked)

    monkeypatch.setattr(mod_dlg, "ask_yes_no", lambda *a, **k: False)
    dlg._trash_checked()
    assert epb.exists()                                    # refus respecte

    monkeypatch.setattr(mod_dlg, "ask_yes_no", lambda *a, **k: True)
    dlg._trash_checked()
    assert not epb.exists()
    assert not (prefabs / "Orphan.decals").exists()
    assert dlg.tree.topLevelItemCount() == 0


CONFLICT_FACTIONS = """{ Faction Id: 2, Name: "Zirax"
  Reputation: true
  ForceAttack: "Pirates"
}
{ Faction Id: 4, Name: "Pirates"
  Unfriendly: true
  ForceAttack: "Zirax"
}
"""

CONFLICT_WARFARE = """{ Element Name: GlobalSettings
  EnableSpaceDefense: True
}
{ Element Name: FactionSettings
  Faction: Zirax
  ScenarioGroup: Zirax
  SDScenarioGroup: ZiraxSpaceDefense
  SDProbabilityMin: 0.3
  SDProbabilityMax: 0.6
"""
CONFLICT_WARFARE += """  SDPriceMin: 30
  SDPriceMax: 60
}
""" + "".join(
    "{ Element Name: Unit\n  Faction: " + f + "\n"
    "  ClassName: Eden_SpaceDroneBanditT1\n"
    "  Category: BaseDefenseOrbitVessel\n"
    "  CommandPointsLvl1: 15\n}\n" for f in ("Zirax", "Farr"))

CONFLICT_SPACE = """PlayfieldType: Space
POIs:
    - Type: BA_Alien
      GroupName: R2TraderSpaceTrade
      Faction: Trader
      SpaceDefenseOverrideDefaults: True
      SpaceDefenseProbability: 0
DroneBaseSetup:
      - FreeDrones:
          - Name: [Eden_SpaceDroneBanditT1]
            Faction: Zirax
            Count: [1, 2]
            Properties:
              - Key: AIManPatrolFactions
                Value: "Pirates"
            # conflict:auto
"""


def _build_conflict_scenario(tmp_path: Path) -> Path:
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Factions.ecf").write_text(CONFLICT_FACTIONS, encoding="utf-8")
    (conf / "FactionWarfare.ecf").write_text(CONFLICT_WARFARE, encoding="utf-8")
    pf = root / "Playfields" / "EdenSpaceA"
    pf.mkdir(parents=True)
    (pf / "space_dynamic.yaml").write_text(CONFLICT_SPACE, encoding="utf-8")
    # marqueur du regime de conflit (la regle « aucune ressource » ne vaut
    # qu'apres pass_mine_pois — cf. fausse erreur vanille du 03/12)
    (root / "Prefabs" / "ConflictStarterMine.epb").write_bytes(b"")
    return root


def test_conflict_duplicate_units_is_error_with_fix(tmp_path):
    """L'alerte de collision d'unites est une ERREUR et nomme le module qui
    la corrige (bilan « avant lancement », vecu 10/11)."""
    from core.launch_check import _check_conflict
    issues = _check_conflict(_build_conflict_scenario(tmp_path))
    errors = [i for i in issues if i.severity == "error"]
    assert len(errors) == 1, [i.message for i in issues]
    assert errors[0].check == "conflict"
    assert "BaseDefenseOrbitVesselEden_SpaceDroneBanditT1" in errors[0].message
    assert errors[0].fix == "core/conflict_warfare.py : pass_space_defense"
    assert all(i.fix for i in issues)        # chaque alerte est actionnable


def test_conflict_poi_defense_and_patrol_drift(tmp_path):
    """POI de faction active desarme (proba 0 + override) et bloc de
    patrouille qui cite les adversaires au lieu de sa faction : deux
    avertissements, chacun lie a sa passe."""
    from core.launch_check import _check_conflict
    issues = _check_conflict(_build_conflict_scenario(tmp_path))
    fixes = {i.fix for i in issues if "POI" in i.message or "patrouille" in i.message}
    assert "core/conflict_warfare.py : pass_space_defense" in fixes
    assert "core/conflict_warfare.py : pass_space_conflict" in fixes


def _build_hygiene_scenario(tmp_path: Path) -> Path:
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "BlocksConfig.ecf").write_text(
        "{ Block Name: Alias, Ref: TurretBase }\n"
        "{ Block Name: Hull, Ref: TurretBase\n"
        "  HitPoints: 500\n"
        "{ Block Name: Dupe\n"
        "  Mass: 10, type: float\n"
        "  Mass: 20, type: float\n"
        "  Mass: 30, type: float\n"
        "}\n", encoding="utf-8")
    pf = root / "Playfields" / "PfHyg"
    pf.mkdir(parents=True)
    (pf / "playfield_static.yaml").write_text(
        "DroneBaseSetup:\n"
        "    PlanetVessels:\n"
        "      - Name: R2PV_ZiraxCutter01\n"
        "        Immobile:\n"
        "          Position3D: [0, 300, 0]\n", encoding="utf-8")
    return root


def test_hygiene_rules_are_flagged_with_fix(tmp_path):
    """Trois pieges vecus : bloc ECF mono-ligne (« config line N is
    malformed »), HitPoints sans `type: int` (valeur ignoree), PlanetVessel
    en `Immobile` (YamlException). Chacun nomme son module de correction."""
    from core.launch_check import _check_hygiene
    issues = _check_hygiene(_build_hygiene_scenario(tmp_path))
    fixes = {(i.severity, i.fix) for i in issues}
    assert ("error", "core/config_hygiene.py : fix_ecf_monoline") in fixes
    assert ("error", "core/config_hygiene.py : fix_ecf_duplicate_keys") in fixes
    assert ("warning", "core/config_hygiene.py : fix_hitpoints_type") in fixes
    assert ("error", "core/ai_realism.py : pass_space_missions") in fixes
    assert all(i.check == "hygiene" for i in issues)


def test_hygiene_fixers_clear_the_alerts(tmp_path):
    """Les deux reparations mecaniques sont idempotentes et effacent
    l'alerte correspondante."""
    from core.config_hygiene import (fix_ecf_duplicate_keys, fix_ecf_monoline,
                                     fix_hitpoints_type, scan_ecf_duplicate_keys,
                                     scan_ecf_monoline, scan_hitpoints_type)
    root = _build_hygiene_scenario(tmp_path)
    assert scan_ecf_monoline(root) and scan_hitpoints_type(root)
    rep1 = fix_ecf_monoline(root, apply=True)
    rep2 = fix_hitpoints_type(root, apply=True)
    rep3 = fix_ecf_duplicate_keys(root, apply=True)
    assert rep3["edits"] == 2  # les 2 occurrences au-dela de la premiere
    assert rep1["edits"] == 1 and rep2["edits"] == 1
    assert not scan_ecf_monoline(root) and not scan_hitpoints_type(root)
    assert not scan_ecf_duplicate_keys(root)
    assert fix_ecf_monoline(root, apply=True)["edits"] == 0
    assert fix_hitpoints_type(root, apply=True)["edits"] == 0
    txt = (root / "Content" / "Configuration" / "BlocksConfig.ecf").read_text("utf-8")
    assert "HitPoints: 500, type: int" in txt
    assert "{ Block Name: Alias, Ref: TurretBase\n}" in txt


def test_ecf_rules_from_health_screen_are_in_the_bilan(tmp_path):
    """Les regles ECF du projet (E008 ligne d'attributs orpheline, etc.)
    tournent aussi dans le bilan avant lancement, agregees par code."""
    from core.launch_check import _check_validation
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ Item Name: X, Ref: Y\n  type: int\n  Mass: 1\n}\n", encoding="utf-8")
    issues = _check_validation(root)
    assert issues, "aucune alerte ECF"
    assert all(i.check == "validation" for i in issues)
    assert any(i.severity == "error" for i in issues)
    assert any("E008" in i.message for i in issues)


def test_unlock_level_above_player_cap_is_flagged(tmp_path):
    """UnlockLevel > 25 n'est jamais debloquable : cap joueur 25 (XP clampee
    a 500000 dans le client, aucune table de niveaux en config). Vecu ATL :
    23 items morts."""
    from core.launch_check import _check_hygiene
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ Item Name: Mort, Ref: X\n  UnlockLevel: 27\n}\n"
        "{ Item Name: Vivant, Ref: X\n  UnlockLevel: 25\n}\n", encoding="utf-8")
    issues = [i for i in _check_hygiene(root) if "UnlockLevel" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "L27" in issues[0].message and "ItemsConfig.ecf:2" in issues[0].message


def test_custom_model_inheriting_damage_meshes_is_flagged(tmp_path):
    """Un bloc a modele custom qui herite de Mesh-Damage-N (chemins
    Mesh/D0..D3 du Ref vanilla, absents du prefab custom) logue « Damage
    model not found » et ne peut plus etre retire au multi-outil."""
    from core.launch_check import _check_hygiene
    from core.config_hygiene import fix_custom_model_damage
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 1, Name: GenBase\n"
        "  Mesh-Damage-1: Mesh/D0\n"
        "}\n"
        "{ Block Name: GenCustom, Ref: GenBase\n"
        "  Model: @modelsFrontier/GenPrefab\n"
        "}\n"
        "{ Block Name: GenOk, Ref: GenBase\n"
        "  Model: @modelsFrontier/GenPrefab2\n"
        "  Mesh-Damage-1: Mesh\n"
        "}\n", encoding="utf-8")
    issues = [i for i in _check_hygiene(root) if "Mesh-Damage" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "GenCustom" in issues[0].message
    assert "GenOk" not in issues[0].message
    assert issues[0].fix == "core/config_hygiene.py : fix_custom_model_damage"
    assert fix_custom_model_damage(root, apply=True)["edits"] == 4
    assert [i for i in _check_hygiene(root) if "Mesh-Damage" in i.message] == []


def test_playfield_without_any_resource_is_error(tmp_path):
    """Regime Starter_Dread partout : un playfield sans gisement actif ET sans
    entree `Conflict*Mines` n'a plus aucune ressource -> erreur, corrigee par
    pass_mine_pois."""
    from core.launch_check import _check_conflict
    root = _build_conflict_scenario(tmp_path)
    pf = root / "Playfields" / "EdenSpaceA"
    pf2 = root / "Playfields" / "PfVide"
    pf2.mkdir(parents=True)
    (pf2 / "playfield_static.yaml").write_text(
        "PlayfieldType: Planet\n"
        "RandomResources:\n"
        "#     - Name: IronResource\n"
        "POIs:\n"
        "    Random:\n"
        "        - GroupName: Native1\n"
        "          Faction: None\n", encoding="utf-8")
    issues = [i for i in _check_conflict(root) if "AUCUNE ressource" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"
    assert "PfVide" in issues[0].message and "EdenSpaceA" not in issues[0].message
    assert issues[0].fix == "core/conflict_warfare.py : pass_mine_pois"


# ---------------------------------------------------------------------------
# References ECF : les deux crashs du 12/11 (playfield abandonne puis
# NullReferenceException dans DeployPciture, sans nom de fichier au log).
# ---------------------------------------------------------------------------
CONTAINERS_OK = """{ +Container Id: 5
  Count: "3,4"
  Size: "8,1"

  { Child Items
    Name_0: Fiber, param1: 0.8, param2: "5,19"
  }
}
"""
LOOTGROUP_OK = """{ +LootGroup Name: Ores
  Count: all
  Item_0: IronIngot, param1: "1,8", param2: 0.3
}
"""
ITEMS_OK = """{ +Item Id: 1, Name: TestItem
  Material: Device
  AmmoType: Aucune
}
"""
MATERIALS_OK = """{ Material Name: Device
  Sound: impact_metal
}
"""


def _ecf_scenario(tmp_path: Path, containers=CONTAINERS_OK,
                  items=ITEMS_OK) -> Path:
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Containers.ecf").write_text(containers, encoding="utf-8")
    (conf / "LootGroups.ecf").write_text(LOOTGROUP_OK, encoding="utf-8")
    (conf / "ItemsConfig.ecf").write_text(items, encoding="utf-8")
    (conf / "MaterialConfig.ecf").write_text(MATERIALS_OK, encoding="utf-8")
    return root


def test_ecf_clean_scenario_has_no_reference_issue(tmp_path):
    issues = run_launch_checks(_ecf_scenario(tmp_path), "")
    assert [i for i in issues if "Material" in i.message
            or "au-dela de l'index" in i.message
            or "absent(s) de la vanille" in i.message] == []


def test_unbalanced_ecf_brace_is_an_error(tmp_path):
    """Vecu 04/12 : un `}` orphelin dans BAIConfig.ecf -> « ECF config
    Element contains an unexpected '}' ... ECF reading stopped » puis
    « Config file BAIConfig missing » : le fichier entier est ignore, alors
    que les scans de blocs restaient verts."""
    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    sain = ('{ Element Name: BehaviorPoolPreload\n'
            '  Name: "Behaviors/Actions/AnimalMeleeAttack"\n'
            '}\n')
    (conf / "BAIConfig.ecf").write_text(sain, encoding="utf-8")
    assert [i for i in run_launch_checks(root, "")
            if "accolade desequilibree" in i.message] == []
    (conf / "BAIConfig.ecf").write_text(sain + "}\n", encoding="utf-8")
    fautifs = [i for i in run_launch_checks(root, "")
               if "accolade desequilibree" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert fautifs[0].path.endswith("BAIConfig.ecf")


def test_tech_tree_more_than_nine_levels_is_a_warning(tmp_path):
    """Vecu 04/12 : l'ecran F3 ne dessine que 9 en-tetes de niveau par
    categorie ; un CV a 11 niveaux distincts (8 et 11 hors echelle) laissait
    les colonnes 20/25 sans libelle. Neuf niveaux distincts = aucun souci."""
    from core.config_hygiene import scan_tech_tree_headers
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"

    def blocs(levels):
        return "".join(
            "{ Block Name: B%d\n  UnlockLevel: %d\n"
            '  TechTreeNames: "Capital Vessel"\n}\n' % (i, lv)
            for i, lv in enumerate(levels))

    (conf / "BlocksConfig.ecf").write_text(
        blocs((1, 3, 5, 7, 10, 12, 15, 20, 25)), encoding="utf-8")
    assert scan_tech_tree_headers(root) == []
    assert [i for i in _check_hygiene(root)
            if "9 en-tetes" in i.message] == []

    (conf / "BlocksConfig.ecf").write_text(
        blocs((1, 3, 5, 7, 8, 10, 11, 12, 15, 20, 25)), encoding="utf-8")
    assert len(scan_tech_tree_headers(root)) == 1
    fautifs = [i for i in _check_hygiene(root) if "9 en-tetes" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"


def test_plant_chain_broken_next_is_an_error(tmp_path):
    """Vecu 13/12 : une culture dont `Next` nomme un bloc absent ne pousse
    jamais, et `OnHarvest` casse rend la recolte muette — pas une ligne au
    log. Un `FertileLevel` plus haut que tout `fertile_level` du scenario
    tue la plante partout (avertissement, pas erreur)."""
    from core.config_hygiene import scan_plant_chain
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"

    def materiau(niveau):
        (conf / "MaterialConfig.ecf").write_text(
            "{ Material Name: fertile\n  fertile_level: %d\n}\n" % niveau,
            encoding="utf-8")

    # PlantDead n'a pas de Next : un cul-de-sac est legitime (vanille)
    sain = (
        "{ +Block Id: 700, Name: CultureS1\n"
        "  Class: PlantGrowing\n"
        "  { Child PlantGrowing\n"
        "    Next: CultureS2\n"
        "    GrowthRate: 15\n"
        "    FertileLevel: 15\n"
        "    OnDeath: PlantDead\n"
        "  }\n"
        "}\n"
        "{ +Block Id: 701, Name: CultureS2\n"
        "  Class: PlantGrowing\n"
        "  { Child PlantGrowing\n"
        "    Next: CultureS3\n"
        "  }\n"
        "}\n"
        "{ +Block Id: 702, Name: CultureS3\n"
        "  Class: CropsGrown\n"
        "  { Child CropsGrown\n"
        "    OnHarvest: CultureS1\n"
        "  }\n"
        "}\n"
        "{ +Block Id: 703, Name: PlantDead\n"
        "  Class: PlantGrowing\n"
        "}\n")
    (conf / "BlocksConfig.ecf").write_text(sain, encoding="utf-8")

    materiau(20)
    assert scan_plant_chain(root) == []

    materiau(10)
    assert scan_plant_chain(root) == [
        ("CultureS1", "fertile", "FertileLevel 15 > fertile_level 10")]
    assert [i for i in _check_hygiene(root)
            if "FertileLevel" in i.message][0].severity == "warning"

    materiau(20)
    (conf / "BlocksConfig.ecf").write_text(
        sain.replace("Next: CultureS2", "Next: CultureS9"), encoding="utf-8")
    fautifs = [i for i in _check_hygiene(root) if "maillon" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert "CultureS9" in fautifs[0].message

    # Vecu 13/12 : `SizeInBlocks` se lit X,Y,Z — "3,3,1" declare 3 de HAUT
    # (fantome couche, cage de pose verticale) ; une empreinte 3x3 d'un bloc
    # de haut est "3,1,3". Les plantes vanilla volumineuses ne sont pas
    # touchees.
    (conf / "BlocksConfig.ecf").write_text(
        sain.replace("Class: PlantGrowing\n", 'Class: PlantGrowing\n  SizeInBlocks: "3,3,1"\n', 1),
        encoding="utf-8")
    assert scan_plant_chain(root) == [
        ("CultureS1", "dalle", "SizeInBlocks 3,3,1 : 3 de haut, 1 de large ou de profond")]
    dalles = [i for i in _check_hygiene(root) if "dalle verticale" in i.message]
    assert len(dalles) == 1 and dalles[0].severity == "warning"
    assert not [i for i in _check_hygiene(root) if "maillon" in i.message]

    for taille in ("3,1,3", "3,2,3", "2,2,2", "1,3,1"):
        (conf / "BlocksConfig.ecf").write_text(
            sain.replace("Class: PlantGrowing\n",
                         f'Class: PlantGrowing\n  SizeInBlocks: "{taille}"\n', 1),
            encoding="utf-8")
        assert scan_plant_chain(root) == [], taille


def test_plant_growth_info_must_match_chain(tmp_path):
    """Vecu 13/12 : une baie a un seul stade, `GrowthRate: 15` pour une
    infobulle de 45 min. Le delai du tick vaut GrowthRate minutes PAR
    STADE, l'infobulle est la somme de la chaine. Blocs ajoutes seulement :
    la vanille a ses propres ecarts (ElderberryStage1 : 74 pour 34)."""
    from core.config_hygiene import scan_plant_chain
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"

    def baie(taux, ajoute=True):
        entete = "{ +Block Id: 710, Name: Baie" if ajoute else "{ Block Name: Baie"
        return (f"{entete}\n  Class: PlantGrowing\n  {{ Child PlantGrowing\n"
                f"    Next: BaieMure\n    GrowthRate: {taux}\n  }}\n"
                "  GrowthTimeInfo: 45, type: int, display: true\n}\n"
                "{ +Block Id: 711, Name: BaieMure\n  Class: CropsGrown\n}\n")

    (conf / "BlocksConfig.ecf").write_text(baie(45), encoding="utf-8")
    assert scan_plant_chain(root) == []
    assert not [i for i in _check_hygiene(root) if "infobulle" in i.message]

    (conf / "BlocksConfig.ecf").write_text(baie(15), encoding="utf-8")
    assert scan_plant_chain(root) == [
        ("Baie", "growthinfo", "GrowthTimeInfo 45 min, chaine 15 min")]
    fautifs = [i for i in _check_hygiene(root) if "infobulle de duree" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"
    assert "Baie : GrowthTimeInfo 45 min" in fautifs[0].message

    # deux stades : la somme fait foi ; bloc vanilla modifie : pas de scan
    deux = baie(15).replace(
        "Next: BaieMure", "Next: BaieS2").replace(
        "{ +Block Id: 711, Name: BaieMure",
        "{ +Block Id: 712, Name: BaieS2\n  Class: PlantGrowing\n"
        "  { Child PlantGrowing\n    Next: BaieMure\n    GrowthRate: 30\n  }\n"
        "}\n{ +Block Id: 711, Name: BaieMure")
    (conf / "BlocksConfig.ecf").write_text(deux, encoding="utf-8")
    assert scan_plant_chain(root) == []
    (conf / "BlocksConfig.ecf").write_text(baie(34, ajoute=False),
                                           encoding="utf-8")
    assert scan_plant_chain(root) == []


def test_template_on_a_variant_block_is_a_warning(tmp_path):
    """Vecu 04/12 : les variantes T2 avaient chacune leur Template en plus
    du bloc groupe -> double entree dans le constructeur (craft separe +
    clic droit), alors qu'une variante herite via TemplateRoot."""
    from core.config_hygiene import scan_template_variant_recipes
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    (conf / "BlocksConfig.ecf").write_text(
        "{ Block Name: Base\n  ChildBlocks: Var\n}\n"
        "{ Block Name: Var\n  TemplateRoot: Base\n}\n", encoding="utf-8")
    (conf / "Templates.ecf").write_text(
        "{ +Template Name: Base\n  Target: AdvC\n}\n"
        "{ +Template Name: Var\n  Target: AdvC\n}\n", encoding="utf-8")
    assert [v[2] for v in scan_template_variant_recipes(root)] == ["Var"]
    fautifs = [i for i in _check_hygiene(root) if "VARIANTE" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"


def test_lootgroup_in_containers_is_an_error(tmp_path):
    """Vecu 12/11 : 10 blocs `+LootGroup` ecrits dans Containers.ecf ->
    IndexOutOfRangeException dans EcfFile.ParseLines puis crash."""
    mauvais = CONTAINERS_OK + "\n{ +LootGroup Name: Perime\n  Count: all\n}\n"
    # base de reference SYNTHETIQUE : le controle comparait a la config du
    # jeu installe, absent sur un runner de CI (test non hermetique, rouge
    # au tag v2.6.0 sans que rien ne soit casse).
    base = tmp_path / "vanilla"
    (base / "Configuration").mkdir(parents=True)
    (base / "Configuration" / "Containers.ecf").write_text(
        CONTAINERS_OK, encoding="utf-8")
    issues = run_launch_checks(_ecf_scenario(tmp_path, containers=mauvais),
                               str(base))
    fautifs = [i for i in issues if "absent(s) de la vanille" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert "LootGroup" in fautifs[0].message


def test_unknown_item_material_is_an_error(tmp_path):
    """Vecu 12/11 : `Material: metalweapon` (vanille) dans deux items importes
    -> « Material not found » au chargement puis crash. Le controle existait
    deja (check `engine`) : il n'a simplement pas ete lance avant le jeu —
    d'ou la regle « bilan avant lancement » (tools/ecf_lint.py)."""
    items = ITEMS_OK.replace("Material: Device", "Material: metalweapon")
    issues = run_launch_checks(_ecf_scenario(tmp_path, items=items), "")
    fautifs = [i for i in issues if "Material 'metalweapon'" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert fautifs[0].check == "engine"


def test_container_entries_past_index_19_are_flagged(tmp_path):
    """Vecu 12/11 : 34 entrees `Name_20+` jamais lues par le moteur (il boucle
    sur les index 0..19) — contenu mort, pas un crash."""
    entasses = CONTAINERS_OK.replace(
        '    Name_0: Fiber, param1: 0.8, param2: "5,19"\n',
        '    Name_0: Fiber, param1: 0.8, param2: "5,19"\n'
        '    Name_20: TitanOre, param1: 0.6, param2: "2,3"\n')
    issues = run_launch_checks(_ecf_scenario(tmp_path, containers=entasses), "")
    fautifs = [i for i in issues if "au-dela de l'index" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"
    assert "5" in fautifs[0].message          # id du conteneur


def test_ecf_block_declaration_must_be_on_open_line(tmp_path):
    """Vecu 12/11 : des blocs ecrits `{` puis `+LootGroup Name: …` a la ligne
    suivante ont fait sortir le chargeur du tableau (IndexOutOfRangeException
    dans EcfFile.ParseLines) puis crashe le jeu. La declaration DOIT etre sur
    la ligne du `{` — c'est la forme de toute la vanille."""
    mauvais = LOOTGROUP_OK.replace("{ +LootGroup Name: Ores", "{\n  +LootGroup Name: Ores")
    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    (conf / "LootGroups.ecf").write_text(mauvais, encoding="utf-8")
    issues = run_launch_checks(root, "")
    fautifs = [i for i in issues if "declaration n'est PAS sur la ligne" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert fautifs[0].path.endswith("LootGroups.ecf") and fautifs[0].line == 1


def test_spawnzone_keys_in_spawnratezones_is_an_error(tmp_path):
    """Vecu 12/11 au soir (crash au chargement des planetes) : un en-tete
    `SpawnZones:` commente fait tomber ses items sous `SpawnRateZones:` ->
    « Property 'BiomesExcluded' not found on type 'SpawnRateZoneData' »."""
    root = _ecf_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1" / "playfield_static.yaml"
    pf.write_text(
        "PlayfieldType: Temperate\n"
        "SpawnRateZones:\n"
        "   - SpawnAt: [Pf1Poi]\n"
        "     BiomesExcluded: [ Mountains ]\n"
        "     Radius: 500\n", encoding="utf-8")
    issues = run_launch_checks(root, "")
    fautifs = [i for i in issues if "SpawnZoneData" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert fautifs[0].path.endswith("Pf1/playfield_static.yaml")


def test_poi_near_range_inverted_is_a_warning(tmp_path):
    """Vecu 04/12 : `SpawnPOINearRange: [5000, 1500]` (GS_ConflictArid) — le
    placeur lit le Min seul, les candidats sortent de la carte et le POI
    echoue apres 2000 essais, avec ses enfants en cascade."""
    from core.config_hygiene import scan_poi_near_range
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1" / "playfield_static.yaml"
    sain = ("PlayfieldType: Temperate\n"
            "        - GroupName: TestPoi\n"
            "          SpawnPOINearRange: [1500, 3500]\n")
    pf.write_text(sain, encoding="utf-8")
    assert scan_poi_near_range(root) == []
    assert [i for i in _check_hygiene(root) if "SpawnPOINearRange" in i.message] == []
    pf.write_text(sain.replace("[1500, 3500]", "[5000, 1500]"), encoding="utf-8")
    assert len(scan_poi_near_range(root)) == 1
    fautifs = [i for i in _check_hygiene(root) if "SpawnPOINearRange" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"
    assert fautifs[0].path.endswith("Pf1/playfield_static.yaml")


def test_pda_chapter_activation_must_be_a_sequence(tmp_path):
    """Vecu 12/11 : un `ChapterActivation:` ecrit en mapping fait jeter
    YamlDotNet « Expected 'SequenceStart', got 'MappingStart' » et le PDA
    entier n'est plus charge (crash au lancement de la partie)."""
    root = _ecf_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: pda_bad\n"
        "    Description: pda_badDesc\n"
        "    ChapterActivation:\n"
        "      Check: NearPoi\n"
        "    Tasks:\n"
        "      - TaskTitle: pda_badT1\n", encoding="utf-8")
    (pda / "PDA.csv").write_text("KEY,English,Deutsch,Fran\u00e7ais\n",
                                 encoding="utf-8")
    issues = run_launch_checks(root, "")
    fautifs = [i for i in issues if "SequenceStart" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "error"
    assert fautifs[0].path.endswith("Extras/PDA/PDA.yaml")


def _build_regen_scenario(tmp_path: Path) -> Path:
    """Un playfield avec les quatre cas de la politique de regeneration."""
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "PfRegen"
    pf.mkdir(parents=True)
    (pf / "playfield_static.yaml").write_text(
        "PlayfieldType: Temperate\n"
        "POIs:\n"
        "    Random:\n"
        "        - GroupName: R2XenuBases\n"
        "          SpawnPOINear: [R2DroneBase, NativeAnchor]\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 720\n"
        "        - GroupName: R2DroneBase\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 720\n"
        "        - GroupName: NativeAnchor\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 720\n"
        "        - GroupName: ConflictZiraxBases\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 90\n"
        "        - GroupName: Eden_SV_UniqueT1\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 720\n"
        "        - GroupName: MineT1PolarisRG\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 4320\n"
        "        - GroupName: R2TraderAuxT1\n"
        "          Properties:\n"
        "            - Key: RegenAfter\n"
        "              Value: 720\n", encoding="utf-8")
    return root


def test_regen_policy_flags_only_outliers(tmp_path):
    """Politique 03/12 : bases a 0 (dont nos `Conflict*`/`R2DroneBase`, meme
    ancre), ancre NATIVE, vaisseau, mine a 4320 et marchand restent."""
    from core.config_hygiene import scan_regen_policy
    hors = scan_regen_policy(_build_regen_scenario(tmp_path))
    noms = {name for _pf, _ln, name, _old, _want in hors}
    assert noms == {"R2XenuBases", "ConflictZiraxBases", "R2DroneBase"}
    assert {want for *_r, want in hors} == {0}


def test_regen_policy_is_idempotent(tmp_path):
    """Appliquer la politique puis rescanner doit rendre 0 (relance sans effet)."""
    from core.config_hygiene import scan_regen_policy
    from core.regen_policy import plan, read, rewrite
    root = _build_regen_scenario(tmp_path)
    rows, _anchors = plan(root)
    assert rows
    for row in rows:
        row["path"].write_text(rewrite(row["text"], row["changes"]),
                               encoding="utf-8")
    assert scan_regen_policy(root) == []
    relance, _ = plan(root)
    assert relance == []


def test_regen_mining_mine_goes_to_72h(tmp_path):
    """Une mine encore a 720 doit repartir a 4320, pas a 0."""
    from core.regen_policy import MINE_CYCLE, plan, read, rewrite
    root = _build_regen_scenario(tmp_path)
    pf = root / "Playfields" / "PfRegen" / "playfield_static.yaml"
    pf.write_text(pf.read_text(encoding="utf-8").replace(
        "GroupName: MineT1PolarisRG\n          Properties:\n"
        "            - Key: RegenAfter\n              Value: 4320",
        "GroupName: MineT1PolarisRG\n          Properties:\n"
        "            - Key: RegenAfter\n              Value: 720"), encoding="utf-8")
    rows, _ = plan(root)
    ligne = [(r, c) for r in rows for c in r["changes"] if c[1] == "MineT1PolarisRG"]
    assert len(ligne) == 1
    row, change = ligne[0]
    assert change[3] == MINE_CYCLE


def test_regen_cpa_short_cycle_and_mission_protection(tmp_path):
    """Politique 03/12 : CPA en cycle court sur POI de depart + conflit,
    POI de mission intacts, reste a 0."""
    from core.regen_policy import CPA_CYCLE, plan
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "GS_ConflictArid"
    pf.mkdir(parents=True)
    blocs = ("ConflictZiraxBases", "EpsilonAuxT1", "ConflictStarterMine",
             "AbandonedDojo", "RadosAuxT1Snow")
    texte = "POIs:\n    Random:\n"
    for nom in blocs:
        texte += ("        - GroupName: " + nom + "\n"
                  "          Properties:\n"
                  "            - Key: RegenAfter\n"
                  "              Value: 720\n")
    (pf / "playfield_static.yaml").write_text(texte, encoding="utf-8")
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: pda_test\n"
        "    Tasks:\n"
        "      - TaskTitle: pda_test_T\n"
        "        Actions:\n"
        "          - ActionTitle: pda_test_A\n"
        "            Check: NearPoi\n"
        "            Names:\n"
        "              - RadosAuxT1Snow\n"
        "            TriggerDistance: 400\n", encoding="utf-8")

    rows, _anchors = plan(root)
    changements = {c[1]: c[3] for r in rows for c in r["changes"]}
    assert changements == {
        "ConflictZiraxBases": CPA_CYCLE,
        "EpsilonAuxT1": CPA_CYCLE,
        "ConflictStarterMine": CPA_CYCLE,
        "AbandonedDojo": 0,
    }
    assert "RadosAuxT1Snow" not in changements        # POI de mission : intact


def _build_material_scenario(tmp_path: Path, materiau: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "MaterialConfig.ecf").write_text(
        "{ Material Name: metal\n  damage_category: metal\n}\n"
        "{ +Material Name: Mechanical\n  damage_category: metal\n}\n",
        encoding="utf-8")
    (conf / "EClassConfig.ecf").write_text(
        "{ +Entity Name: Mechanoid, Ref: AlienTemplateBAI\n"
        "  Mesh: Enemies/Mechanoid/MechanoidPrefab\n"
        f"  Material: {materiau}\n"
        "}\n", encoding="utf-8")
    return root


def test_entity_material_absent_from_materialconfig_is_a_warning(tmp_path):
    """Vecu 12/11 : 131 entites de RE2-FR portaient un `Material:` absent des
    49 materiaux du scenario ; le moteur ne trouve aucune definition, ne log
    rien, et la resistance aux degats retombe sur le defaut."""
    from core.config_hygiene import scan_entity_materials
    from core.launch_check import _check_hygiene
    fautif = _build_material_scenario(tmp_path / "a", "Mechanical2")
    trouves = scan_entity_materials(fautif)
    assert [(e, m) for _f, _l, e, m in trouves] == [("Mechanoid", "Mechanical2")]
    issues = [i for i in _check_hygiene(fautif) if "MaterialConfig" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"

    sain = _build_material_scenario(tmp_path / "b", "Mechanical")
    assert scan_entity_materials(sain) == []
    assert [i for i in _check_hygiene(sain) if "MaterialConfig" in i.message] == []


def _build_dialogue_scenario(root: Path, fonc: str, var: str = "") -> Path:
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Frontier_THub2_container\n'
        '  NPCName: "Borne commerçante"\n'
        f'  Functions: "{fonc}"\n'
        + (f"  {var}\n" if var else "")
        + '  Option_1: "VENDRE maintenant"\n'
        '}\n', encoding="utf-8")
    return root


def test_dialogue_dup_var_intra_arbre(tmp_path):
    """Vecu 17/11 : Frontier_DV2 declare dans le hub T2 ET dans le noeud du
    container VENTE -> CS0102, arbre mort, console commerce VIDE. Deux
    arbres differents peuvent declarer le meme nom : seul le doublon DANS
    UN MEME arbre est fatal."""
    from core.config_hygiene import scan_dialogue_dup_vars
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "BlocksConfig.ecf").write_text(
        # racine trouvee MEME avec plusieurs champs entre Name et
        # DialogueState (bloc console atelier : CustomIcon, Class, puis
        # DialogueState). Vecu 17/11 soir : un regex tolerant UNE seule
        # ligne intermediaire rendait les scans AVEUGLES a cet arbre —
        # 15 CS0102 + 1 CS0103 passes sans un mot, console VIDE en jeu.
        "{ +Block Id: 207, Name: Frontier_Console\n"
        "  CustomIcon: ScifiComputerTable\n"
        "  Class: NPCDialogue\n"
        "  DialogueState: Frontier_HubA\n"
        "}\n"
        "{ +Block Id: 208, Name: Frontier_Console2\n"
        "  DialogueState: Frontier_HubB\n"
        "}\n", encoding="utf-8")
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Frontier_HubA\n'
        '  Variable_1: "Dupliquee", param1: dbplayer_int\n'
        '  Option_1: "x"\n  OptionNext_1: Frontier_FilsA\n'
        '}\n'
        '{ +Dialogue Name: Frontier_FilsA\n'
        '  Variable_1: "Dupliquee", param1: dbplayer_int\n'
        '  Option_1: "retour"\n  OptionNext_1: End\n'
        '}\n'
        '{ +Dialogue Name: Frontier_HubB\n'
        '  Variable_1: "Dupliquee", param1: dbplayer_int\n'
        '  Option_1: "fin"\n  OptionNext_1: End\n'
        '}\n', encoding="utf-8")
    res = scan_dialogue_dup_vars(tmp_path)
    assert len(res) == 1
    assert res[0][0] == "Frontier_HubA" and res[0][1] == "Dupliquee"


def test_dialogue_functions_bare_call_et_dup_key(tmp_path):
    """Vecu 17/11 (log 034353) : un appel nu dans Functions -> CS0501,
    classe morte, console vide + figage ; deux entrees de Dictionary de
    meme id (bloc + item partagent le numero 600) -> ArgumentException
    a l'execution."""
    from core.config_hygiene import scan_dialogue_functions
    from core.launch_check import _check_hygiene
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Cassant\n'
        '  Functions: "OpenHtmlWindow(\'a\', \'b\', 1f, 1f, 1f, 1f)"\n'
        '}\n'
        '{ +Dialogue Name: Doublon\n'
        '  Functions: "Dictionary<int,int> d = new Dictionary<int,int>() '
        '{ {600, 5}, {600, 9} };"\n'
        '}\n'
        '{ +Dialogue Name: Guillemets\n'
        '  Functions: "void F() {<nl>  Log("0123");<nl>}"\n'
        '}\n'
        '{ +Dialogue Name: OutputChar\n'
        '  Output: "Prix : {AddToGlobalVar(\'X\', 0)} cr"\n'
        '}\n', encoding="utf-8")
    res = scan_dialogue_functions(tmp_path)
    assert ('Cassant', 'bare_call') == (res[0][0], res[0][1])
    assert ('Doublon', 'dup_key', 'id 600 x2') == res[1]
    # un guillemet dans la valeur casse le delimiteur ECF (lecture avortee)
    assert (res[2][0], res[2][1]) == ('Guillemets', 'quotes')
    # apostrophe dans une interpolation d'Output -> CS1012, arbre mort
    assert (res[3][0], res[3][1]) == ('OutputChar', 'output_char')
    issues = [i for i in _check_hygiene(tmp_path)
              if i.path.endswith("Dialogues.ecf") and 'Functions' in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"

    ok = tmp_path / "b" / "Content" / "Configuration"
    ok.mkdir(parents=True)
    (ok / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Sain\n'
        '  Functions: "void F() {<nl>  OpenHtmlWindow(\'a\', \'b\', '
        '1f, 1f, 1f, 1f);<nl>}"\n'
        '  Execute: "F();"\n'
        '}\n'
        '{ +Dialogue Name: RetourInterface\n'
        # vecu 09/12 : un retour IStructure etait un faux positif
        # bare_call (le type n'etait pas dans la liste des declarations)
        '  Functions: "IStructure ChercherVaisseau(string nom) '
        '{<nl>  return null;<nl>}"\n'
        '}\n', encoding="utf-8")
    assert scan_dialogue_functions(ok.parent.parent) == []


def test_dialogue_var_undeclared_is_an_error(tmp_path):
    """Vecu 16/11 : la fonction VENTE incrementait `vendus`/`total` sans les
    declarer -> CS0103, l'etat Frontier_TraderHub2 ne compilait plus, la
    vente du container ne faisait rien et le log client se remplissait de
    324 « Cannot process 'DialogOption' »."""
    from core.config_hygiene import scan_dialogue_vars
    from core.launch_check import _check_hygiene
    casse = 'void F() {<nl>    vendus = vendus + 1; total = total + 1;<nl>}'
    fautif = _build_dialogue_scenario(tmp_path / "a", casse)
    assert sorted(scan_dialogue_vars(fautif)) == [
        ("Frontier_THub2_container", "total"),
        ("Frontier_THub2_container", "vendus")]
    issues = [i for i in _check_hygiene(fautif)
              if i.path.endswith("Dialogues.ecf")]
    assert len(issues) == 1 and issues[0].severity == "error"

    sain = _build_dialogue_scenario(
        tmp_path / "b",
        'void F() {<nl>    int vendus = 0; int total = 0;<nl>'
        '    vendus = vendus + 1; total = total + 1;<nl>}')
    assert scan_dialogue_vars(sain) == []

    # variables declarees en Variable_N du noeud : legitime, non signalee
    noeud = _build_dialogue_scenario(
        tmp_path / "c", casse,
        var='Variable_1: "vendus", param1: int\n'
            '  Variable_2: "total", param1: int')
    assert scan_dialogue_vars(noeud) == []


def test_dialogue_types_interface_et_table_numerique(tmp_path):
    """Demontage (04/12) : les declarations a type de retour interface
    (`IStructure F()`, `List<IContainer> G()`) sont de vrais membres, et une
    table compacte `1167=1167` n'est PAS une auto-affectation — un
    identifiant C# ne commence jamais par un chiffre."""
    from core.config_hygiene import (scan_dialogue_fonctions_manquantes,
                                     scan_dialogue_vars)
    root = _build_dialogue_scenario(
        tmp_path / "a",
        "static string T = '1167=1167,1171=1171';<nl>"
        "IStructure F() {<nl>  return null;<nl>}<nl>"
        "List<IContainer> G() {<nl>"
        "  return new List<IContainer>();<nl>}<nl>"
        "void H() {<nl>  F(); G();<nl>}")
    conf = root / "Content" / "Configuration"
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 207, Name: Console\n"
        "  DialogueState: Frontier_THub2_container\n}\n", encoding="utf-8")
    assert scan_dialogue_vars(root) == []
    assert scan_dialogue_fonctions_manquantes(root) == []


SECTORS_WARP_HOST = """SolarSystems:
  - Name: Sys1
    Sectors:
      - Coordinates: [0, 0, 0]
        SectorMapType: None
        Playfields:
          - ['0,0,0', Soleil1, Sun, '']
      - Coordinates: [4, 0, 0]
        SectorMapType: WarpTarget
        Playfields:
          - ['0,0,0', 'Soleil1 [Sun Right]', SpaceWarpTarget, '']
          - ['4500, 5000, 8000', Lune1, Pf1Moon]
"""


def test_playfield_added_inside_a_warp_sector_is_a_warning(tmp_path):
    """Vecu 13/11 : la reintegration de playfields orphelins a pose des lunes
    et des orbites DANS les secteurs de warp (26 cas) ; le corpus n'y met
    qu'une entree. Controle de composition, pas de consequence prouvee."""
    from core.config_hygiene import scan_sector_composition
    root = _build_scenario(tmp_path, SECTORS_WARP_HOST)
    trouves = scan_sector_composition(root)
    assert [(c[2], c[3]) for c in trouves] == [("[4, 0, 0]", "warp")]
    issues = run_launch_checks(root, "")
    compo = [i for i in issues if "secteur(s) de warp" in i.message]
    assert len(compo) == 1 and compo[0].severity == "warning"


def test_radial_poi_with_unknown_prefab_group_is_an_error(tmp_path, monkeypatch):
    """Vecu 13/11 : la vanille porte UN POI a `RadialInfo` dont le groupe est
    vide (`ARCMainRandomOrbital`). Tant que l'anneau trouve une place, seule
    une ligne « No BP group » sort ; des que le placement echoue (galaxie
    modifiee), le repli dereference le prefab absent -> NRE a la creation de
    partie. RE2-FR : 118 anneaux rates, 0 groupe vide, aucun crash."""
    from core import epb_blueprint
    from core.config_hygiene import scan_space_poi_groups
    root = _build_scenario(tmp_path)
    (root / "Prefabs" / "Connu.epb").write_bytes(b"")
    monkeypatch.setattr(epb_blueprint, "read_header",
                        lambda path, max_bytes=262144: ("GroupeConnu", ""))
    orbit = root / "Playfields" / "Orbit1"
    orbit.mkdir(parents=True)
    (orbit / "space_dynamic.yaml").write_text(
        "PlayfieldType: Space\nPOIs:\n"
        "    - Type: BA_Alien\n"
        "      GroupName: GroupeConnu    # commentaire\n"
        "      RadialInfo: [0, 0, 0, 0, 2, 2]\n"
        "    - Type: BA_Alien\n"
        "      GroupName: GroupeFantome\n"
        "      RadialInfo: [0, 0, 0, 0, 2, 2]\n", encoding="utf-8")
    trouves = scan_space_poi_groups(root)
    assert [t[2] for t in trouves] == ["GroupeFantome"]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "GroupName" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_two_space_playfields_in_one_sector_is_a_warning(tmp_path):
    """Vecu 13/11 : `Lava_Orbit` et `LavaCollided2_Orbit` ajoutes au secteur
    d'une planete qui avait deja son orbite -> NRE a la creation de partie,
    systematique. Le corpus vanille n'a jamais deux playfields spatiaux dans
    un secteur (0 sur 360)."""
    from core.config_hygiene import scan_sector_double_space
    from core.launch_check import _check_hygiene
    root = _build_scenario(tmp_path)
    for nom in ("Pf1Orbit", "Pf1Orbit2"):
        orbit = root / "Playfields" / nom
        orbit.mkdir(parents=True)
        (orbit / "space_dynamic.yaml").write_text(
            "PlayfieldType: Space\n", encoding="utf-8")
    text = (root / "Sectors" / "Sectors.yaml").read_text(encoding="utf-8")
    text += ("      - Coordinates: [300, 0, 0]\n"
             "        Playfields:\n"
             "          - ['0,0,0', Planete2, Pf1, '']\n"
             "          - ['0,0,0', Planete2 Orbit, Pf1Orbit, '']\n"
             "          - ['0,0,0', Planete2 Orbit2, Pf1Orbit2, '']\n")
    (root / "Sectors" / "Sectors.yaml").write_text(text, encoding="utf-8")
    trouves = scan_sector_double_space(root)
    assert [c[1] for c in trouves] == ["[300, 0, 0]"]
    issues = [i for i in _check_hygiene(root) if "playfields" in i.message and "spatiaux" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"


def test_sectors_without_header_is_an_error(tmp_path):
    """Vecu 13/11 : une reecriture du Sectors.yaml a perdu son en-tete
    (`GalaxyMode`, `Sectors: []`, `SolarSystems:`) ; le jeu refuse de lancer
    avec « Property 'Name' not found » puis « No sectors specified ».
    `yamlcheck` ne le voit pas, le YAML restant valide."""
    from core.config_hygiene import scan_sectors_header
    from core.launch_check import _check_hygiene
    root = _build_scenario(tmp_path)
    assert scan_sectors_header(root) == []
    path = root / "Sectors" / "Sectors.yaml"
    lignes = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lignes[1:]) + "\n", encoding="utf-8")   # sans SolarSystems:
    assert [c[2] for c in scan_sectors_header(root)] == ["SolarSystems"]
    issues = [i for i in _check_hygiene(root) if "SolarSystems" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_pda_task_key_at_chapter_level_is_an_error(tmp_path):
    """Vecu 13/11 : `OnCompletePdaDataOps` ecrit sous le chapitre fait jeter
    tout le PDA (« Property ... not found on type Eleon.Pda.ChapterData »
    puis « No or incomplete PDA data ») : le jeu tourne, aucune mission
    n'existe. La cle n'existe qu'au niveau tache (indentation 8)."""
    from core.config_hygiene import scan_pda_task_keys
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: Chap1\n"
        "    CompletedMessage: ''\n"
        "    OnCompletePdaDataOps:\n"
        "      - 'ChapterData: Chap2;Visibility;Always;'\n"
        "    Tasks:\n"
        "      - TaskTitle: T1\n"
        "        CompletedMessage: ''\n"
        "        OnCompletePdaDataOps:\n"
        "          - 'ChapterData: Chap2;Visibility;Always;'\n", encoding="utf-8")
    trouves = scan_pda_task_keys(root)
    assert [(c[1], c[2]) for c in trouves] == [(4, "OnCompletePdaDataOps")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "PDA data" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_pda_chapter_key_at_task_level_is_an_error(tmp_path):
    """Vecu 26/11 au 1er lancement du chapitre d'accueil Frontier : une
    `Description` ecrite sous `TaskTitle` (TaskData n'a pas cette propriete)
    fait jeter TOUT le PDA — « Property 'Description' not found on type
    'Eleon.Pda.TaskData' ». Sens inverse de `scan_pda_task_keys` ; les
    `Names:` des activations et les `Faction:` des recompenses sont aussi a
    l'indentation 8 et ne doivent PAS etre signales."""
    from core.config_hygiene import scan_pda_task_level_keys
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: Chap1\n"
        "    ChapterActivation:\n"
        "      - Check: NearPoi\n"
        "        Names:\n"
        "          - SomePoi\n"
        "    Rewards:\n"
        "      - Type: Reputation\n"
        "        Faction:\n"
        "          - Zirax\n"
        "    Tasks:\n"
        "      - TaskTitle: T1\n"
        "        Description: pda_desc\n"
        "        Actions:\n"
        "          - ActionTitle: A1\n"
        "            Check: WaitAction\n", encoding="utf-8")
    assert [(c[1], c[2]) for c in scan_pda_task_level_keys(root)] == [
        (13, "Description")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "TaskData" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_pda_op_left_unquoted_is_an_error(tmp_path):
    """Vecu 28/11 (contrat de Livraison) : un item d'op nu `InventoryOp: X`
    se lit comme un MAPPING YAML — le YamlDotNet du jeu rejette TOUT le PDA
    (prouve contre le jeu lui-meme, client 1.20 : cochee, repliee ou sans
    espace apres
    le deux-points passent). Les trois formes valides ne doivent pas etre
    signalees."""
    from core.config_hygiene import scan_pda_ops_unquoted
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: Chap1\n"
        "    Tasks:\n"
        "      - TaskTitle: T1\n"
        "        OnCompletePlayerOps:\n"
        "          - InventoryOp: IronIngot#-30#0#0\n"
        "        OnCompletePlayfieldOps:\n"
        "          - 'SpawnDrone: 3; DroneSmallFast01Minigun; NearPlayer'\n"
        "          - >-\n"
        "            SpawnDrone: 1; DroneSmallFast01Minigun; NearPlayer\n"
        "          - SpawnDrone:2;DroneSmallFast01Minigun;NearPlayer\n"
        "      - TaskTitle: T2\n"
        "        Actions:\n"
        "          - ActionTitle: A1\n"
        "            Check: WaitAction\n", encoding="utf-8")
    assert [(c[1], c[2]) for c in scan_pda_ops_unquoted(root)] == [
        (6, "InventoryOp: IronIngot#-30#0#0")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "non cotee" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_lootgroup_param1_decimal_is_an_error(tmp_path):
    """Vecu 02/12 (crash client au chargement d'une partie neuve) : un
    LootGroup ecrit avec la syntaxe d'un CONTENEUR (`param1` = probabilite
    decimale) declenche « Parsing int error '0.50' », le groupe est perdu, le
    conteneur leve « Missing lootgroup » et la structure finit en
    NullReferenceException. Le scan doit refuser le lancement."""
    from core.config_hygiene import scan_lootgroup_param1_float
    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "LootGroups.ecf").write_text(
        "{ +LootGroup Name: Bon\n"
        "  Count: all\n"
        "  Item_0: SteelPlate, param1: \"1,5\", param2: 0.3\n"
        "  Item_1: IronIngot, param1: 4, param2: 0.5\n"
        "}\n"
        "{ +LootGroup Name: Faux\n"
        "  Count: all\n"
        "  Item_0: Licence_Frontier, param1: 0.50, param2: 1\n"
        "}\n", encoding="utf-8")
    assert [(c[2], c[3]) for c in scan_lootgroup_param1_float(root)] == [
        ("Faux", "Licence_Frontier")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "decimal en param1" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_pda_activation_biome_without_names_is_flagged(tmp_path):
    """Vecu 27/11 : `BiomeChanged` sans `Names` dans un `ChapterActivation`
    crache a chaque evaluation du PDA « Needs 'Names' with at least one
    biome name » (`CAA_BiomeChanged_T:-_N:-`). L'ancien scan ne regardait que
    NearPoi/DialogOption ; il lit maintenant le schema, donc tout check qui
    exige une cible est couvert."""
    from core.config_hygiene import scan_pda_activations
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    yaml = "\n".join([
        "Chapters:",
        "  - ChapterTitle: ChapBad",
        "    ChapterActivation:",
        "      - Check: BiomeChanged",
        "        NoSkip: 'true'",
        "  - ChapterTitle: ChapOK",
        "    ChapterActivation:",
        "      - Check: BiomeChanged",
        "        Names:",
        "          - Shore",
        "      - Check: PlayerLevelUp",
        "        Value: 2",
        "",
    ])
    (pda / "PDA.yaml").write_text(yaml, encoding="utf-8")
    trouves = scan_pda_activations(root)
    assert [(c[2], c[3]) for c in trouves] == [("ChapBad", "BiomeChanged")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "jamais declenchables" in i.message]
    assert len(issues) == 1


def test_pda_activation_without_target_is_a_warning(tmp_path):
    """Vecu 14/11 : 13 activations de chapitre (`ChapterActivation`) avec
    `Check: NearPoi/DialogOption` mais sans `Names:` ni `Types:` (pack
    RE2/ATL + vanille) — actions `CAA_*_T:-_N:-` jamais declenchables,
    spam du log client a chaque evaluation du PDA. La donnee est ignoree :
    le chapitre ne s'activera jamais."""
    from core.config_hygiene import scan_pda_activations
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: ChapOK\n"
        "    ChapterActivation:\n"
        "      - Check: DialogOption\n"
        "        Names:\n"
        "          - dlg_trader\n"
        "        Value: 2\n"
        "  - ChapterTitle: ChapCassee\n"
        "    ChapterActivation:\n"
        "      - Check: NearPoi\n"
        "    ChapterActivation:\n"
        "      - Check: DialogOption\n"
        "        Value: 2\n", encoding="utf-8")
    trouves = scan_pda_activations(root)
    # la cle vide (chapitre ChapCassee, 1re activation) est exclue du scan :
    # elle est couverte par le scan de sequences (jette tout le PDA)
    assert [(c[2], c[3]) for c in trouves] == [("ChapCassee", "NearPoi"),
                                               ("ChapCassee", "DialogOption")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "sans cible" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"

def test_unknown_poi_key_in_random_section_is_an_error(tmp_path):
    """Vecu 13/11 : `Name:` (cle des POI FIXES) place dans une section
    `Random:` -> « Property 'Name' not found on type PoiData+RandomPoiData »
    puis le playfield entier est refuse. Les deux sections sont des types
    differents pour le deserialiseur."""
    from core.config_hygiene import scan_poi_keys
    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "Pf1" / "playfield.yaml"
    pf.write_text(
        "PlanetSize: 2\n"
        "POIs:\n"
        "    Random:\n"
        "        - GroupName: AbandonedPOI\n"
        "          CountMinMax: [1, 1]\n"
        "          Name: [ BA_AbandonedDepot ]\n", encoding="utf-8")
    trouves = scan_poi_keys(root)
    assert [(c[2], c[3]) for c in trouves] == [("Random", "Name")]
    from core.launch_check import _check_hygiene
    issues = [i for i in _check_hygiene(root) if "bloc POI" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_system_without_warp_targets_is_an_error(tmp_path):
    """Vecu 15/11 : systeme converti du legacy (SoS) sans secteurs
    SpaceWarpTarget — le warp vise '<Systeme> [Sun Right]' a l'arrivee,
    secteur absent -> 'Sector for playfield not found' puis exception en
    boucle, obligation de quitter. Format EVO imbrique uniquement."""
    from core.config_hygiene import scan_sun_warp_targets
    from core.launch_check import _check_hygiene
    root = _build_scenario(tmp_path, sectors_text=(
        "SolarSystems:\n"
        "  - Name: SoS\n"
        "    Coordinates: [-160, 40, -160]\n"
        "    Sectors:\n"
        "      - Coordinates: [0, 0, 0]\n"
        "        Playfields:\n"
        "          - ['0, 0, 0', Sun, Sun]\n"))
    assert [c[2] for c in scan_sun_warp_targets(root)] == ["SoS"]
    issues = [i for i in _check_hygiene(root) if "SpaceWarpTarget" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_system_with_warp_targets_and_instance_are_clean(tmp_path):
    """Portes presentes (6 possibles, une suffit au controle) + systeme
    d'instance (marque # INSTANCE, jamais atteint au warp) = 0 erreur."""
    from core.config_hygiene import scan_sun_warp_targets
    root = _build_scenario(tmp_path, sectors_text=(
        "SolarSystems:\n"
        "  - Name: SoS\n"
        "    Coordinates: [-160, 40, -160]\n"
        "    Sectors:\n"
        "      - Coordinates: [0, 0, 0]\n"
        "        Playfields:\n"
        "          - ['0, 0, 0', Sun, Sun]\n"
        "      - Coordinates: [4, 0, 0]\n"
        "        SectorMapType: None\n"
        "        Playfields:\n"
        "          - ['0, 0, 0', 'SoS [Sun Right]', SpaceWarpTarget, '']\n"
        "  - Name: Inst\n"
        "    Coordinates: [0, 1000, 0]\n"
        "    Sectors:\n"
        "      - Coordinates: [0, 0, 0]  # INSTANCE SYSTEM - far outside\n"
        "        Playfields:\n"
        "          - ['0, 0, 0', SoleilInst, SunRandom, '']\n"))
    assert scan_sun_warp_targets(root) == []


def test_static_probability_is_an_error(tmp_path):
    """Vecu 15/11 : `Probability: 1` ajoute dans les POIs de playfield_static
    -> 'Property 'Probability' not found on type PoiData+RandomPoiData' ->
    scenario impossible a selectionner. La vanille n'a AUCUN Probability
    dans ses statics (les POIs spatiaux, autre classe, l'admettent)."""
    from core.config_hygiene import scan_static_probability
    from core.launch_check import _check_hygiene
    root = _build_scenario(tmp_path)
    path = root / "Playfields" / "Pf1" / "playfield_static.yaml"
    path.write_text(
        "PlayfieldType: Temperate\n"
        "POIs:\n"
        "    Random:\n"
        "        - GroupName: XyFortress\n"
        "          CountMinMax: [ 1, 1 ]\n"
        "          Probability: 1\n", encoding="utf-8")
    trouves = scan_static_probability(root)
    assert [(c[0], c[1]) for c in trouves] == [
        ("Playfields\\Pf1\\playfield_static.yaml", 6)]
    issues = [i for i in _check_hygiene(root) if "Probability" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_static_without_probability_is_clean(tmp_path):
    from core.config_hygiene import scan_static_probability
    root = _build_scenario(tmp_path)
    path = root / "Playfields" / "Pf1" / "playfield_static.yaml"
    path.write_text(
        "PlayfieldType: Temperate\n"
        "POIs:\n"
        "    Random:\n"
        "        - GroupName: XyFortress\n"
        "          CountMinMax: [ 1, 1 ]\n"
        "          Faction: Alien\n"
        "          SpaceDefenseProbability: 0.2\n", encoding="utf-8")
    assert scan_static_probability(root) == []


def test_brace_depth_imbalance_is_an_error(tmp_path):
    """Vecu 16/11 : des fermetures `}` retirees par suppression par blocs ont
    laisse des `{` non fermes dans Templates.ecf -> le jeu jette « ECF config
    Template contains too many child levels » et avorte TOUT le fichier
    (le parseur du projet tolere ce que le jeu jette)."""
    from core.engine_loaders import run_engine_loader_checks
    root = tmp_path
    (root / "Content" / "Configuration").mkdir(parents=True)
    (root / "Content" / "Configuration" / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: MonItem\n"
        "  Material: metal\n"
        "}\n", encoding="utf-8")
    (root / "Content" / "Configuration" / "Templates.ecf").write_text(
        "{ +Template Name: MonItem\n"
        "  CraftTime: 5\n"
        "  { Child Inputs\n"
        "    SteelPlate: 5\n"
        # fermetures manquantes : Child Inputs + Template
        , encoding="utf-8")
    issues = run_engine_loader_checks(root, "")
    profondeur = [i for i in issues if "accolades desequilibrees" in i.message
                  and i.severity == "error"]
    assert profondeur, [i.message[:80] for i in issues]
    # vanilla vide : les autres checks sont silencieux
    assert len(profondeur) == 1


def test_dialogue_etat_manquant_detecte(tmp_path):
    """Vecu 18/11 : un Dialogues.ecf TRONQUE (regen pendant la session) ->
    log « Dialogue state definition for Frontier_AppAtelier_TriOk not
    found! » x4, options mortes, aucun autre message. Un fichier tronque
    casse toujours les DERNIERS etats : ce scan le voit avant le jeu."""
    from core.config_hygiene import scan_dialogue_etats_manquants
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Frontier_Hub\n'
        '  Option_1: "ok"\n  OptionNext_1: Frontier_Fils\n'
        '  Option_2: "fin"\n  OptionNext_2: End\n'
        '}\n', encoding="utf-8")
    res = scan_dialogue_etats_manquants(tmp_path)
    assert res == [("Frontier_Hub", "Frontier_Fils")]
    # fichier complet : plus rien (End/Return/undefined sont des mots-cles)
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Frontier_Hub\n'
        '  Option_1: "ok"\n  OptionNext_1: Frontier_Fils\n'
        '}\n'
        '{ +Dialogue Name: Frontier_Fils\n'
        '  Option_1: "retour"\n  OptionNext_1: Return\n'
        '}\n', encoding="utf-8")
    assert scan_dialogue_etats_manquants(tmp_path) == []


def test_dialogue_bloc_non_ferme_detecte(tmp_path):
    """Vecu 18/11 : une edition du generateur avait supprime le `}` final
    du noeud Appro. Le parseur ECF imbrique alors les etats suivants, le
    jeu log « Dialogue state definition for X not found » en cascade, et
    TOUS les scans precedents restaient verts (ils decoupent sur
    `+Dialogue Name:` sans verifier l'equilibre des accolades)."""
    from core.config_hygiene import scan_dialogue_blocs_non_fermes
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    # cas casse : pas de } apres le premier noeud
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Frontier_A\n'
        '  Option_1: "x"\n  OptionNext_1: Frontier_B\n'
        '{ +Dialogue Name: Frontier_B\n'
        '  Option_1: "y"\n  OptionNext_1: End\n'
        '}\n', encoding="utf-8")
    assert scan_dialogue_blocs_non_fermes(tmp_path) == ["Frontier_A"]
    # cas sain : chaque bloc referme
    (conf / "Dialogues.ecf").write_text(
        '{ +Dialogue Name: Frontier_A\n'
        '  Option_1: "x"\n  OptionNext_1: Frontier_B\n'
        '}\n'
        '{ +Dialogue Name: Frontier_B\n'
        '  Option_1: "y"\n  OptionNext_1: End\n'
        '}\n', encoding="utf-8")
    assert scan_dialogue_blocs_non_fermes(tmp_path) == []


def test_bloc_frontier_sans_libelle_detecte(tmp_path):
    """Vecu 18/11 : les blocs atelier etaient installes sans leurs cles de
    localisation (regen_apps ne les ecrivait pas) et la regen commerce les
    purgeait ensuite — le jeu affiche le nom technique au lieu du libelle."""
    from core.launch_check import _check_hygiene
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "BlocksConfig.ecf").write_text(
        '{ +Block Id: 207, Name: Frontier_Console_Atelier\n'
        '  Info: bkiFrontier_Console_Atelier, display: true\n'
        '}\n'
        '{ +Block Id: 258, Name: ConsoleTrading\n'
        '  Info: bkiConsoleTrading, display: true\n}\n', encoding="utf-8")
    extras = tmp_path / "Extras"
    extras.mkdir()
    (extras / "Localization.csv").write_text(
        'KEY,English,Français\nSomeKey,x,y\n', encoding="utf-8")
    issues = [i for i in _check_hygiene(tmp_path)
              if "Localization.csv" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert ("Frontier_Console_Atelier -> bkiFrontier_Console_Atelier"
            in issues[0].message)
    # un bloc vanilla sans cle n'est PAS signale (cle partagee volontaire)
    assert "ConsoleTrading" not in issues[0].message
    (extras / "Localization.csv").write_text(
        'KEY,English,Français\nbkiFrontier_Console_Atelier,x,y\n',
        encoding="utf-8")
    assert [i for i in _check_hygiene(tmp_path)
            if "Localization.csv" in i.message] == []


def test_driller_radius_cap_detecte(tmp_path):
    """Vecu 23/11 : DrillAttachmentCVT2Weapon avec Radius: 8 -> log client
    5232 "Driller id=1481: Radius must be less or equal 5" : le moteur
    refuse la valeur et le forage reste silencieusement au cap (5)."""
    from core.launch_check import _check_hygiene
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        '{ +Item Id: 1481, Name: DrillCVT2Weapon\n'
        '  { Child 0\n    Class: Driller\n    Radius: 8\n  }\n}\n'
        '{ +Item Id: 138, Name: DrillCVWeapon\n'
        '  { Child 0\n    Class: Driller\n    Radius: 5\n  }\n}\n'
        '{ +Item Id: 140, Name: PulseLaser\n'
        '  { Child 0\n    Class: Ranged\n    Radius: 8\n  }\n}\n', encoding="utf-8")
    issues = [i for i in _check_hygiene(tmp_path)
              if "Radius" in i.message and "Driller" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "DrillCVT2Weapon" in issues[0].message
    assert "DrillCVWeapon" not in issues[0].message
    assert "PulseLaser" not in issues[0].message


def test_deco_biome_visible_detecte(tmp_path):
    """Vecu 18/11 : HollywoodJuniperDesktop (Shape: Deco, deco de biome
    d'Akua) passe en ShowUser: Yes -> crash du chargement du playfield
    (NRE dans InstancingManager.AddPrefab)."""
    from core.launch_check import _check_hygiene
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "BlocksConfig.ecf").write_text(
        '{ +Block Id: 733, Name: HollywoodJuniperDesktop\n'
        '  Shape: Deco\n  Model: @models2/Environment/Plants/TreePrefab\n'
        '  ShowUser: Yes\n}\n'
        '{ +Block Id: 734, Name: HollywoodJuniperDesktopBare\n'
        '  Shape: Deco\n  ShowUser: No\n}\n'
        '{ +Block Id: 900, Name: RailingL\n'
        '  Shape: Ext3dModel\n  ShowUser: Yes\n}\n', encoding="utf-8")
    issues = [i for i in _check_hygiene(tmp_path)
              if "InstancingManager" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"
    assert "HollywoodJuniperDesktop" in issues[0].message
    assert "HollywoodJuniperDesktopBare" not in issues[0].message
    assert "RailingL" not in issues[0].message


def test_texture_table_dark_faction_est_signale(tmp_path):
    """TextureTable: 5 = palette de Rise of the Dark Faction : elle REMPLACE
    la palette vanilla du pinceau (vecu 22/11, HullFullLarge). Warning."""
    from core.config_hygiene import scan_dark_faction_palette
    from core.launch_check import _check_hygiene

    root = _build_hygiene_scenario(tmp_path)
    conf = root / "Content" / "Configuration" / "BlocksConfig.ecf"
    conf.write_text(conf.read_text("utf-8") +
                    "{ Block Name: HullDF\n"
                    "  IsTextureable: true\n"
                    "  TextureTable: 5\n"
                    "}\n", encoding="utf-8")

    assert [nom for nom, _line in scan_dark_faction_palette(root)] == ["HullDF"]
    issues = _check_hygiene(root)
    assert any(i.severity == "warning" and "Dark Faction" in i.message
               for i in issues)


def test_poi_entry_swallowed_by_a_comment_is_a_warning(tmp_path):
    """Vecu 23/11 (HomeworldArkenian_Inst_Moon) : sauts de ligne perdus ->
    l'entree entiere passe apres le `#` du marqueur, les 2 donjons
    n'existent plus et le moteur ne signale rien. Un commentaire normal
    (`# - GroupName: X`) reste accepte."""
    from core.config_hygiene import scan_poi_comment_swallow
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "PfHyg"
    pf.mkdir(parents=True, exist_ok=True)
    yaml_pf = pf / "playfield.yaml"
    yaml_pf.write_text(
        "POIs:\n"
        "    Random:\n"
        "        # Donjons aliens Frontier-FR (15/11)\n"
        "        - GroupName: BA_ZiraxEmpressPalace\n"
        "          Faction: Alien\n"
        "          CountMinMax: [ 1, 1 ]\n"
        "        # exemple desactive\n"
        "        # - GroupName: Exemple\n"
        "        # Donjons aliens Frontier-FR (15/11)  - GroupName: Perdu"
        "          Faction: Alien          CountMinMax: [ 1, 1 ]\n",
        encoding="utf-8")
    assert [t[1] for t in scan_poi_comment_swallow(root)] == [9]
    issues = [i for i in _check_hygiene(root) if "avalee" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"

    yaml_pf.write_text(
        "POIs:\n"
        "    Random:\n"
        "        # Donjons aliens Frontier-FR (15/11)\n"
        "        - GroupName: BA_ZiraxEmpressPalace\n"
        "          Faction: Alien\n"
        "          CountMinMax: [ 1, 1 ]\n"
        "        # exemple desactive\n"
        "        # - GroupName: Exemple\n",
        encoding="utf-8")
    assert scan_poi_comment_swallow(root) == []
    assert [i for i in _check_hygiene(root) if "avalee" in i.message] == []


def test_legacy_playfield_unknown_root_key_is_error(tmp_path):
    """Vecu 30/11 : `Resources:` (cle du format space_dynamic) recopiee dans un
    playfield.yaml legacy -> PlayfieldYamlData ne la connait pas, le playfield
    ne charge pas (« the game will not start correctly ») et le jeu ne demarre
    pas. Invisible au lint YAML : la syntaxe est valide. Trouve par le boot du
    dedie, d'ou ce controle."""
    from core.config_hygiene import scan_playfield_legacy_keys
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "PfLegacy"
    pf.mkdir(parents=True, exist_ok=True)
    yaml_pf = pf / "playfield.yaml"
    yaml_pf.write_text("Gravity: 0\nPOIs:\n\nDroneBaseSetup:\n",
                       encoding="utf-8")
    assert scan_playfield_legacy_keys(root) == []
    assert [i for i in _check_hygiene(root) if "racine inconnue" in i.message] == []

    yaml_pf.write_text("Gravity: 0\nResources:\nPOIs:\n", encoding="utf-8")
    assert [c[2] for c in scan_playfield_legacy_keys(root)] == ["Resources"]
    issues = [i for i in _check_hygiene(root) if "racine inconnue" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"
    assert "Resources" in issues[0].message


def test_radial_band_in_kilometers_is_warning(tmp_path):
    """Vecu 02/12 : `RadialInfo: [0,0,0,0,3,5,...]` ecrit en km est lu en
    unites par le moteur -> rayon 3-5 m, rejete par la zone de 200 m du POI
    pose en 0,0,0, repli aleatoire et un `-ERR-` par POI a chaque creation
    de partie (39 sur Frontier-FR). Le boot du dedie doit tomber a 0."""
    from core.config_hygiene import scan_radial_band_units
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "PfSpace"
    pf.mkdir(parents=True, exist_ok=True)
    yaml_pf = pf / "space_dynamic.yaml"
    yaml_pf.write_text(
        "POIs:\n"
        "    - Type: BA_Alien\n"
        "      Name: [BAO_X]\n"
        "      Position:\n"
        "        RadialInfo: [0, 0, 0, 0, 3000, 5000, -1, -1, 0, 0, 0]\n",
        encoding="utf-8")
    assert scan_radial_band_units(root) == []
    assert [i for i in _check_hygiene(root) if "RadialInfo" in i.message] == []

    yaml_pf.write_text(
        "POIs:\n"
        "    - Type: BA_Alien\n"
        "      Name: [BAO_X]\n"
        "      Position:\n"
        "        RadialInfo: [0, 0, 0, 0, 3, 5, -1, -1, 0, 0, 0]\n",
        encoding="utf-8")
    assert [(c[2], c[3]) for c in scan_radial_band_units(root)] == [(3.0, 5.0)]
    issues = [i for i in _check_hygiene(root) if "RadialInfo" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "3000, 5000" in issues[0].fix


def test_pda_reward_above_stack_is_warning(tmp_path):
    """Vecu 02/12 : `PentaxidCrystal` a une pile de 50, les lots a paliers en
    donnaient 60/60/120 -> le moteur logue « Malformed item reward
    specification ... count too high » a chaque chargement du PDA."""
    from core.config_hygiene import scan_pda_reward_stack
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 199, Name: ComponentsTemplate\n  StackSize: 4000\n}\n"
        "{ +Item Id: 246, Name: PentaxidCrystal, Ref: ComponentsTemplate\n"
        "  StackSize: 50\n}\n"
        "{ +Item Id: 227, Name: NeodymiumIngot, Ref: ComponentsTemplate\n}\n",
        encoding="utf-8")
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    yaml_pda = pda / "PDA.yaml"
    yaml_pda.write_text(
        "Chapters:\n"
        "  - ChapterTitle: X\n"
        "    Rewards:\n"
        "      - Item: PentaxidCrystal\n"
        "        Count: 50\n"
        "      - Item: NeodymiumIngot\n"
        "        Count: 40\n", encoding="utf-8")
    assert scan_pda_reward_stack(root) == []
    assert [i for i in _check_hygiene(root)
            if "au-dela de la pile" in i.message] == []

    yaml_pda.write_text(
        "Chapters:\n"
        "  - ChapterTitle: X\n"
        "    Rewards:\n"
        "      - Item: PentaxidCrystal\n"
        "        Count: 60\n", encoding="utf-8")
    assert [(c[2], c[3], c[4]) for c in scan_pda_reward_stack(root)] == [
        ("PentaxidCrystal", 60, 50)]
    issues = [i for i in _check_hygiene(root) if "au-dela de la pile" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "60>50" in issues[0].message


def test_egroup_member_missing_class_is_error(tmp_path):
    """Vecu 03/12 : la passe de realisme a recopie de RE2-FR les groupes
    `PolarisDronePatrol` (Eden_*) et `PirateHoverPatrol` (DroneHover*) dans
    Frontier-FR. Au chargement de la config le moteur logue « Missing entity
    class internal id=... in group=... in entity groups » puis leve une
    exception : le scenario ne demarre pas, avant le choix du playfield."""
    from core.config_hygiene import scan_egroup_unknown_classes
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "EClassConfig.ecf").write_text(
        "{ +Entity Name: TalonGuardian, Ref: X\n  Faction: Talon\n}\n",
        encoding="utf-8")
    eg = conf / "EGroupsConfig.ecf"
    eg.write_text(
        "{ EGroup Name: TalonGuardianPatrolFew\n"
        '  TalonGuardian: "1, 2"\n'
        "  Faction: Talon\n"
        "}\n"
        "{ EGroup Name: PolarisDronePatrol\n"
        '  Eden_PolarisMiningDrone: "1, 2"\n'
        "}\n", encoding="utf-8")
    # seuls les membres `Nom: "min, max"` sont des classes : Faction: ignore
    assert [c[2:] for c in scan_egroup_unknown_classes(root)] == [
        ("PolarisDronePatrol", "Eden_PolarisMiningDrone")]
    issues = [i for i in _check_hygiene(root)
              if "Missing entity class" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"
    assert "PolarisDronePatrol.Eden_PolarisMiningDrone" in issues[0].message

    eg.write_text(
        "{ EGroup Name: TalonGuardianPatrolFew\n"
        '  TalonGuardian: "1, 2"\n'
        "  Faction: Talon\n"
        "}\n", encoding="utf-8")
    assert scan_egroup_unknown_classes(root) == []
    assert [i for i in _check_hygiene(root)
            if "Missing entity class" in i.message] == []


def test_playfield_drone_class_missing_is_warning(tmp_path):
    """Vecu 03/12 : les passes de conflit ont ecrit 578 classes de drone
    absentes d'EClassConfig dans Frontier (Eden_*, DroneSpaceZiraxLaser...).
    Le prelaunch ne verifiait que les `Entities:/Names:` — pas les
    `DroneBaseSetup` des playfields."""
    from core.config_hygiene import scan_playfield_spawn_classes
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "EClassConfig.ecf").write_text(
        "{ +Entity Name: TalonGuardian, Ref: X\n  Faction: Talon\n}\n",
        encoding="utf-8")
    pf = root / "Playfields" / "PfSpace"
    pf.mkdir(parents=True)
    yaml_pf = pf / "space_dynamic.yaml"
    yaml_pf.write_text(
        "PlayfieldType: Space\n"
        "DroneBaseSetup:\n"
        "      - FreeDrones:\n"
        "          - Name: [TalonGuardian, Eden_SpaceDroneBanditT1]\n"
        "            Faction: Talon\n"
        "        SpaceVessels:\n"
        "          - Name: [OPV_Cyrano]\n"
        "            Faction: Talon\n"
        "            StockDescription:\n"
        "              Name: [TalonGuardian]\n", encoding="utf-8")
    # SpaceVessels -> prefab, StockDescription -> classe : seuls les noms de
    # FreeDrones et du stock sont verifies contre EClassConfig
    assert [c[2] for c in scan_playfield_spawn_classes(root)] == [
        "Eden_SpaceDroneBanditT1"]
    issues = [i for i in _check_hygiene(root) if "classe(s) de drone" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "Eden_SpaceDroneBanditT1" in issues[0].message

    yaml_pf.write_text(
        "PlayfieldType: Space\n"
        "DroneBaseSetup:\n"
        "      - FreeDrones:\n"
        "          - Name: [TalonGuardian]\n"
        "            Faction: Talon\n", encoding="utf-8")
    assert scan_playfield_spawn_classes(root) == []
    assert [i for i in _check_hygiene(root)
            if "classe(s) de drone" in i.message] == []
    # liste vide (`- Name: []`) : aucun nom a verifier, pas de plantage
    yaml_pf.write_text(
        "PlayfieldType: Space\n"
        "DroneBaseSetup:\n"
        "      - FreeDrones:\n"
        "          - Name: []\n", encoding="utf-8")
    assert scan_playfield_spawn_classes(root) == []


def test_vessel_prefab_missing_is_warning(tmp_path):
    """Vecu 03/12 : `PlanetVessels`/`SpaceVessels` portent des noms de
    PREFABS ; ~200 blocs ecrits avec des prefabs RE2 absents de Frontier
    n'etaient vus par aucun controle (seuls `Prefab:`/`PrefabName:`)."""
    from core.launch_check import _check_vessel_prefabs

    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "PfPlanet"
    pf.mkdir(parents=True)
    yaml_pf = pf / "playfield_static.yaml"
    yaml_pf.write_text(
        "PlayfieldType: Planet\n"
        "DroneBaseSetup:\n"
        "    PlanetVessels:\n"
        "        - Name: [R2OPV_Missing]\n"
        "          Faction: Zirax\n"
        "        - Name: [OPV_Cyrano]\n", encoding="utf-8")
    issues = _check_vessel_prefabs(root / "Playfields", {"opv_cyrano"},
                                   "Playfields")
    assert [i.message for i in issues] == [
        "prefab de patrouilleur 'R2OPV_Missing' introuvable dans Prefabs/ "
        "(le vaisseau n'apparaitra pas en jeu)"]
    assert issues[0].severity == "warning"
    yaml_pf.write_text(
        "PlayfieldType: Planet\n"
        "DroneBaseSetup:\n"
        "    PlanetVessels:\n"
        "        - Name: [OPV_Cyrano]\n", encoding="utf-8")
    assert _check_vessel_prefabs(root / "Playfields", {"opv_cyrano"},
                                 "Playfields") == []
    # `SpaceVessels` porte des GROUPES (`OPVFarr`...), pas des prefabs :
    # jamais signale meme s'il n'existe aucun .epb de ce nom
    space = root / "Playfields" / "PfOrbit"
    space.mkdir(parents=True)
    (space / "space_dynamic.yaml").write_text(
        "PlayfieldType: Space\nDroneBaseSetup:\n"
        "        SpaceVessels:\n"
        "          - Name: [OPVFarr]\n", encoding="utf-8")
    assert _check_vessel_prefabs(root / "Playfields", {"opv_cyrano"},
                                 "Playfields") == []


def test_conflict_resource_rule_needs_the_conflict_regime(tmp_path):
    """Vecu 03/12 : sur un scenario vanille (Default Multiplayer), la regle
    « planete sans gisement ET sans Conflict*Mines » produisait une FAUSSE
    erreur (18 playfields). Elle ne vaut qu'apres pass_mine_pois."""
    from core.launch_check import _check_conflict

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "FactionWarfare.ecf").write_text("", encoding="utf-8")
    (conf / "Factions.ecf").write_text("", encoding="utf-8")
    pf = root / "Playfields" / "PfPlanet"
    pf.mkdir(parents=True)
    (pf / "playfield_static.yaml").write_text(
        "PlayfieldType: Planet\nRandomResources:\nPOIs:\n", encoding="utf-8")
    assert [i for i in _check_conflict(root)
            if "AUCUNE ressource" in i.message] == []

    (root / "Prefabs" / "ConflictStarterMine.epb").write_bytes(b"")
    issues = [i for i in _check_conflict(root) if "AUCUNE ressource" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_faction_force_attack_unknown_target_is_warning(tmp_path):
    """Vecu 03/12 : `pass_force_attack` ecrivait `Eden_Defender` (faction
    joueur de RE2) dans Frontier -> « faction with name 'Eden_Defender' not
    found » au demarrage, relation ignoree."""
    from core.config_hygiene import scan_factions_force_attack
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    factions = conf / "Factions.ecf"
    factions.write_text(
        '{ Faction Id: 8, Name: "Alien"\n'
        '  Unfriendly: true\n'
        '  ForceAttack: "Eden_Defender"\n'
        '}\n'
        '{ Faction Id: 1, Name: "Public"\n'
        '  ForceAttack: "Alien"\n'
        '}\n', encoding="utf-8")
    assert [c[2:] for c in scan_factions_force_attack(root)] == [
        ("Alien", "Eden_Defender")]
    issues = [i for i in _check_hygiene(root) if "ForceAttack" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert "Alien->Eden_Defender" in issues[0].message

    factions.write_text(
        '{ Faction Id: 8, Name: "Alien"\n'
        '  ForceAttack: "Public"\n'
        '}\n'
        '{ Faction Id: 1, Name: "Public"\n'
        '}\n', encoding="utf-8")
    assert scan_factions_force_attack(root) == []
    assert [i for i in _check_hygiene(root) if "ForceAttack" in i.message] == []


def test_duplicate_template_output_is_error(tmp_path):
    """Vecu 03/12 : deux templates pour le meme objet sur une station commune
    font lever `ActivatorSettings.BatchBuildDevice` (« same key ») a chaque
    creation de tile entity (capsule de depart)."""
    from core.config_hygiene import scan_template_duplicate_outputs
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    tpl = conf / "Templates.ecf"
    tpl.write_text(
        "{ +Template Name: FuelTankX\n"
        "  CraftTime: 10\n"
        '  Target: "SurvC,AdvC"\n'
        "  { Child Inputs\n    Iron: 1\n  }\n"
        "}\n"
        "{ Template Name: FuelTankX\n"
        "  CraftTime: 10\n"
        '  Target: "AdvC"\n'
        "  { Child Inputs\n    Iron: 2\n  }\n"
        "}\n", encoding="utf-8")
    assert [(c[2], c[3]) for c in scan_template_duplicate_outputs(root)] == [
        ("FuelTankX", ("AdvC",))]
    issues = [i for i in _check_hygiene(root)
              if "template(s) en double" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"
    assert "FuelTankX" in issues[0].message

    # stations DISJOINTES : variantes legitimes, aucun signalement
    tpl.write_text(
        "{ +Template Name: FuelTankX\n"
        "  CraftTime: 10\n"
        '  Target: "SurvC"\n'
        "  { Child Inputs\n    Iron: 1\n  }\n"
        "}\n"
        "{ Template Name: FuelTankX\n"
        "  CraftTime: 10\n"
        '  Target: "AdvC"\n'
        "  { Child Inputs\n    Iron: 2\n  }\n"
        "}\n", encoding="utf-8")
    assert scan_template_duplicate_outputs(root) == []
    assert [i for i in _check_hygiene(root)
            if "template(s) en double" in i.message] == []


def test_is_hunting_inconnu_flaggue(tmp_path):
    """Vecu 09/12 : IsHunting: 100 sur AlienBug03 (espece RE2 sans
    variante de chasse PlanetLife dans le client) -> behavior null,
    NRE JoinDrive a l'entree du playfield. Les especes vanille de
    chasse (Raptor...) ne sont pas flaggees."""
    from core.config_hygiene import scan_is_hunting_inconnu

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "EClassConfig.ecf").write_text(
        "{ Entity Name: AlienBug03\n"        + "  IsHunting: 100\n}\n"
        + "{ Entity Name: Raptor\n"        + "  IsHunting: 100\n}\n", encoding="utf-8")
    issues = scan_is_hunting_inconnu(root, vanille={"Raptor"})
    assert len(issues) == 1 and "AlienBug03" in issues[0][3]


def test_ai_config_keys_validated(tmp_path):
    """Vecu 03/12 (releve moteur) : un `AITask` inconnu leve « AI class not
    found! », un trou coupe les taches suivantes, `AttackableTypes` n'accepte
    que 9 tokens, `Mission` que 3 valeurs — tout le reste est ignore en
    silence."""
    from core.config_hygiene import scan_ai_config
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "EClassConfig.ecf").write_text(
        "{ +Entity Name: TestNpc\n"
        "  AITask-1: ApproachAttack\n"
        "  AITask-3: NotATask\n"
        "  AITarget-1: NotATarget\n"
        "  MovementController: Fly\n"
        "  IsHunting: 100\n"
        "  { Child TargetSensor\n"
        '    AttackableTypes: "Player,Civilian,Trader"\n'
        "  }\n"
        "  { Child MainBehavior\n"
        "    BehaviorName: Behaviors/HiLevelTrees/MainAnimal\n"
        "  }\n"
        "}\n", encoding="utf-8")
    (conf / "BAIConfig.ecf").write_text(
        "{ Element Name: BehaviorPoolPreload\n"
        '  Name: "Behaviors/Other"\n'
        "  Count: 5\n"
        "}\n", encoding="utf-8")
    pf = root / "Playfields" / "PfLegacy"
    pf.mkdir(parents=True)
    (pf / "space_dynamic.yaml").write_text(
        "PlayfieldType: Space\n"
        "DroneBaseSetup:\n"
        "        SpaceVessels:\n"
        "          - Name: [OPV_Cyrano]\n"
        "            Mission: PlanetPatrol\n", encoding="utf-8")

    genres = {g for g, *_r in scan_ai_config(root)}
    assert {"ai_task_unknown", "ai_task_gap", "ai_target_unknown",
            "ai_movement", "ai_attackable", "ai_mission",
            "ai_behavior_pool", "ai_hint_level"} <= genres, genres
    # pool sur un arbre inexistant (vecu 04/12 : Activities/AnimalMeleeAttack)
    connus = {"Behaviors/HiLevelTrees/MainAnimal"}
    genres = {g for g, *_r in scan_ai_config(root, behavior_names=connus)}
    assert "ai_behavior_unknown" in genres, genres
    assert [d for g, _f, _l, d in scan_ai_config(root, behavior_names=connus)
            if g == "ai_behavior_unknown"] == ["Behaviors/Other"]
    issues = [i for i in _check_hygiene(root)
              if i.check == "hygiene" and (
                  "AITask" in i.message or "AITarget" in i.message
                  or "AttackableTypes" in i.message or "BAIConfig" in i.message
                  or "MovementController" in i.message
                  or "Mission inconnue" in i.message
                  or "hors Hints" in i.message)]
    erreurs = [i for i in issues if i.severity == "error"]
    assert len(erreurs) == 2                 # AITask + AITarget inconnus
    assert all(i.fix for i in issues)


def test_poi_group_blueprint_needs_a_named_prefab(tmp_path):
    """Vecu 03/12 : `BA_EmptyPlane.epb` existe mais son en-tete `Name` est
    vide — le moteur logue « Blueprint with filename ... not found » et
    ignore le groupe."""
    from core.config_hygiene import scan_poi_group_blueprints
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    (root / "Prefabs" / "_PoiGroupsConfig.yaml").write_text(
        "PoiGroups:\n"
        "    - GroupName: G1\n"
        "      Filters:\n"
        "          BlueprintFileNames: [ Missing ]\n"
        "    - GroupName: G2\n"
        "      Filters:\n"
        "          BlueprintFileNames: [ Junk ]\n", encoding="utf-8")
    (root / "Prefabs" / "Junk.epb").write_bytes(b"not an epb")
    assert [(c[2], c[3]) for c in scan_poi_group_blueprints(root)] == [
        ("G1", "Missing"), ("G2", "Junk")]
    issues = [i for i in _check_hygiene(root)
              if "blueprint(s) de groupe" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error"


def test_pda_dialogue_missing_is_an_error(tmp_path):
    """Un `CompletedMessage: dlg;X|` (ou un `Check: DialogOption` -> `Names:`)
    de nos chapitres `pda_FL*` sans bloc dans Dialogues.ecf : la mission se
    valide dans le vide, sans choix ni epilogue, et le log n'en dit rien.
    Vecu 23/11 (arc « La Ligne de Front »)."""
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Dialogues.ecf").write_text(
        "{ +Dialogue Name: FL1_Call\n"
        "  Output: dialogue_FL1Call\n"
        "}\n", encoding="utf-8")
    chapitre = (
        "Chapters:\n"
        "  - ChapterTitle: pda_FL1Title\n"
        "    Category: SoloMission\n"
        "    StartMessage: dlg;FL1_Call|\n"
        "    Tasks:\n"
        "      - TaskTitle: pda_FL1T1\n"
        "        Actions:\n"
        "          - ActionTitle: pda_FL1A1\n"
        "            Check: DialogOption\n"
        "            Names:\n"
        "              - FL1_Call\n"
        "    CompletedMessage: dlg;FL1_Filed|\n"
        "Creator: \"Test\"\n")
    (pda / "PDA.yaml").write_text(chapitre, encoding="utf-8")
    issues = [i for i in _errors(run_launch_checks(root, ""))
              if "dialogues" in i.message or "introuvable" in i.message]
    assert len(issues) == 1, issues
    assert "FL1_Filed" in issues[0].message and "FL1_Call" not in issues[0].message

    (conf / "Dialogues.ecf").write_text(
        "{ +Dialogue Name: FL1_Call\n"
        "  Output: dialogue_FL1Call\n"
        "}\n"
        "{ +Dialogue Name: FL1_Filed\n"
        "  Output: dialogue_FL1Filed\n"
        "}\n", encoding="utf-8")
    assert [i for i in _errors(run_launch_checks(root, ""))
            if "introuvable" in i.message] == []


def test_unknown_chapter_key_is_an_error(tmp_path):
    """Une cle inconnue au niveau chapitre fait jeter tout le PDA par
    YamlDotNet : "No or incomplete PDA data", PDA vide. Vecu 23/11 avec
    OnActivatePlayfieldOps (couvert par le controle des cles de tache) ; ici
    une faute de frappe quelconque, que le schema doit refuser aussi."""
    root = _build_scenario(tmp_path)
    pda = root / 'Extras' / 'PDA'
    pda.mkdir(parents=True)
    (pda / 'PDA.yaml').write_text(
        'Chapters:' + chr(10) +
        '  - ChapterTitle: pda_FL1Title' + chr(10) +
        '    Category: SoloMission' + chr(10) +
        '    PlayfieldsTypes:' + chr(10) +
        '      - Space' + chr(10) +
        'Creator: "Test"' + chr(10), encoding='utf-8')
    issues = [i for i in _errors(run_launch_checks(root, ''))
              if 'inconnue' in i.message and 'chapitre' in i.message]
    assert len(issues) == 1, issues
    assert 'PlayfieldsTypes' in issues[0].message


def test_proximity_activation_with_chapter_dialogue_is_an_error(tmp_path):
    """Un chapitre active par `NearPoi` qui ouvre un `StartMessage: dlg;`
    rejoue le dialogue a chaque evaluation du check : en jeu il se rouvre en
    boucle des qu'on le ferme et qu'on bouge (vecu 23/11)."""
    root = _build_scenario(tmp_path)
    pda = root / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: pda_FL1Title\n"
        "    Category: SoloMission\n"
        "    StartMessage: dlg;FL1_Call|\n"
        "    ChapterActivation:\n"
        "      - Check: NearPoi\n"
        "        Names:\n"
        "          - ConflictStarterMine\n"
        "    Tasks:\n"
        "      - TaskTitle: pda_FL1T1\n"
        "        Actions:\n"
        "          - ActionTitle: pda_FL1A1\n"
        "            Check: WaitAction\n"
        "            Amount: 1\n"
        "Creator: \"Test\"\n", encoding="utf-8")
    issues = [i for i in _errors(run_launch_checks(root, ""))
              if "proximite" in i.message]
    assert len(issues) == 1, issues
    assert "pda_FL1Title" in issues[0].message

    (pda / "PDA.yaml").write_text(
        "Chapters:\n"
        "  - ChapterTitle: pda_FL1Title\n"
        "    Category: SoloMission\n"
        "    Tasks:\n"
        "      - TaskTitle: pda_FL1T1\n"
        "        Actions:\n"
        "          - ActionTitle: pda_FL1A1\n"
        "            Check: NearPoi\n"
        "            Names:\n"
        "              - ConflictStarterMine\n"
        "Creator: \"Test\"\n", encoding="utf-8")
    assert [i for i in _errors(run_launch_checks(root, ""))
            if "proximite" in i.message] == []


def test_template_without_crafttime_or_with_negative_input_is_error(tmp_path):
    """Chargeur de Templates (OutlineFactory.JoinComponent) : un template sans
    `CraftTime` fait jeter le chargeur (« Template must have a CraftTime
    property. ») et une quantite d'ingredient negative aussi (« Template's
    input item 'X' count cannot be negative ») : la boucle avorte et TOUS les
    templates suivants sont perdus. Messages releves dans le decompile du
    moteur (24/11) ; le corpus du scenario actuel n'en contient aucun
    (384 templates, 0 sans CraftTime, 0 quantite negative)."""
    from core.engine_loaders import run_engine_loader_checks
    root = tmp_path / "scenario"
    conf = root / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: IronIngot\n}\n"
        "{ +Item Id: 2, Name: CopperIngot\n}\n", encoding="utf-8")
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 3, Name: SteelPlate\n}\n", encoding="utf-8")
    (conf / "Templates.ecf").write_text(
        "{ +Template Name: SteelPlate\n"            # sans CraftTime
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        "{ +Template Name: CopperIngot\n"           # quantite negative
        "  CraftTime: 5\n  { Child Inputs\n    SteelPlate: -2\n  }\n}\n"
        "{ +Template Name: IronIngot\n"             # sain
        "  CraftTime: 5\n  { Child Inputs\n    CopperIngot: 4\n  }\n}\n",
        encoding="utf-8")
    issues = [i for i in run_engine_loader_checks(root, "")
              if "(chargeur templates)" in i.message]
    assert len(issues) == 2, [i.message for i in issues]
    assert {i.severity for i in issues} == {"error"}
    craft = next(i for i in issues if "CraftTime" in i.message)
    neg = next(i for i in issues if "negative" in i.message)
    assert "SteelPlate" in craft.message and "IronIngot" not in craft.message
    assert "CopperIngot" in neg.message and "'SteelPlate'" in neg.message

    # variante saine : les trois templates valides -> plus aucun signalement
    (conf / "Templates.ecf").write_text(
        "{ +Template Name: SteelPlate\n"
        "  CraftTime: 5\n  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        "{ +Template Name: CopperIngot\n"
        "  CraftTime: 5\n  { Child Inputs\n    SteelPlate: 2\n  }\n}\n",
        encoding="utf-8")
    assert [i for i in run_engine_loader_checks(root, "")
            if "(chargeur templates)" in i.message] == []


def test_decon_feuille_detecte(tmp_path, monkeypatch):
    """Vecu 25/11 : semantique DeconOverride verifiee dans le moteur
    (SymbolService.CleanActivator + en-tete vanilla) — un template sans
    `Continue` dont tous les inputs sont des BaseItem est une "feuille" :
    le deconstructeur rend l'objet LUI-MEME, rendement NUL, aucune erreur
    au log. Pareil pour `Stop` et pour un template sans inputs."""
    from core import config_hygiene
    # le filtre "terrain" lit le jeu installe via BASE_CONFIG : sur la CI il
    # n'existe pas, donc IronResource (bloc de la fixture) etait signale a
    # tort (echec CI 28/11). On pointe BASE_CONFIG sur un BlocksConfig
    # temporaire qui declare IronResource terrain (Id <= 255) : hermetique.
    base = tmp_path / "Base" / "Configuration"
    base.mkdir(parents=True)
    (base / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 14, Name: IronResource\n}\n", encoding="utf-8")
    monkeypatch.setattr(config_hygiene, "BASE_CONFIG", str(base))
    from core.config_hygiene import scan_decon_feuilles
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: IronIngot\n}\n", encoding="utf-8")
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 10, Name: BlocSain\n}\n"
        "{ +Block Id: 11, Name: BlocFeuille\n}\n"
        "{ +Block Id: 12, Name: BlocStop\n}\n"
        "{ +Block Id: 13, Name: BlocVide\n}\n"
        "{ +Block Id: 14, Name: IronResource\n}\n", encoding="utf-8")
    (conf / "Templates.ecf").write_text(
        # terminal volontaire : BaseItem -> jamais signale
        "{ +Template Name: IronIngot\n"
        "  CraftTime: 5\n  BaseItem: true\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        # sain : Continue pose -> decompose
        "{ +Template Name: BlocSain\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    IronIngot: 2\n  }\n}\n"
        # feuille : sans Continue, tous inputs BaseItem
        "{ +Template Name: BlocFeuille\n"
        "  CraftTime: 5\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        # stop explicite
        "{ +Template Name: BlocStop\n"
        "  CraftTime: 5\n  DeconOverride: Stop\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        # sans aucun input
        "{ +Template Name: BlocVide\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n  }\n}\n"
        # recette gratuite vanilla : feuille ACCEPTEE, non signalee
        "{ +Template Name: BlocLibre\n"
        "  CraftTime: 5\n  Target: SuitC\n"
        "  { Child Inputs\n  }\n}\n"
        # bloc terrain vanilla (hors perimetre) : non signale ici
        "{ +Template Name: IronResource\n"
        "  CraftTime: 5\n  DeconOverride: Stop\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n",
        encoding="utf-8")
    res = scan_decon_feuilles(tmp_path)
    assert sorted(res) == [("BlocFeuille", "feuille"), ("BlocStop", "stop"),
                           ("BlocVide", "vide")], res   # IronResource = terrain

    # reparation : Continue sur la feuille -> plus aucun signalement
    (conf / "Templates.ecf").write_text(
        "{ +Template Name: IronIngot\n"
        "  CraftTime: 5\n  BaseItem: true\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        "{ +Template Name: BlocSain\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    IronIngot: 2\n  }\n}\n"
        "{ +Template Name: BlocFeuille\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n",
        encoding="utf-8")
    assert scan_decon_feuilles(tmp_path) == []


def test_decon_feuille_via_check_hygiene(tmp_path):
    """Cablage : le scan apparait dans _check_hygiene en severity warning."""
    from core.launch_check import _check_hygiene
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: IronIngot\n}\n", encoding="utf-8")
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 11, Name: BlocFeuille\n}\n", encoding="utf-8")
    (conf / "Templates.ecf").write_text(
        "{ +Template Name: IronIngot\n"
        "  CraftTime: 5\n  BaseItem: true\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n"
        "{ +Template Name: BlocFeuille\n"
        "  CraftTime: 5\n"
        "  { Child Inputs\n    IronIngot: 1\n  }\n}\n",
        encoding="utf-8")
    issues = [i for i in _check_hygiene(tmp_path) if "deconstructible" in i.message]
    assert len(issues) == 1, [i.message for i in issues]
    assert issues[0].severity == "warning"
    assert "BlocFeuille" in issues[0].message


def test_decon_cycle_detecte(tmp_path):
    """Vecu 25/11 soir : une BOUCLE de decomposition (CrushedStone ->
    RockDust -> CrushedStone apres retrait des BaseItem) fait boucler la
    recursion du deconstructeur -> stack overflow -> le client crash
    nativement SANS MESSAGE des qu'un objet de la boucle est deconstruit.
    Le scan doit detecter la boucle AVANT le jeu (severity error)."""
    from core.config_hygiene import scan_decon_cycles
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Templates.ecf").write_text(
        # boucle : Pierre -> Poussiere -> Pierre
        "{ +Template Name: Pierre\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    Poussiere: 3\n  }\n}\n"
        "{ +Template Name: Poussiere\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    Pierre: 1\n  }\n}\n"
        # chaine saine : Planche -> Buche (BaseItem = terminateur)
        "{ +Template Name: Buche\n"
        "  CraftTime: 5\n  BaseItem: true\n"
        "  { Child Inputs\n    Pierre: 1\n  }\n}\n"
        "{ +Template Name: Planche\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    Buche: 1\n  }\n}\n",
        encoding="utf-8")
    res = scan_decon_cycles(tmp_path)
    assert len(res) == 1, res
    assert res[0][0][0] == "Pierre" and res[0][0][-1] == "Pierre"

    # reparation : la boucle est cassee (Poussiere sans inputs de retour)
    (conf / "Templates.ecf").write_text(
        "{ +Template Name: Pierre\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    Poussiere: 3\n  }\n}\n"
        "{ +Template Name: Poussiere\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n  }\n}\n"
        "{ +Template Name: Buche\n"
        "  CraftTime: 5\n  BaseItem: true\n"
        "  { Child Inputs\n    Pierre: 1\n  }\n}\n"
        "{ +Template Name: Planche\n"
        "  CraftTime: 5\n  DeconOverride: Continue\n"
        "  { Child Inputs\n    Buche: 1\n  }\n}\n",
        encoding="utf-8")
    assert scan_decon_cycles(tmp_path) == []


def test_base_attack_stability_amplifiers_are_warned(tmp_path):
    """Vecu 08/12 : « ArgumentNullException ... key » en boucle pendant une
    attaque de base (bug de recyclage des cibles IA). Deux amplificateurs
    scenario : une cible partagee entre allies (`FriendAlertRadius`, defaut
    moteur 0) et des transports d'attaque a 4 points (7 transports et 35
    soldats a prix 30, contre 1 et 2 en vanille). Les transports Zirax a
    1 point sont la valeur vanille : toleree."""
    _build_scenario(tmp_path)
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "EClassConfig.ecf").write_text(
        "{ +Entity Name: ZiraxMinigun, Ref: AlienTemplateBAI\n"
        "  { Child AlertSensor\n"
        "    NoiseMaxDistance: 65\n"
        "    FriendAlertRadius: 25\n"
        "    FriendAlertProbability: 0.7\n"
        "  }\n"
        "}\n", encoding="utf-8")
    (conf / "FactionWarfare.ecf").write_text(
        "{ Element Name: Unit\n"
        "  Faction: Wastelanders\n"
        "  Category: TroopTransportWastelandersSmall\n"
        "  CommandPointsLvl1: 4\n"
        "}\n"
        "{ Element Name: Unit\n"
        "  Faction: Zirax\n"
        "  Category: TroopTransport\n"
        "  CommandPointsLvl1: 1\n"
        "}\n", encoding="utf-8")
    res = scan_base_attack_stability(tmp_path)
    assert [d for _f, _l, d in res] == [
        "ZiraxMinigun: FriendAlert 25",
        "TroopTransportWastelandersSmall: CommandPointsLvl1 4 (vanille 16)"]
    issues = [i for i in run_launch_checks(tmp_path, "")
              if "amplificateur" in i.message]
    assert len(issues) == 1
    assert issues[0].severity == "warning"
    assert "FriendAlert 25" in issues[0].message

    (conf / "EClassConfig.ecf").write_text(
        "{ +Entity Name: ZiraxMinigun, Ref: AlienTemplateBAI\n"
        "  { Child AlertSensor\n"
        "    NoiseMaxDistance: 65\n"
        "  }\n"
        "}\n", encoding="utf-8")
    (conf / "FactionWarfare.ecf").write_text(
        "{ Element Name: Unit\n"
        "  Category: TroopTransportWastelandersSmall\n"
        "  CommandPointsLvl1: 16\n"
        "}\n", encoding="utf-8")
    assert scan_base_attack_stability(tmp_path) == []
    assert [i for i in run_launch_checks(tmp_path, "")
            if "amplificateur" in i.message] == []


def test_loot_references_must_exist_and_vary(tmp_path):
    """Vecu 12/11 : 57 classes de civils partageaient un conteneur de 3
    entrees avec Count 1. Le scan doit refuser une reference cassee et
    signaler un conteneur partage trop pauvre."""
    _build_scenario(tmp_path)
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: SteelPlate\n}\n"
        "{ +Item Id: 2, Name: Bandages\n}\n"
        "{ Block Name: PosterTest\n}\n", encoding="utf-8")
    (conf / "LootGroups.ecf").write_text(
        "{ +LootGroup Name: Meds\n"
        '  Count: "1"\n'
        '  Item_0: Bandages, param1: "1,2", param2: 0.5\n'
        "}\n", encoding="utf-8")
    (conf / "Containers.ecf").write_text(
        "{ +Container Id: 10\n"
        "  Count: 3\n"
        "  { Child Items\n"
        '    Name_0: SteelPlate, param1: 0.5, param2: "1,2"\n'
        "    Name_1: PosterTest, param1: 0.1, param2: 1\n"
        "    Group_0: Meds, param1: 0.3\n"
        "  }\n"
        "}\n", encoding="utf-8")
    ents = "".join(
        "{ +Entity Name: E%d\n  LootListOnDeath: 10\n}\n" % i
        for i in range(11))
    (conf / "EClassConfig.ecf").write_text(ents, encoding="utf-8")

    assert scan_loot_references(tmp_path) == []

    # groupe et item inconnus, conteneur absent, conteneur trop pauvre
    (conf / "Containers.ecf").write_text(
        "{ +Container Id: 10\n"
        "  Count: 1\n"
        "  { Child Items\n"
        '    Name_0: SteelPlate, param1: 1, param2: "1,2"\n'
        "    Name_1: GhostItem, param1: 0.5, param2: 1\n"
        "    Group_0: MissingGroup, param1: 0.3\n"
        "  }\n"
        "}\n", encoding="utf-8")
    (conf / "EClassConfig.ecf").write_text(
        ents.replace("LootListOnDeath: 10", "LootListOnDeath: 99", 1),
        encoding="utf-8")
    res = scan_loot_references(tmp_path)
    text = "\n".join(m for _s, _p, m, _f in res)
    assert any("MissingGroup" in m for m in [r[2] for r in res])
    assert any("GhostItem" in m for m in [r[2] for r in res])
    assert any("LootListOnDeath: 99" in m for m in [r[2] for r in res])
    assert any(s == "warning" and "repetitif" in m for s, _p, m, _f in res)
    issues = [i for i in run_launch_checks(tmp_path, "")
              if "LootGroup" in i.message or "GhostItem" in i.message
              or "repetitif" in i.message or "LootListOnDeath: 99" in i.message]
    assert len(issues) >= 4

    # un groupe COMMENTE n'existe pas pour le moteur : vecu 07/12 avec
    # PistolAmmo, reference par 6 conteneurs -> crash au demarrage.
    (conf / "Containers.ecf").write_text(
        "{ +Container Id: 10\n"
        "  Count: 3\n"
        "  { Child Items\n"
        '    Name_0: SteelPlate, param1: 0.5, param2: "1,2"\n'
        "    Group_0: Meds, param1: 0.3\n"
        "  }\n"
        "}\n", encoding="utf-8")
    (conf / "EClassConfig.ecf").write_text(ents, encoding="utf-8")
    (conf / "LootGroups.ecf").write_text(
        "# { +LootGroup Name: Meds\n"
        '#   Count: "1"\n'
        "# }\n", encoding="utf-8")
    res = scan_loot_references(tmp_path)
    assert any("'Meds'" in m for _s, _p, m, _f in res)
    assert any(i.severity == "error" and "'Meds'" in i.message
               for i in run_launch_checks(tmp_path, ""))


def test_prefab_lootlist_must_exist_and_not_be_poor(tmp_path):
    """Vecu 07/12 : les conteneurs de prefabs passent par le `LootList` du
    bloc. Un LootList absent ne crash pas au boot dedie mais le conteneur
    est vide ; un Count 1 ne donne qu'une pile. Le scan doit couvrir les
    deux, sans signaler les tables internes Progenitor (91/93)."""
    _build_scenario(tmp_path)
    conf = tmp_path / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: SteelPlate\n}\n"
        "{ +Item Id: 2, Name: Bandages\n}\n", encoding="utf-8")
    (conf / "LootGroups.ecf").write_text(
        "{ +LootGroup Name: empty\n}\n"
        "{ +LootGroup Name: Meds\n"
        '  Count: "1"\n'
        '  Item_0: Bandages, param1: "1,2", param2: 0.5\n'
        "}\n", encoding="utf-8")
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 1, Name: ChestMissing\n  LootList: 5\n}\n"
        "{ +Block Id: 2, Name: ChestEmpty\n  LootList: 6\n}\n"
        "{ +Block Id: 3, Name: ChestPoor\n  LootList: 7\n}\n"
        "{ +Block Id: 4, Name: ChestChild, Ref: ChestPoor\n}\n"
        "{ +Block Id: 5, Name: ChestInternal\n  LootList: 91\n}\n",
        encoding="utf-8")
    (conf / "Containers.ecf").write_text(
        "{ +Container Id: 6\n"
        "  Count: 1\n"
        "  { Child Items\n"
        "    Group_0: empty\n"
        "  }\n"
        "}\n"
        "{ +Container Id: 7\n"
        "  Count: 1\n"
        "  { Child Items\n"
        '    Name_0: SteelPlate, param1: 0.5, param2: 1\n'
        '    Name_1: Bandages, param1: 0.5, param2: 1\n'
        "  }\n"
        "}\n", encoding="utf-8")
    res = scan_loot_references(tmp_path)
    msgs = [m for _s, _p, m, _f in res]
    assert any("LootList: 5" in m for m in msgs)
    assert any("LootList 6" in m and "vide" in m for m in msgs)
    assert any("LootList 7" in m and "Count 1" in m for m in msgs)
    assert any("ChestChild" in m for m in msgs)
    assert not any("91" in m for m in msgs)
    issues = [i for i in run_launch_checks(tmp_path, "")
              if "LootList" in i.message]
    assert len(issues) >= 3


def test_planetvessels_accepts_group_names(tmp_path):
    """Vecu 07/12 : un groupe de vaisseaux (OPVUCHT4) peut etre pose dans
    PlanetVessels. Le controle doit l'accepter s'il est declare, et
    signaler un nom inconnu."""
    from core.launch_check import _check_vessel_prefabs
    pf = tmp_path / "Playfields" / "Pf"
    pf.mkdir(parents=True)
    (pf / "playfield_static.yaml").write_text(
        "    PlanetVessels:\n"
        "        - Name: OPVUCHT4\n", encoding="utf-8")
    root = tmp_path / "Playfields"
    assert _check_vessel_prefabs(root, {"opvucht4"}, "Playfields") == []
    issues = _check_vessel_prefabs(root, set(), "Playfields")
    assert len(issues) == 1 and "OPVUCHT4" in issues[0].message


def test_spawn_resource_without_spec_is_warned(tmp_path):
    """Vecu 11/12 : `RandomResources` vide, les POI portent encore
    `SpawnResource` -> le moteur logue « No specification of random resource
    'X' » et ne pose AUCUN gisement. Une spec `CountMinMax: [ 0, 0 ]` fait
    taire l'alerte sans rien poser (max = 0)."""
    from core.config_hygiene import scan_resource_spawn_specs
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    pf = root / "Playfields" / "TestPlanet"
    pf.mkdir(parents=True)
    yaml_texte = """RandomResources:
    - Name: CrushedStoneResource
      CountMinMax: [ 40, 50 ]
    - Name: IronResource
      CountMinMax: [ 0, 0 ]
POIs:
    - GroupName: G1
      SpawnResource: ["IronResource:1-1", "CopperResource:1-3"]
"""
    (pf / "playfield_static.yaml").write_text(yaml_texte, encoding="utf-8")
    rel = str(Path("Playfields") / "TestPlanet" / "playfield_static.yaml")
    assert scan_resource_spawn_specs(root) == [(rel, 8, "CopperResource")]
    issues = [i for i in _check_hygiene(root) if "SpawnResource" in i.message]
    assert len(issues) == 1 and issues[0].severity == "warning"
    assert issues[0].fix


def test_furnace_input_collision_is_an_error(tmp_path):
    """Vecu 11/12 : la map d'auto-conversion du four est un dictionnaire
    `entree -> sortie` (DeployIcon, Dictionary.Add) : deux templates Furn a
    entree unique + BaseItem sur la meme entree = exception au premier
    contact avec un four. Les entrees distinctes passent, meme a sortie
    identique (stations disjointes)."""
    from core.config_hygiene import scan_furnace_input_collisions
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    (root / "Content" / "Configuration").mkdir(parents=True)
    (root / "Content" / "Configuration" / "Templates.ecf").write_text(
        """{ +Template Name: IronOre
  BaseItem: true
  CraftTime: 5
  Target: "Furn"
  { Child Inputs
    RocheFerreuse: 15
  }
}
{ +Template Name: CopperOre
  BaseItem: true
  CraftTime: 5
  Target: "Furn"
  { Child Inputs
    RocheFerreuse: 15
  }
}
{ +Template Name: GoldOre
  BaseItem: true
  CraftTime: 5
  Target: "Furn"
  { Child Inputs
    RocheDoree: 15
  }
}
""", encoding="utf-8")
    rel = str(Path("Content") / "Configuration" / "Templates.ecf")
    r = scan_furnace_input_collisions(root)
    # la ligne vise le DEUXIEME template (le premier doublon detecte)
    assert r == [(rel, 9, "RocheFerreuse", ("IronOre", "CopperOre"))]
    issues = [i for i in _check_hygiene(root) if "collision(s) d'ENTREE" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error" and issues[0].fix
def test_pda_chapter_duplicate_is_an_error(tmp_path):
    """Vecu 11/12 : un chapitre PDA insere en double -> le chargeur PDA
    construit un dictionnaire par titre de chapitre et `Dictionary.Add`
    leve au chargement du scenario (crash « An item with the same key »).
    Les TaskTitle en double, eux, sont toleres (46 dans la vanilla)."""
    from core.config_hygiene import scan_pda_chapter_doublons
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Extras" / "PDA"
    d.mkdir(parents=True)
    nl_reel = chr(10)
    lignes = [
        "Chapters:",
        "  - ChapterTitle: pda_A",
        "    Category: SoloMission",
        "  - ChapterTitle: pda_A",
        "    Category: SoloMission",
        "  - ChapterTitle: pda_B",
        "    Category: SoloMission",
    ]
    (d / "PDA.yaml").write_text(nl_reel.join(lignes), encoding="utf-8")
    rel = str(Path("Extras") / "PDA" / "PDA.yaml")
    r = scan_pda_chapter_doublons(root)
    assert len(r) == 1 and r[0][2] == "pda_A"
    issues = [i for i in _check_hygiene(root) if "chapitre(s) PDA en DOUBLE" in i.message]
    assert len(issues) == 1 and issues[0].severity == "error" and issues[0].fix


def test_pda_action_contract_flags_dead_actions(tmp_path):
    """Vecu 12/12 (quete des artefacts de Frontier-FR, 6 lancements perdus) :
    le client 1.20.1 retire du PDA un chapitre dont une action n'a pas de
    Description, fait un NRE a chaque evenement d'inventaire sur un
    `InventoryContainsCountOfItem` sans Names, et ne fait jamais progresser
    un `ItemsPickedUp` porteux de Names. Multi-Types = bruit au log seulement
    (le tutoriel vanille l'utilise) : avertissement."""
    from core.config_hygiene import scan_pda_action_contract
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Extras" / "PDA"
    d.mkdir(parents=True)
    sain = [
        "Chapters:",
        "  - ChapterTitle: pda_OK",             # pattern vanille pda_OeWKKCG
        "    Category: SoloMission",
        "    Tasks:",
        "      - TaskTitle: pda_OK_T",
        "        Actions:",
        "          - ActionTitle: pda_OK_A1",
        "            Description: pda_OK_D1",
        "            Check: InventoryContainsCountOfItem",
        "            Names:",
        "              - Player",
        "            Types:",
        "              - Steak",
        "          - ActionTitle: pda_OK_A2",    # ItemsPickedUp sans Names
        "            Description: pda_OK_D2",
        "            Check: ItemsPickedUp",
        "            Types:",
        "              - IronOre",
    ]
    casses = [
        "  - ChapterTitle: pda_KO",
        "    Category: SoloMission",
        "    ChapterActivation:",
        "      - Check: InventoryContainsCountOfItem",
        "        Names:",
        "          - Player",
        "        Types:",
        "          - Steak",
        "          - Egg",
        "    Tasks:",
        "      - TaskTitle: pda_KO_T",
        "        Actions:",
        "          - ActionTitle: pda_KO_A1",
        "            Check: ItemsPickedUp",
        "            Description: pda_KO_D1",
        "            Names:",
        "              - Player",
        "          - ActionTitle: pda_KO_A2",
        "            Description: pda_KO_D2",
        "            Check: InventoryContainsCountOfItem",
        "            Types:",
        "              - Steak",
        "          - ActionTitle: pda_KO_A3",
        "            Check: Signal",
    ]
    (d / "PDA.yaml").write_text(chr(10).join(sain), encoding="utf-8")
    assert scan_pda_action_contract(root) == []

    (d / "PDA.yaml").write_text(chr(10).join(sain + casses), encoding="utf-8")

    def ligne(texte):                      # numero de ligne dans le fichier
        return len(sain) + casses.index(texte) + 1

    r = scan_pda_action_contract(root)
    assert [(c[1], c[2], c[4]) for c in r] == [
        (ligne("          - ActionTitle: pda_KO_A1"), "pda_KO_A1", "error"),
        (ligne("          - ActionTitle: pda_KO_A2"), "pda_KO_A2", "error"),
        (ligne("          - ActionTitle: pda_KO_A3"), "pda_KO_A3", "error"),
        (ligne("      - Check: InventoryContainsCountOfItem"),
         "InventoryContainsCountOfItem", "warning"),
    ]
    assert [c[3].split(" (")[0] for c in r] == [
        "ItemsPickedUp avec Names",
        "InventoryContainsCountOfItem sans Names",
        "sans Description",
        "InventoryContainsCountOfItem avec 2 Types : « Cannot create ... "
        "action » au log a chaque activation"]
    issues = _check_hygiene(root)
    mortes = [i for i in issues if "PDA MORTE" in i.message]
    assert (len(mortes), mortes[0].severity, bool(mortes[0].fix)) == (1, "error", True)
    bruit = [i for i in issues if "multi-Types" in i.message]
    assert (len(bruit), bruit[0].severity) == (1, "warning")


def test_pda_csv_missing_keys_are_errors(tmp_path):
    """Vecu 12/12 (Frontier-FR) : 66 cles de la quete des artefacts manquaient
    au PDA.csv — le PDA affiche la cle brute (`pda_Archev_T1`), sans aucune
    erreur au log. Les titres bruts du PDA vanille ne sont pas des cles."""
    from core.config_hygiene import scan_pda_csv_cles
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Extras" / "PDA"
    d.mkdir(parents=True)
    nl = chr(10)
    (d / "PDA.yaml").write_text(nl.join([
        "Chapters:",
        "  - ChapterTitle: pda_A",
        "    Description: pda_A_D",
        "    Tasks:",
        "      - TaskTitle: pda_A_T",
        "        Actions:",
        "          - ActionTitle: pda_A_Act",
        "            Description: pda_A_Act_D",
        "  - ChapterTitle: AlienParasite",       # titre brut (FAQ vanille)
        "    Description: descAlienParasite",
        "    Tasks: []",
    ]), encoding="utf-8")
    complet = ["KEY,English,Deutsch,Français",
               "# archives-terre-frontier,,,,,,,,,,,,,,,,,",
               "pda_A,Mission,,Mission", "pda_A_D,Text,,Texte",
               "pda_A_T,Task,,Tache", "pda_A_Act,Act,,Act",
               "pda_A_Act_D,Text,,Texte"]
    (d / "PDA.csv").write_text(nl.join(complet), encoding="utf-8")
    assert scan_pda_csv_cles(root, base_config=tmp_path / "sans_vanille") == []

    (d / "PDA.csv").write_text(nl.join(complet[:5]), encoding="utf-8")
    r = scan_pda_csv_cles(root, base_config=tmp_path / "sans_vanille")
    assert [(c[1], c[2]) for c in r] == [(7, "pda_A_Act"), (8, "pda_A_Act_D")]
    issues = [i for i in _check_hygiene(root) if "absente(s) du CSV" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "error", True)


def _ply_etat(chapitre: int, taches: dict) -> bytes:
    """Un ChapterState tel que le client l'ecrit (versions 10 / 3 / 7)."""
    import struct

    chapitre -= 2 ** 32 if chapitre >= 2 ** 31 else 0     # int32 signe
    action = (lambda a: bytes([7]) + struct.pack("<ii", a, 0) + bytes([0])
              + struct.pack("<i", 0) + bytes([0, 0])
              + struct.pack("<if", -1, 0.0) + bytes([0]))
    corps = (bytes([10]) + struct.pack("<i", chapitre) + bytes([0])
             + struct.pack("<hQ", 0, 0) + bytes([0])
             + struct.pack("<i", len(taches)))
    for tid, actions in taches.items():
        corps += (bytes([3]) + struct.pack("<ii", tid, len(actions))
                  + b"".join(action(a) for a in actions) + bytes([0, 0]))
    return corps + bytes([0])            # dataOverrides : null (ReadDict)


def test_pda_saved_state_stale_is_an_error(tmp_path):
    """Vecu 12/12 (quete des artefacts, 6 lancements perdus) : le moteur
    cherche l'etat d'une tache ou d'une action par le hash de son TITRE et
    reutilise celui du `.ply` du joueur — un titre change = « No ActionState
    found ... -- PDA updated? » puis NRE a chaque chargement. La sauvegarde
    charge aussi SA copie du PDA, pas celle du scenario."""
    from core.config_hygiene import _fnv1a, scan_pda_saved_state
    from core.launch_check import check_save_pda

    root = _build_scenario(tmp_path)
    d = root / "Extras" / "PDA"
    d.mkdir(parents=True)
    (d / "PDA.yaml").write_text(chr(10).join([
        "Creator: Eleon Game Studios",
        "Chapters:",
        "  - ChapterTitle: pda_A",
        "    Category: SoloMission",
        "    Tasks:",
        "      - TaskTitle: pda_A_T1",
        "        Actions:",
        "          - ActionTitle: pda_A_T1_A1",
        "            Description: pda_A_T1_A1_D",
        "      - TaskTitle: pda_A_T2",
        "        Actions:",
        "          - ActionTitle: pda_A_T2_A1",
        "            Description: pda_A_T2_A1_D",
        "  - ChapterTitle: pda_B",
        "    Category: SoloMission",
    ]), encoding="utf-8")
    chap = (_fnv1a("Eleon Game Studios") + 3 * _fnv1a("pda_A")) & 0xFFFFFFFF
    save = tmp_path / "save"
    ply = save / "Players" / "7656119.ply"
    ply.parent.mkdir(parents=True)
    bruit = bytes(range(1, 80))           # octets 0x0A parasites autour de l'etat

    # sain : l'etat porte tout ce que la definition declare (+ une action en trop)
    ply.write_bytes(bruit + _ply_etat(chap, {
        _fnv1a("pda_A_T1"): {_fnv1a("pda_A_T1_A1"), 12345},
        _fnv1a("pda_A_T2"): {_fnv1a("pda_A_T2_A1")}}) + bruit)
    assert scan_pda_saved_state(d / "PDA.yaml", ply) == []
    assert check_save_pda(root, save) == []

    # obsolete : tache 1 renommee, tache 2 avec une action de plus
    ply.write_bytes(bruit + _ply_etat(chap, {
        _fnv1a("pda_Ancienne"): {_fnv1a("pda_A_T1_A1")},
        _fnv1a("pda_A_T2"): set()}) + bruit)
    assert scan_pda_saved_state(d / "PDA.yaml", ply) == [
        ("pda_A", "pda_A_T1", "", "tache absente de l'etat du joueur"),
        ("pda_A", "pda_A_T2", "pda_A_T2_A1",
         "1 action(s) absente(s) de l'etat du joueur")]
    issues = check_save_pda(root, save)
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "error", True)

    # la sauvegarde charge SA copie du PDA : differente du scenario
    (save / "PDA").mkdir()
    (save / "PDA" / "PDA.yaml").write_bytes(
        (d / "PDA.yaml").read_bytes() + b"# une difference")
    assert sorted(i.severity for i in check_save_pda(root, save)) == [
        "error", "warning"]

    # .ply vide ou illisible : aucun constat, pas d'exception
    ply.write_bytes(b"")
    assert [i.severity for i in check_save_pda(root, save)] == ["warning"]


def test_pda_task_display_warns_overloaded_tasks(tmp_path):
    """Vecu 12/12 (Frontier-FR) : 22 actions dans une tache = 22 lignes dans
    le suivi HUD. Le client 1.20.1 n'y imprime que les actions a DisplayTitle
    vrai : avertissement au-dela de la plus grande tache du PDA vanille (10)."""
    from core.config_hygiene import scan_pda_task_display
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Extras" / "PDA"
    d.mkdir(parents=True)
    nl = chr(10)

    def tache(nom, n, **props):
        l = [f"      - TaskTitle: {nom}", "        Actions:"]
        for i in range(n):
            l += [f"          - ActionTitle: {nom}_A{i}",
                  f"            Description: {nom}_D{i}"]
            l += [f"            {k}: {v}" for k, v in props.items()]
        return l

    sain = ["Chapters:", "  - ChapterTitle: pda_OK", "    Tasks:"] + \
        tache("pda_OK_T", 10)                                    # au seuil
    masquee = ["  - ChapterTitle: pda_MASQ", "    Tasks:"] + \
        tache("pda_MASQ_T", 30, DisplayTitle="false")            # 0 ligne
    (d / "PDA.yaml").write_text(nl.join(sain + masquee), encoding="utf-8")
    assert scan_pda_task_display(root) == []

    lourd = ["  - ChapterTitle: pda_LOURD", "    Tasks:"] + \
        tache("pda_LOURD_T", 22)
    (d / "PDA.yaml").write_text(nl.join(sain + masquee + lourd),
                                encoding="utf-8")
    assert scan_pda_task_display(root) == [
        (str(Path("Extras/PDA/PDA.yaml")), len(sain + masquee) + 3,
         "pda_LOURD_T", 22)]
    issues = [i for i in _check_hygiene(root) if "sur le HUD" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "warning", True)


def test_dialogues_localisation_manquante(tmp_path):
    """Vecu 13/12 : les textes de dialogue sont des cles resolues par
    langue via Dialogues.csv — une cle sans ligne CSV (ou sans les 4
    langues) s'affiche brute en jeu pour une langue au moins."""
    from core.config_hygiene import scan_dialogues_localisation
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Content" / "Configuration"
    d.mkdir(parents=True)
    nl = chr(10)
    entete = nl.join([
        "KEY,English,Deutsch,Français,Italiano,Spanish,",
        "Portuguese (Euro),Portuguese (Brazil),Polish,Russian,",
        "Japanese,Chinese (simplified),Chinese (traditional),",
        "Korean,Turkish,Greek,Dutch,Vietnamese"])
    (d / "Dialogues.ecf").write_text(nl.join([
        "{ +Dialogue Name: Frontier_Test",
        "  NPCName: fa_app_npc",
        "  Output: fa_absente",
        "  Option_1: fc_incomplete",
        "}"]), encoding="utf-8")
    # cas fautif : CSV absent -> TOUTES les cles s'affichent brutes
    r = scan_dialogues_localisation(root)
    assert [(x[1], x[3]) for x in r] == [
        ("fa_absente", "absente de Dialogues.csv"),
        ("fa_app_npc", "absente de Dialogues.csv"),
        ("fc_incomplete", "absente de Dialogues.csv")]
    issues = [i for i in _check_hygiene(root) if "Dialogues.csv" in i.path]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "error", True)

    # cas sain : les deux cles avec les 4 langues remplies
    (d / "Dialogues.csv").write_text(nl.join([
        entete,
        'fa_app_npc,Workshop console,Werkstatt-Konsole,Console d atelier,'
        ',,,,,Консоль мастерской,,,,,,,,,,',
        'fa_absente,Texte EN,Texte DE,Texte FR,,,,,,Текст,,,,,,,,,,',
        'fc_incomplete,Other EN,Other DE,Other FR,,,,,,Другой,,,,,,,,,,',
    ]), encoding="utf-8")
    assert scan_dialogues_localisation(root) == []
    issues = [i for i in _check_hygiene(root) if "Dialogues.csv" in i.path]
    assert issues == []


def test_dialogue_option_cap_is_flagged(tmp_path):
    """Vecu 12/12 : le menu de dialogue n'affiche que les 12 premieres options ;
    la 13e (prime des archives) n'est jamais apparue, sans erreur. Seuls les
    dialogues prefixes Frontier sont controles (le PDA vanille en a un a 17)."""
    from core.config_hygiene import scan_dialogue_option_cap
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Content" / "Configuration"
    d.mkdir(parents=True)
    nl = chr(10)

    def dlg(nom, n):
        l = [f"{{ +Dialogue Name: {nom}", '  Output: "x"']
        l += [f'  Option_{i}: "choix {i}"' for i in range(1, n + 1)]
        return l + ["}"]

    sain = dlg("Frontier_Menu", 12)                 # au seuil : rien
    vanilla = dlg("FM_Vanille", 17)                  # hors prefixe : ignore
    lourd = dlg("Frontier_Trop", 13)                 # une de trop
    (d / "Dialogues.ecf").write_text(
        nl.join(sain + vanilla + lourd), encoding="utf-8")
    r = scan_dialogue_option_cap(root)
    assert [(x[2], x[3]) for x in r] == [("Frontier_Trop", 13)]
    issues = [i for i in _check_hygiene(root) if "12 premiere" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "warning", True)


def test_dialogue_script_security_setcontent(tmp_path):
    """1.21 : IContainer.SetContent n'est plus dans l'API de script des
    dialogues ; le moteur rejette l'assemblage compile (etat + connectes).
    RemoveItems et AddItems (redirige) restent autorises."""
    from core.config_hygiene import scan_dialogue_script_security
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Content" / "Configuration"
    d.mkdir(parents=True)
    nl = chr(10)
    sain = nl.join([
        "{ +Dialogue Name: Dialogue_Sain",
        '  Functions: "int F(IContainer c, int id) { '
        'c.RemoveItems(id, 1); return c.AddItems(id, 1); }"',
        "}",
    ])
    fautif = nl.join([
        "{ +Dialogue Name: Dialogue_Refuse",
        '  Functions: "void G(IContainer c, List<ItemStack> l) { '
        'c.SetContent(l); }"',
        "}",
    ])
    (d / "Dialogues.ecf").write_text(sain + nl + fautif, encoding="utf-8")
    r = scan_dialogue_script_security(root)
    assert [(x[0], x[1]) for x in r] == [("Dialogue_Refuse", "setcontent")]
    issues = [i for i in _check_hygiene(root)
              if "politique de securite" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "error", True)


def test_status_effect_references_manquantes(tmp_path):
    """Vecu 13/12 (serums de combat) : un Buff consomme, une cure Debuff
    ou une reference interne (OnExpired, Mutex, Actions: buff()) qui ne
    designe pas un bloc { StatusEffect Name: ... } est ignore
    silencieusement — le buff ne s'applique jamais, sans erreur au log."""
    from core.config_hygiene import scan_status_effect_references
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Content" / "Configuration"
    d.mkdir(parents=True)
    nl = chr(10)
    effets = nl.join([
        "{ StatusEffect Name: Fire",
        "  Duration: 3",
        "  OnExpired: \"Fantome\"",
        "}",
        "{ StatusEffect Name: PoisonFood",
        "  Duration: 10",
        "}"])
    items = nl.join([
        "{ +Item Id: 1, Name: TestSoin, Ref: FoodTemplate",
        "  { Child 0",
        "    Class: Eat",
        "    Buff: \"Fire\"",
        "    Debuff: PoisonFood, display: EffectiveAgainst",
        "  }",
        "}",
        "{ +Item Id: 2, Name: TestCasse, Ref: FoodTemplate",
        "  { Child 0",
        "    Class: Eat",
        "    Buff: \"Frontier_Inexistant\"",
        "  }",
        "}"])

    # cas fautif : Buff inexistant + OnExpired inexistant
    (d / "StatusEffects.ecf").write_text(effets, encoding="utf-8")
    (d / "ItemsConfig.ecf").write_text(items, encoding="utf-8")
    r = scan_status_effect_references(root)
    assert [(x[0], x[2], x[3]) for x in r] == [
        ("ItemsConfig.ecf", "Frontier_Inexistant", "Buff"),
        ("StatusEffects.ecf", "Fantome", "OnExpired")]
    issues = [i for i in _check_hygiene(root)
              if "status effect inexistant" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "warning", True)

    # cas sain : toutes les references pointent un effet defini
    (d / "StatusEffects.ecf").write_text(
        nl.join(l for l in effets.split(nl) if "OnExpired" not in l),
        encoding="utf-8")
    (d / "ItemsConfig.ecf").write_text(
        items.replace('Buff: "Frontier_Inexistant"', 'Buff: "Fire"'),
        encoding="utf-8")
    assert scan_status_effect_references(root) == []
    assert [i for i in _check_hygiene(root)
            if "status effect inexistant" in i.message] == []


def test_status_effect_modify_contract(tmp_path):
    """Vecu 13/12 (serums, crash au lancement) : l'en-tete documente de
    StatusEffects.ecf nomme la cle « MaxModify » qui n'existe pas cote
    moteur — le resolveur jette « Modify must have a ModifyMaxValue or
    Value property! », avorte la lecture du fichier et tous les effets
    definis APRES le bloc fautif deviennent « Unknown temp effect ». La
    vraie cle est ModifyMaxValue (enum Flat|Factor, la doc dit Float)."""
    from core.config_hygiene import scan_status_effect_modify_contract
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Content" / "Configuration"
    d.mkdir(parents=True)
    nl = chr(10)
    effets = nl.join([
        "{ StatusEffect Name: Fire",
        "  Duration: 3",
        "}",
        "{ StatusEffect Name: Frontier_SerumCombat",
        "  Duration: 900",
        "  { Child Modify0",
        "    Stat: \"health\"",
        "    MaxModify: 1.25",
        "    NumberOperationType: Factor",
        "  }",
        "}",
        "{ StatusEffect Name: Frontier_SerumRegen",
        "  Duration: 901",
        "  { Child Modify0",
        "    Stat: \"health\"",
        "    Amount: 1",
        "    Rate: 1",
        "  }",
        "}",
        "{ StatusEffect Name: Frontier_SerumVitesse",
        "  Duration: 900",
        "  { Child Modify0",
        "    Stat: \"speedmodifier\"",
        "    SetValue: \"1.5\"",
        "    Type: speedmodifier",
        "  }",
        "}"])

    # cas fautif : le child MaxModify fait avorter la lecture
    (d / "StatusEffects.ecf").write_text(effets, encoding="utf-8")
    r = scan_status_effect_modify_contract(root)
    assert [(x[1], "MaxModify" in x[2]) for x in r] == [
        ("Frontier_SerumCombat", True)]
    issues = [i for i in _check_hygiene(root) if "ModifyMaxValue" in i.message
              and "property" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "error", True)

    # cas sain : la vraie cle ModifyMaxValue (+ Factor), Amount (regen),
    # SetValue (vitesse)
    (d / "StatusEffects.ecf").write_text(
        effets.replace("MaxModify: 1.25", "ModifyMaxValue: 1.25"),
        encoding="utf-8")
    assert scan_status_effect_modify_contract(root) == []
    assert [i for i in _check_hygiene(root) if "property" in i.message] == []


def test_item_name_localisation_manquante(tmp_path):
    """Vecu 13/12 : les 69 licences marchands affichaient leur cle brute
    (« Frontier_Licence_X ») dans l'inventaire — la cle `...info` existait,
    la cle du NOM non. Le jeu resout le nom de l'objet par sa cle dans
    Extras/Localization.csv ; le fichier du scenario recouvre celui du jeu."""
    from core.config_hygiene import scan_item_name_localisation
    from core.launch_check import _check_hygiene

    root = _build_scenario(tmp_path)
    d = root / "Content" / "Configuration"
    d.mkdir(parents=True)
    nl = chr(10)
    (d / "ItemsConfig.ecf").write_text(nl.join([
        "{ +Item Id: 1, Name: VanillaGun, Ref: FoodTemplate",
        "  ShowUser: Yes",
        "}",
        "{ +Item Id: 900, Name: Frontier_Licence_Forger, Ref: FoodTemplate",
        "  ShowUser: Yes",
        "  Info: Frontier_Licence_Forgerinfo, display: true",
        "}",
        "{ +Item Id: 901, Name: Frontier_AmmoCachee, Ref: FoodTemplate",
        "  ShowUser: No",
        "}"]), encoding="utf-8")
    (root / "Extras").mkdir(parents=True, exist_ok=True)
    (root / "Extras" / "Localization.csv").write_text(nl.join([
        "KEY,English,Deutsch,Français,Italiano,Spanish,Portuguese (Euro),"
        "Portuguese (Brazil),Polish,Russian,Japanese,Chinese (simplified),"
        "Chinese (traditional),Korean,Turkish,Greek,Dutch,Vietnamese",
        'Frontier_Licence_Forgerinfo,Licence of Forger,Lizenz,Lizenz,'
        ',,,,,,,,,,,,,',
    ]), encoding="utf-8")
    vanille = tmp_path / "vanilla"
    (vanille / "Configuration").mkdir(parents=True)
    (vanille / "Configuration" / "ItemsConfig.ecf").write_text(
        "{ +Item Id: 1, Name: VanillaGun, Ref: FoodTemplate" + nl + "}",
        encoding="utf-8")

    r = scan_item_name_localisation(root, str(vanille))
    # seul l'item visible sans nom remonte ; l'item cache est ignore
    assert [(x[2], x[3]) for x in r] == [("Frontier_Licence_Forger",
                                          "absente")]
    issues = [i for i in _check_hygiene(root, str(vanille))
              if "sans nom localise" in i.message]
    assert (len(issues), issues[0].severity, bool(issues[0].fix)) == (
        1, "warning", True)

    # cas sain : la cle de nom existe avec les 4 langues
    (root / "Extras" / "Localization.csv").write_text(nl.join([
        "KEY,English,Deutsch,Français,Italiano,Spanish,Portuguese (Euro),"
        "Portuguese (Brazil),Polish,Russian,Japanese,Chinese (simplified),"
        "Chinese (traditional),Korean,Turkish,Greek,Dutch,Vietnamese",
        'Frontier_Licence_Forger,Trading licence,Lizenz,Licence,'
        ',,,,,Лицензия,,,,,,,,',
    ]), encoding="utf-8")
    assert scan_item_name_localisation(root, str(vanille)) == []


def test_bundle_prefab_with_missing_material_is_a_warning(tmp_path, monkeypatch):
    """Vecu 13/12 : deux materiaux Unity construits sous le MEME NOM — le
    second EFFACE le premier, deja reference par un prefab ; l'emplacement
    reste vide et la piece ne se dessine pas (tige du ble des baies
    hydroponiques). Ni le build Unity ni le jeu ne le disent : seule la
    lecture du bundle livre le montre. Seuls les bundles DU SCENARIO sont
    lus (models2 du jeu : 3,7 Go)."""
    from core import unity_bundles
    from core.config_hygiene import scan_bundle_prefab_materials
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"
    bundles = root / "SharedData" / "Content" / "Bundles"
    bundles.mkdir(parents=True)
    (bundles / "mesmodeles").write_bytes(b"UnityFS")     # contenu : lecteur simule
    (conf / "BlocksConfig.ecf").write_text(
        "{ +Block Id: 700, Name: Cuve\n"
        "  Model: @mesmodeles/Cuve\n"
        "}\n"
        "{ +Block Id: 701, Name: CuveMure\n"
        "  Model: @mesmodeles/CuveMure\n"
        "}\n"
        "{ +Block Id: 702, Name: CuveVide\n"
        "  Model: @models2/Entities/Vide\n"            # bundle du JEU : jamais ouvert
        "}\n", encoding="utf-8")
    monkeypatch.setattr(unity_bundles, "unitypy_available", lambda: True)
    lus = {}

    def lecture(bundle, prefabs):
        lus.update(prefabs=prefabs)
        return {"Cuve": 0, "CuveMure": 2}

    monkeypatch.setattr(unity_bundles, "materiaux_manquants", lecture)
    assert scan_bundle_prefab_materials(root) == [
        ("CuveMure", 4, "prefab CuveMure : 2 materiau(s) absent(s)")]
    assert lus["prefabs"] == {"Cuve", "CuveMure"}
    fautifs = [i for i in _check_hygiene(root) if "materiau absent" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"
    assert "CuveMure" in fautifs[0].message and fautifs[0].fix

    # cas sain ; puis dependance optionnelle absente : le scan ne rend rien
    monkeypatch.setattr(unity_bundles, "materiaux_manquants",
                        lambda bundle, prefabs: {"Cuve": 0, "CuveMure": 0})
    assert scan_bundle_prefab_materials(root) == []
    assert not [i for i in _check_hygiene(root) if "materiau absent" in i.message]
    monkeypatch.setattr(unity_bundles, "unitypy_available", lambda: False)
    assert scan_bundle_prefab_materials(root) == []


def test_cristaux_semis_non_craftables(tmp_path):
    """Vecu 14/12 (baies hydroponiques Frontier) : les graines de cristal
    orange et droite se plantaient sur un plot pour 1-2 minerais — inutile
    et un contournement de la baie pentaxid. Leur recette est CONSERVEE
    mais neutralisee (`Target: ""`, exactement le choix de RE2 sur ces
    deux graines) ; le controle verifie qu'elles le restent : une retouche
    perdue les rendrait recraftables au constructeur sans bruit."""
    from core.config_hygiene import scan_cristaux_semis
    from core.launch_check import _check_hygiene

    root = _ecf_scenario(tmp_path)
    conf = root / "Content" / "Configuration"

    def ecrire(cible_orange):
        (conf / "Templates.ecf").write_text(
            '{ +Template Name: CrystalsPyramidBlueStage1\n'
            '  Target: "FoodP"\n'
            '  { Child Inputs\n'
            '    PentaxidElement: 25\n'
            '  }\n'
            '}\n'
            '{ +Template Name: CrystalsPyramidOrangeStage1\n'
            f'  Target: {cible_orange}\n'
            '  { Child Inputs\n'
            '    PentaxidElement: 45\n'
            '  }\n'
            '}\n'
            '{ +Template Name: AutreTemplate\n'
            '  Target: FoodP\n'
            '}\n', encoding="utf-8")

    # cas sain : recette conservee, Target vide partout
    ecrire('""')
    assert scan_cristaux_semis(root) == []
    assert not [i for i in _check_hygiene(root) if "cristal" in i.message]

    # une graine redevenue craftable : avertissement qui la nomme
    ecrire('"FoodP"')
    assert scan_cristaux_semis(root) == [
        ("CrystalsPyramidOrangeStage1", 7, 'Target: "FoodP"')]
    fautifs = [i for i in _check_hygiene(root) if "cristal" in i.message]
    assert len(fautifs) == 1 and fautifs[0].severity == "warning"
    assert "CrystalsPyramidOrangeStage1" in fautifs[0].message and fautifs[0].fix

    # scenario sans Templates.ecf : rien
    (conf / "Templates.ecf").unlink()
    assert scan_cristaux_semis(root) == []

