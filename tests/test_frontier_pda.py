"""Tests de l'injection du chapitre PDA d'accueil Frontier
(tools/_frontier_pda.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import _frontier_pda as fp  # noqa: E402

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
    pda = tmp_path / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(PDA_YAML, encoding="utf-8")
    (pda / "PDA.csv").write_text(PDA_CSV, encoding="utf-8")
    return tmp_path


def _run(monkeypatch, scenario, apply):
    argv = ["_frontier_pda.py", "--scenario", str(scenario)]
    if apply:
        argv.append("--apply")
    monkeypatch.setattr(sys, "argv", argv)
    return fp.main()


def _chapters(scenario):
    doc = parse_yaml_text((scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8"))
    root = fp.find_chapters_root(doc)
    return [c for c in root.children if getattr(c, "key", None) == "ChapterTitle"]


def test_dry_run_n_ecrit_rien(monkeypatch, scenario):
    avant = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert _run(monkeypatch, scenario, apply=False) == 0
    assert (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8") == avant


def test_apply_ajoute_le_chapitre_et_les_cles(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, apply=True) == 0
    chapters = _chapters(scenario)
    assert len(chapters) == 9  # fixture + Wakeup + Journal + Video + 5 contrats
    assert chapters[-1].value == fp.CONTRATS[-1]["key"]

    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    keys = {r[0] for r in csv_doc.rows}
    for tok, en, fr in (fp.TEXTES + fp.VIDEO_TEXTES + fp.CONTRAT_TEXTES
                        + fp.CONTRAT_TEXTES_EXTRA):
        assert tok in keys
        row = next(r for r in csv_doc.rows if r[0] == tok)
        assert row[csv_doc.header.index("English")] == en
        assert row[csv_doc.header.index("Français")] == fr


def test_apply_est_idempotent(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, apply=True) == 0
    apres = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert _run(monkeypatch, scenario, apply=True) == 0
    assert (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8") == apres
    assert len(_chapters(scenario)) == 9


def test_le_chapitre_genere_passe_le_controle_hygiene(monkeypatch, scenario):
    """Le controle `scan_pda_task_level_keys` doit etre muet sur ce que
    l'outil produit (vecu 26/11 : une `Description` au niveau tache a fait
    jeter tout le PDA au lancement du scenario)."""
    from core.config_hygiene import scan_pda_task_level_keys

    assert _run(monkeypatch, scenario, apply=True) == 0
    assert scan_pda_task_level_keys(scenario) == []


def test_epreuve_de_loyaute_compte_les_kills(monkeypatch, scenario):
    """L'engagement UCH doit se PROUVER : compteur de kills sur les classes
    reellement portees par la garnison du POI (les troupes Epsilon utilisent
    les classes Zirax — EGroupsConfig.ecf)."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert "Check: SubjectKilled" in texte
    bloc = texte.split("Check: SubjectKilled", 1)[1][:300]
    assert "ZiraxMinigun" in bloc and "ZiraxCommander" in bloc
    assert "Amount: 5" in bloc


def test_activation_automatique_est_une_sequence(monkeypatch, scenario):
    """`AutoActivateOnGameStart` ne marche qu'en Tutorial : en SoloMission
    l'activation passe par `ChapterActivation`, qui DOIT etre une sequence
    (« - Check: » a l'indentation 6) — en mapping, YamlDotNet jette tout le
    PDA. On verifie aussi qu'un filet de securite existe pour la nouvelle
    partie (le joueur est deja dans le playfield : aucun « entered »)."""
    from core.config_hygiene import scan_pda_activations, scan_pda_sequences

    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert "    ChapterActivation:\n      - Check: PlayfieldEntered\n" in texte
    assert "      - Check: PlayfieldTypeEntered\n" in texte
    assert "      - Check: PlayerLevelUp\n" in texte
    assert scan_pda_sequences(scenario) == []
    assert scan_pda_activations(scenario) == []
    # l'activation manuelle reste possible si aucun declencheur ne part
    assert "    Activatable: Always\n" in texte


def test_dotation_sur_t1_avant_tout_vehicule(monkeypatch, scenario):
    """La dotation est sur T1 : le joueur coche AU SPAWN, forcement a pied.
    Vecu 2x le 27/11 : remise monté sur hoverbike = drop au sol sous le
    vehicule (le bike n'a aucune soute), item perdu. La regle « WaitAction
    ne remet pas » (56) est peut-etre une contamination de ce bug : le test
    en jeu tranchera."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    tache1 = texte.split("TaskTitle: pda_Frontier_T1", 1)[1].split(
        "TaskTitle: pda_Frontier_T2", 1)[0]
    assert "- Item: ExperimentalSniper" in tache1
    bloc = texte.split("- Item: Experimental30mmRound\n", 1)[1][:40]
    assert "Count: 100" in bloc
    for item, n in (("12.7mmBullet", 100), ("50Caliber", 100),
                    ("EmergencyRations", 10), ("Bandages", 10)):
        bloc = texte.split(f"- Item: {item}\n", 1)[1][:40]
        assert f"Count: {n}" in bloc, item
    # la reputation reste sur T4 (allegeance)
    tache4 = texte.split("TaskTitle: pda_Frontier_T4", 1)[1].split(
        "TaskTitle: pda_Frontier_T5", 1)[0]
    assert "Type: Reputation" in tache4 and "UCH" in tache4


def test_allegeance_imposee_uch(monkeypatch, scenario):
    """Decision 26/11 : la faction est IMPOSEE, pas choisie — le joueur ne
    doit jamais pouvoir prendre une faction hostile par defaut (Zirax...),
    les missions vanille deviendraient injouables."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert "Type: Reputation" in texte
    bloc = texte.split("Type: Reputation", 1)[1][:120]
    assert "- UCH" in bloc and "Count: 150" in bloc


def test_le_reste_du_fichier_est_intact(monkeypatch, scenario):
    """Le round-trip doit etre byte-identique : seule la fin du fichier bouge."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert texte.startswith(PDA_YAML.rstrip("\n"))
    # Chaque chapitre doit avoir une tache ET une action (garde-fou A2/PDA).
    assert texte.count("- ChapterTitle:") == 9
    assert texte.count("- TaskTitle:") == 1 + len(fp.TACHES) + len(fp.DATALOGS) + 1 + len(fp.CONTRATS) + 1
    assert "Check: NearPoi" in texte
    # les checks de proximite DOIVENT porter leur rayon, sinon rien ne se
    # valide quand le joueur arrive (vecu 26/11 en jeu)
    assert "TriggerDistance: 500" in texte and "TriggerDistance: 400" in texte
