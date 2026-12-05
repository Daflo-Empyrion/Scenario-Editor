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

"""Arc « La Ligne de Front » : passe idempotente PDA + dialogues."""
from pathlib import Path

import pytest

PDA_MIN = (
    "Chapters:\n"
    "  - ChapterTitle: pda_old01\n"
    "    Category: FAQ\n"
    "    Description: pda_old02\n"
    "Creator: \"Test\"\n"
)
PDA_CSV_MIN = (
    "KEY,English,Deutsch,Fran\u00e7ais\n"
    "pda_old01,Old title,,\n"
    "pda_old02,Old text,,\n"
)
ECF_MIN = (
    "{ +Dialogue Name: Some_Existing\n"
    "  Output: dialogue_OldOut\n"
    "  Option_1: dialogue_OldOpt\n"
    "  OptionNext_1: End\n"
    "}\n"
)
CSV_MIN = (
    "KEY,English,Deutsch,Fran\u00e7ais\n"
    "dialogue_OldOut,Old output,,\n"
    "dialogue_OldOpt,Old option,,\n"
)


@pytest.fixture(autouse=True)
def _arc_actif(monkeypatch):
    """L'arc est DESACTIVE dans le module (23/11) : les tests qui verifient
    ce qu'il ecrit doivent le rallumer."""
    from core import frontline_arc as fa
    monkeypatch.setattr(fa, "FRONTLINE_ARC", True)


def _scenario(tmp_path) -> Path:
    sc = tmp_path / "FRONTIER-TEST"
    pda = sc / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(PDA_MIN, encoding="utf-8")
    (pda / "PDA.csv").write_text(PDA_CSV_MIN, encoding="utf-8")
    conf = sc / "Content" / "Configuration"
    conf.mkdir(parents=True)
    (conf / "Dialogues.ecf").write_text(ECF_MIN, encoding="utf-8", newline="\n")
    (conf / "Dialogues.csv").write_text(CSV_MIN, encoding="utf-8", newline="\n")
    # ancrages exiges par la passe (groupes ecrits par les passes de conflit)
    pf = sc / "Playfields" / "PfTest"
    pf.mkdir(parents=True)
    (pf / "playfield_static.yaml").write_text(
        "POIs:\n    Random:\n"
        "      - GroupName: ConflictStarterMine\n"
        "      - GroupName: ConflictZiraxBases\n", encoding="utf-8")
    return sc


def test_chapters_added_once(tmp_path):
    """14 chapitres poses, branches en Visibility: Never, CSV en colonne
    francaise, 2e passage = 0 edition."""
    from core import frontline_arc as fa
    sc = _scenario(tmp_path)
    rep = fa.pass_frontline_arc(sc, apply=True)
    assert rep["files"] == 2 and rep["edits"] > 0, rep

    yaml_txt = (sc / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert yaml_txt.count("  - ChapterTitle: pda_FL") == len(fa.MISSIONS)
    attendus = sum(1 for ms in fa.MISSIONS
                   if ms.get("visibility") == "Never")
    assert yaml_txt.count("Visibility: Never") == attendus
    assert "ChapterActivation:" not in yaml_txt     # aucune activation: chainage pur
    assert "Check: NearPoi" in yaml_txt             # taches de deplacement
    assert "Group: pda_FLGroup" in yaml_txt
    assert "StartMessage: dlg;FL1_Call|" in yaml_txt
    assert "CompletedMessage: dlg;FL2_Choice|" in yaml_txt
    assert "ActivateChapterOnCompletion: pda_FL2Title" in yaml_txt
    assert "OnActivatePlayfieldOps:" in yaml_txt
    assert "- 'SpawnDrone: 3; DroneSmallFast01Minigun; NearPlayer'" in yaml_txt

    csv_txt = (sc / "Extras" / "PDA" / "PDA.csv").read_text("utf-8")
    ligne = next(l for l in csv_txt.splitlines()
                 if l.startswith("pda_FL1Title,"))
    assert ligne.split(",")[3] == "La Ligne de Front I : premier despatch"
    ligne = next(l for l in csv_txt.splitlines()
                 if l.startswith("pda_FLGroup,"))
    assert ligne.split(",")[3].startswith("[c][fbff00]La Ligne de Front")

    assert fa.pass_frontline_arc(sc, apply=True)["edits"] == 0


def test_anchor_groups_required(tmp_path):
    """Vecu 03/12 : la passe conflit peut s'arreter (prefab manquant) ; sans
    ses groupes, les `NearPoi` des missions ne se declenchent jamais — la
    passe doit refuser d'ecrire des chapitres morts."""
    from core import frontline_arc as fa
    sc = _scenario(tmp_path)
    (sc / "Playfields" / "PfTest" / "playfield_static.yaml").write_text(
        "POIs:\n    Random: []\n", encoding="utf-8")
    rep = fa.pass_frontline_arc(sc, apply=True)
    assert rep["edits"] == 0
    assert "ancrages absents" in " ".join(rep["details"])
    assert "pda_FL" not in (sc / "Extras" / "PDA" / "PDA.yaml").read_text(
        "utf-8")


def test_dialogues_added_once(tmp_path):
    """22 blocs FL_* ajoutes dans Dialogues.ecf, un jeton CSV par texte,
    aucune cible d'option orpheline, 2e passage = 0."""
    from core import frontline_arc as fa
    sc = _scenario(tmp_path)
    rep = fa.pass_frontline_dialogues(sc, apply=True)
    assert rep["files"] == 2 and rep["edits"] > 0, rep

    ecf = (sc / "Content" / "Configuration" / "Dialogues.ecf").read_text("utf-8")
    assert ecf.count("{ +Dialogue Name: ") == len(fa.DIALOGUES) + 1
    assert "{ +Dialogue Name: Some_Existing" in ecf            # contenu garde
    for d in fa.DIALOGUES:
        assert "  Output: " + d["text"] in ecf, d["name"]
    # aucune cible d'option orpheline
    noms = {d["name"] for d in fa.DIALOGUES}
    for d in fa.DIALOGUES:
        for o in d["options"]:
            assert o["next"] == "End" or o["next"] in noms, (d["name"], o)

    csv_txt = (sc / "Content" / "Configuration" / "Dialogues.csv").read_text("utf-8")
    for cle in fa.DIALOGUE_TEXTS:
        assert cle + "," in csv_txt, cle
    ligne = next(l for l in csv_txt.splitlines()
                 if l.startswith("dialogue_FL1CallOpt1,"))
    assert ligne.split(",")[3] == "J'écoute."

    assert fa.pass_frontline_dialogues(sc, apply=True)["edits"] == 0


def test_disabling_the_arc_removes_everything(tmp_path):
    """Arc coupe : chapitres, lignes PDA et dialogues retires ; le contenu
    d'origine reste intact."""
    from core import frontline_arc as fa
    sc = _scenario(tmp_path)
    fa.pass_frontline_arc(sc, apply=True)
    fa.pass_frontline_dialogues(sc, apply=True)
    fa.FRONTLINE_ARC = False
    try:
        assert fa.pass_frontline_arc(sc, apply=True)["edits"] > 0
        assert fa.pass_frontline_dialogues(sc, apply=True)["edits"] > 0
        yaml_txt = (sc / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
        assert "pda_FL" not in yaml_txt
        assert yaml_txt.count("  - ChapterTitle: ") == 1
        ecf = (sc / "Content" / "Configuration" / "Dialogues.ecf").read_text("utf-8")
        assert "FL_" not in ecf and "Some_Existing" in ecf
        pda_csv = (sc / "Extras" / "PDA" / "PDA.csv").read_text("utf-8")
        assert "pda_FL" not in pda_csv
        dlg_csv = (sc / "Content" / "Configuration" / "Dialogues.csv").read_text("utf-8")
        assert "dialogue_FL" not in dlg_csv
        assert "dialogue_OldOut" in dlg_csv
        # idempotent une fois retire
        assert fa.pass_frontline_arc(sc, apply=True)["edits"] == 0
    finally:
        fa.FRONTLINE_ARC = True


def test_every_dialogue_reference_exists():
    """Garde-fou de contenu : tout StartMessage/CompletedMessage de nos
    chapitres cite un bloc de DIALOGUES, et tout jeton de texte a une ligne
    EN+FR."""
    from core import frontline_arc as fa
    noms = {d["name"] for d in fa.DIALOGUES}
    for ms in fa.MISSIONS:
        for cle in ("start_dialogue", "done_dialogue"):
            if ms.get(cle):
                assert ms[cle] in noms, (ms["id"], cle, ms[cle])
        for t in ms.get("tasks") or ():
            if t.get("start_dialogue"):
                assert t["start_dialogue"] in noms
    for cle, (en, fr) in fa.DIALOGUE_TEXTS.items():
        assert en and fr, cle
    cles = [c for c, _e, _f in fa._dialogue_rows()]
    assert len(cles) == len(set(cles))


def test_anchor_names_are_conflict_pools():
    """Les ancrages ne doivent citer que des groupes ecrits par la passe
    conflit, sinon la mission est morte sur un monde sans cible."""
    from core import frontline_arc as fa
    autorise = set(fa.STARTER_MINE) | set(fa.ZIRAX_BASE) | set(fa.FACTION_MINES)
    for ms in fa.MISSIONS:
        act = ms.get("activation") or {}
        if act.get("check") in ("NearPoi", "BlockDestroyed"):
            for nom in act.get("names") or ():
                assert nom in autorise, (ms["id"], nom)
        for t in ms.get("tasks") or ():
            for a in t.get("actions") or ():
                if a.get("check") in ("NearPoi", "BlockDestroyed"):
                    for nom in a.get("names") or ():
                        assert nom in autorise, (ms["id"], nom)


def test_generated_chapters_pass_the_pda_hygiene_scans(tmp_path):
    """Vecu 23/11 : `OnActivatePlayfieldOps` ecrit sous le chapitre a fait
    jeter TOUT le PDA par YamlDotNet (« Property ... not found on type
    'Eleon.Pda.ChapterData' ») — PDA vide en jeu. Les deux scans doivent
    rester muets sur ce que produit la passe."""
    from core import frontline_arc as fa
    from core.config_hygiene import (scan_pda_chapter_keys,
                                     scan_pda_missing_dialogues,
                                     scan_pda_task_keys)
    sc = _scenario(tmp_path)
    fa.pass_frontline_arc(sc, apply=True)
    fa.pass_frontline_dialogues(sc, apply=True)
    assert scan_pda_task_keys(sc) == []
    assert scan_pda_chapter_keys(sc) == []
    assert scan_pda_missing_dialogues(sc) == []


def test_chapter_keys_exist_in_the_pda_schema():
    """Chaque cle de premier niveau produite existe sur `ChapterData` dans
    `core/pda/schema.py` (une cle inconnue vide tout le PDA)."""
    from core import frontline_arc as fa
    from core.mission_arc import _chapter
    from core.pda.schema import CHAPTER_FIELDS, CHAPTER_STRUCTURE_KEYS
    connues = {f.key for f in CHAPTER_FIELDS} | set(CHAPTER_STRUCTURE_KEYS)
    for ms in fa.MISSIONS:
        for ligne in _chapter(ms).splitlines():
            strip = ligne.strip()
            if not strip or strip.startswith("#") or not strip.endswith(":"):
                continue
            if len(ligne) - len(ligne.lstrip()) != 4:      # niveau chapitre
                continue
            assert strip[:-1] in connues, (ms["id"], strip[:-1])


def test_no_proximity_activation_with_chapter_dialogue():
    """Vecu 23/11 (en jeu) : un chapitre dont l'activation `NearPoi` ouvre un
    `StartMessage: dlg;` rejoue le dialogue a CHAQUE evaluation du check tant
    que le joueur reste dans le rayon — fermer le dialogue et bouger le
    rouvre en boucle. L'appel doit passer par un chapitre-palier sans
    dialogue (FL1A), qui chaine la mission."""
    from core import frontline_arc as fa
    proches = ("NearPoi", "NearUnit", "NearResource")
    for ms in fa.MISSIONS:
        act = ms.get("activation") or {}
        if act.get("check") in proches:
            assert not ms.get("start_dialogue"), ms["id"]
            assert not ms.get("done_dialogue"), ms["id"]


def test_missions_form_one_linear_chain():
    """Une seule chaine lineaire : chaque chapitre debloque ET active le
    suivant, et toutes les missions restent listees (`Visibility: Always`)
    pour que les taches soient visibles PENDANT le jeu — `WhenRewarded`
    n'affiche un chapitre qu'une fois celui-ci termine (verifie dans le
    code du jeu, 23/11)."""
    from core import frontline_arc as fa
    assert fa.MISSIONS[0]["id"] == "FL1"
    for ms in fa.MISSIONS:
        assert ms.get("visibility") == "Always", ms["id"]
    assert not fa.MISSIONS[0].get("activation")      # aucun declencheur de proximite
    for courante, suivante in zip(fa.MISSIONS, fa.MISSIONS[1:]):
        attendu = "pda_%sTitle" % suivante["id"]
        assert courante.get("prereq") == attendu, courante["id"]
        assert courante.get("activate_next") == attendu, courante["id"]
    assert not fa.MISSIONS[-1].get("activate_next")
