"""Tests de l'injection « front visible », PHASE 3 du plan de retention
(tools/_frontier_front.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import _frontier_front as ff  # noqa: E402

from core.csv_handler import parse_csv_text  # noqa: E402
from core.yamllite.parser import parse_yaml_text  # noqa: E402

PDA_YAML = """Creator: test
Chapters:
  - ChapterTitle: pda_AAA1111
    Category: SoloMission
    Activatable: Always
    Visibility: Always
    Tasks:
      - TaskTitle: pda_BBB2222
        Actions:
          - ActionTitle: pda_CCC3333
            Check: WaitAction
            Amount: 1
"""

PDA_CSV = (
    "KEY,English,Deutsch,Français\n"
    "pda_AAA1111,Solo missions,Solo-Missionen,Missions solo\n"
)


@pytest.fixture
def scenario(tmp_path):
    """PDA minimal + les cibles que l'outil verifie avant d'ecrire."""
    pda = tmp_path / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(PDA_YAML, encoding="utf-8")
    (pda / "PDA.csv").write_text(PDA_CSV, encoding="utf-8")
    cfg = tmp_path / "Content" / "Configuration"
    cfg.mkdir(parents=True)
    (cfg / "EClassConfig.ecf").write_text(
        "{ +Entity Name: DroneSmallFast01Minigun, Ref: X\n", encoding="utf-8")
    (cfg / "Factions.ecf").write_text(
        "".join(f'{{ Faction Id: 1, Name: "{s["tenu"]}"\n' for s in ff.SECTEURS),
        encoding="utf-8")
    for s in ff.SECTEURS:
        dossier = tmp_path / "Playfields" / s["dossier"]
        dossier.mkdir(parents=True)
        (dossier / "playfield_static.yaml").write_text(
            "POIs:\n    Random:\n"
            + "".join(f"        - GroupName: {p}\n" for p in ff.pois(s)),
            encoding="utf-8")
    return tmp_path


def _run(monkeypatch, scenario, *flags):
    argv = ["_frontier_front.py", "--scenario", str(scenario), *flags]
    monkeypatch.setattr(sys, "argv", argv)
    return ff.main()


def _yaml(scenario):
    return (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")


def _bloc(texte: str, cle: str) -> str:
    """Le texte d'un chapitre, de son titre au titre suivant."""
    return texte.split(f"  - ChapterTitle: {cle}\n", 1)[1].split(
        "  - ChapterTitle: ", 1)[0]


def test_dry_run_n_ecrit_rien(monkeypatch, scenario):
    avant = _yaml(scenario)
    assert _run(monkeypatch, scenario) == 0
    assert _yaml(scenario) == avant


def test_apply_ajoute_les_chapitres_et_les_cles(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    assert texte.count("  - ChapterTitle: ") == 1 + 2 * len(ff.SECTEURS)
    # secteur puis offensive, dans l'ordre du systeme
    assert "  - ChapterTitle: pda_FrontOff_Mote\n" in texte.split(
        "  - ChapterTitle: pda_FrontPrise_Mote\n", 1)[1]
    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    keys = [r[0] for r in csv_doc.rows]
    assert len(keys) == len(set(keys)), "cle CSV en double"
    for tok, en, fr in ff.textes():
        assert tok in keys, tok
        row = next(r for r in csv_doc.rows if r[0] == tok)
        assert row[csv_doc.header.index("English")] == en
        assert row[csv_doc.header.index("Français")] == fr


def test_apply_est_idempotent_et_force_reste_identique(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, "--apply") == 0
    apres = _yaml(scenario)
    assert _run(monkeypatch, scenario, "--apply") == 0
    assert _yaml(scenario) == apres
    assert _run(monkeypatch, scenario, "--apply", "--force") == 0
    assert _yaml(scenario) == apres


def test_les_controles_hygiene_sont_muets(monkeypatch, scenario):
    """Chaque scan a ete ajoute apres un PDA vide en jeu (26-28/11) : ce que
    l'outil produit doit les laisser silencieux."""
    from core.config_hygiene import (
        scan_pda_activations, scan_pda_chapter_keys, scan_pda_ops_unquoted,
        scan_pda_sequences, scan_pda_task_keys, scan_pda_task_level_keys)

    assert _run(monkeypatch, scenario, "--apply") == 0
    assert scan_pda_task_level_keys(scenario) == []
    assert scan_pda_chapter_keys(scenario) == []
    assert scan_pda_task_keys(scenario) == []
    assert scan_pda_sequences(scenario) == []
    assert scan_pda_activations(scenario) == []
    assert scan_pda_ops_unquoted(scenario) == []


def test_les_ops_sont_cotees_et_ciblent_le_detenteur(monkeypatch, scenario):
    """Une op nue (`- SpawnDrone: ...`) est un mapping YAML : le YamlDotNet du
    jeu rejette TOUT le PDA (vecu 28/11 sur le contrat de Livraison)."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    for s in ff.SECTEURS:
        tenu = s["tenu"]
        vague = (f"- 'SpawnDrone: {ff.VAGUE}; {ff.DRONE}; NearPlayer; dummy; "
                 f"{tenu};false;false'\n")
        contre = (f"- 'SpawnDrone: {ff.VAGUE_CONTRE}; {ff.DRONE}; NearPlayer; "
                  f"dummy; {tenu};false;false'\n")
        assert vague in _bloc(texte, "pda_FrontOff_" + s["id"])
        assert contre in _bloc(texte, "pda_FrontPrise_" + s["id"])
    # aucune ligne d'op nue : tout item sous un *Ops: est entre apostrophes
    lignes = texte.splitlines()
    for i, ligne in enumerate(lignes):
        if ligne.strip().endswith("Ops:"):
            item = lignes[i + 1].strip()
            assert item.startswith("- '") and item.endswith("'"), item


def test_offensive_activation_manuelle_sans_restriction(monkeypatch,
                                                         scenario):
    """Demande Daflo (29/11) : offensives en activation MANUELLE (« les
    mettre en activation manuel ») — plus de declencheur au coucher du
    soleil, plus aucune restriction de playfield (les deux champs du moteur
    sont pieges). L'activation joue l'annonce radio, la vague tombe DELAI
    secondes plus tard, repetable."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    for s in ff.SECTEURS:
        bloc = _bloc(texte, "pda_FrontOff_" + s["id"])
        assert "ChapterActivation" not in bloc          # activation manuelle
        assert "VisibleOnStartPlayfields" not in bloc   # aucune restriction
        assert "Playfields:" not in bloc
        assert "StartMessage: high;15|pda_FrontOff_" + s["id"] + "_R\n" in bloc
        assert f"Amount: {ff.DELAI}\n" in bloc
        assert "NumRepeats: 999\n" in bloc
        assert f"Group: {ff.GROUP_KEY}\n" in bloc


def test_victoire_locale(monkeypatch, scenario):
    """La PRISE est visible et activable PARTOUT (aucune restriction : les
    deux champs de restriction du moteur se sont averes piegeux, vecu 29/11).
    Le piege de croisement (NearPoi d'un groupe present sur plusieurs
    playfields qui resolvait sur le playfield courant) est neutralise par la
    T0 « voyage » : PlayfieldEntered, coche manuelle pour le cas « active
    deja sur place ». Le spawn de la contre-offensive est DOUBLE (des
    vaisseaux tiers peuvent en tuer une partie, vecu 29/11)."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    for s in ff.SECTEURS:
        bloc = _bloc(texte, "pda_FrontPrise_" + s["id"])
        # T0 : le voyage, seul check sans ambiguite de playfield
        assert ("            Check: PlayfieldEntered\n"
                "            Names:\n"
                f"              - {s['pf']}\n") in bloc
        assert "AllowManualCompletion: true\n" in bloc.split("_T1", 1)[0]
        assert "              - CoreNPC\n" in bloc
        fin = bloc.split("Check: SubjectKilled", 1)[1]
        assert f"Amount: {ff.CONTRE}\n" in fin
        assert "RepeatConditions" not in bloc       # le secteur ne se reprend qu'une fois
        assert "VisibleOnStartPlayfields" not in bloc   # aucune restriction
        assert f"SpawnDrone: {ff.VAGUE_CONTRE}; " in bloc   # spawn double
        assert f"Group: {ff.GROUP_KEY}\n" in bloc
        # les ecrans d'etat « tenu par Y » ont ete supprimes (ils mentaient
        # apres la reprise et melangeaient les infos entre secteurs)
        assert "    Activatable: Never\n" not in bloc


def test_cible_absente_refuse_d_ecriture(monkeypatch, scenario):
    cible = scenario / "Playfields" / ff.SECTEURS[0]["dossier"] / "playfield_static.yaml"
    cible.write_text("POIs:\n    Random:\n", encoding="utf-8")
    avant = _yaml(scenario)
    assert _run(monkeypatch, scenario, "--apply") == 2
    assert _yaml(scenario) == avant
    (scenario / "Content" / "Configuration" / "Factions.ecf").write_text(
        "", encoding="utf-8")
    assert len(ff.cibles_manquantes(scenario)) == 1 + len(ff.SECTEURS)


def test_le_reste_du_fichier_est_intact(monkeypatch, scenario):
    """Le round-trip doit etre byte-identique : seule la fin du fichier bouge."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    assert texte.startswith(PDA_YAML)
    # etat(1) + prise(3) + offensive(2) = 6 taches par secteur, une action chacune
    # prise : etat(1) + prise(4) + offensive(2) = 7 taches par secteur
    assert texte.count("  - TaskTitle:") == 1 + 6 * len(ff.SECTEURS)
    assert texte.count("          - ActionTitle:") == 1 + 6 * len(ff.SECTEURS)


def test_guide_des_secteurs_couvre_les_avant_postes_lointains(monkeypatch,
                                                              scenario):
    """Vecu 29/11 sur Nomad Moon : l'avant-poste Warlord peut spawner a 45 km
    de son ancrage (SpawnPOINearRange: [500, 45000]) mais le guide
    n'apparaissait qu'a 30 km — aucun marqueur, le joueur ne savait pas ou
    aller. Le guide doit couvrir la plus grande portee de spawn."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    for s in ff.SECTEURS:
        bloc = _bloc(texte, "pda_FrontPrise_" + s["id"])
        assert "GuidingDistance: 60000\n" in bloc, s["id"]
        assert "TriggerDistance: 400\n" in bloc
    assert ff.GUIDE_KM >= 45000   # au-dela de la portee de spawn la plus grande


def test_les_textes_disent_ce_que_font_les_chapitres():
    """Vecu 29/11 (audit) : apres la reorganisation « tout manuel, visible
    partout », les descriptions mentaient — les prises annoncaient « sur
    place uniquement, nulle part ailleurs » et les offensives « a la nuit
    tombante ». Un texte doit decrire le chapitre tel qu'il est produit."""
    textes = {cle: (en, fr) for cle, en, fr in ff.textes()}
    for s in ff.SECTEURS:
        i = s["id"]
        _en, fr = textes["pda_Front_" + i + "_D"]
        assert "nulle part ailleurs" not in fr and "sur place uniquement" not in fr
        assert "dès ton arrivée" in fr
        _en, fr = textes["pda_FrontOff_" + i + "_D"]
        assert "nuit tombante" not in fr and "nightfall" not in _en
        assert "activer cette opération lance l'alerte radio" in fr
