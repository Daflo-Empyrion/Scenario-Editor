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


VERRUES_YAML = PDA_YAML + """  - ChapterTitle: pda_84uGe00
    Category: FAQ
    Activatable: ByLevel
    Visibility: Always
  - ChapterTitle: pda_Gia00Ge
    Category: SoloMission
    Activatable: Always
    Visibility: WhenChecked
  - ChapterTitle: pda_Gia00Ge
    Category: FAQ
    Activatable: Always
    Visibility: Always
  - ChapterTitle: pda_FaqLegit
    Category: FAQ
    Activatable: Always
    Visibility: Always
"""


def _faq(c):
    return any(k.key == "Category" and k.value == "FAQ" for k in c.children)


def _visib(c):
    return next(k.value for k in c.children if k.key == "Visibility")


def test_les_verrues_vanille_sont_masquees_pas_supprimees(monkeypatch, scenario):
    """PHASE 0 -> 1 : les deux verrues heritees d'une vieille vanille
    (« Your Mission », « Difficulty warning: Factory use ») restaient
    visibles dans le FAQ. Masquees (Visibility: Never), pas supprimees : un
    chapitre de mission qui porte le meme titre et un FAQ legitime restent
    intacts. Rejouable, et --force ne les reveille pas."""
    pda = scenario / "Extras" / "PDA" / "PDA.yaml"
    pda.write_text(VERRUES_YAML, encoding="utf-8")
    assert _run(monkeypatch, scenario, apply=True) == 0
    chaps = _chapters(scenario)
    assert _visib(next(c for c in chaps if c.value == "pda_84uGe00")) == "Never"
    twins = [c for c in chaps if c.value == "pda_Gia00Ge"]
    assert len(twins) == 2, "un chapitre a ete supprime"
    assert {_visib(c) for c in twins if _faq(c)} == {"Never"}
    assert {_visib(c) for c in twins if not _faq(c)} == {"WhenChecked"}
    assert _visib(next(c for c in chaps if c.value == "pda_FaqLegit")) == "Always"
    apres = pda.read_text("utf-8")
    assert _run(monkeypatch, scenario, apply=True) == 0
    assert pda.read_text("utf-8") == apres
    monkeypatch.setattr(sys, "argv", ["_frontier_pda.py", "--scenario",
                                      str(scenario), "--apply", "--force"])
    assert fp.main() == 0
    chaps = _chapters(scenario)
    assert _visib(next(c for c in chaps if c.value == "pda_84uGe00")) == "Never"
    assert {_visib(c) for c in chaps if c.value == "pda_Gia00Ge" and _faq(c)} == {"Never"}


def test_apply_ajoute_le_chapitre_et_les_cles(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, apply=True) == 0
    chapters = _chapters(scenario)
    # fixture + Wakeup + Journal + Video + 5 contrats + 15 paliers (PHASE 4)
    assert len(chapters) == 9 + len(fp.contrats_paliers()) + len(fp.contrats_reputation())
    assert chapters[-1].value == fp.contrats_reputation()[-1]["key"]

    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    keys = {r[0] for r in csv_doc.rows}
    for tok, en, fr in (fp.TEXTES + fp.VIDEO_TEXTES + fp.CONTRAT_TEXTES
                        + fp.CONTRAT_TEXTES_EXTRA):
        assert tok in keys
        row = next(r for r in csv_doc.rows if r[0] == tok)
        # le CSV porte `\n` litteral (render_csv), que le jeu traduit en saut
        assert row[csv_doc.header.index("English")] == en.replace("\n", "\\n")
        assert row[csv_doc.header.index("Français")] == fr.replace("\n", "\\n")


def test_apply_est_idempotent(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, apply=True) == 0
    apres = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert _run(monkeypatch, scenario, apply=True) == 0
    assert (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8") == apres
    assert len(_chapters(scenario)) == 9 + len(fp.contrats_paliers()) + len(fp.contrats_reputation())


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


def test_activation_et_groupes_conformes_au_plan_daflo(monkeypatch,
                                                        scenario):
    """Ordre demande Daflo 29/11 : groupe « Mission Frontier » (a la place
    du groupe sans nom), journal active a la DESCENTE (PlayfieldEntered
    Contact Point Alpha), accueil au passage de niveau 2 uniquement. La
    ChapterActivation doit rester une sequence (« - Check: » a
    l'indentation 6) — en mapping, YamlDotNet jette tout le PDA."""
    from core.config_hygiene import scan_pda_activations, scan_pda_sequences

    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    accueil = texte.split("  - ChapterTitle: pda_Frontier_Wakeup\n", 1)[1]
    accueil = accueil.split("  - ChapterTitle: ", 1)[0]
    journal = texte.split("  - ChapterTitle: pda_Frontier_VigieJournal\n",
                          1)[1].split("  - ChapterTitle: ", 1)[0]
    assert accueil.count("    Group: pda_Frontier_GroupeMission\n") == 1
    assert journal.count("    Group: pda_Frontier_GroupeMission\n") == 1
    # journal : la descente du pod (entree du playfield de depart)
    assert ("      - Check: PlayfieldEntered\n"
            "        Names:\n"
            "          - Contact Point Alpha\n") in journal
    assert "      - Check: BiomeChanged\n" in journal
    assert "          - Shore\n" in journal
    assert "PoiDiscovered" not in journal
    # accueil : niveau 2 uniquement (plus PlayfieldEntered/Type/BiomeChanged)
    assert ("      - Check: PlayerLevelUp\n"
            "        Value: 2\n") in accueil
    assert "PlayfieldEntered" not in accueil
    assert "PlayfieldTypeEntered" not in accueil
    assert "BiomeChanged" not in accueil
    assert scan_pda_sequences(scenario) == []
    assert scan_pda_activations(scenario) == []
    # l'activation manuelle reste possible si aucun declencheur ne part
    assert "    Activatable: Always\n" in accueil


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
    assert texte.count("- ChapterTitle:") == 9 + len(fp.contrats_paliers()) + len(fp.contrats_reputation())
    # les contrats de reparation ont DEUX taches depuis le 05/12 : charger
    # 1 000 lingots, puis livrer sur le monde d'accueil (arrivee)
    taches_rep = sum(2 if c.get("arrivee") else 1
                     for c in fp.contrats_reputation())
    assert texte.count("- TaskTitle:") == (1 + len(fp.TACHES) + len(fp.DATALOGS)
                                          + 1 + len(fp.CONTRATS)
                                          + len(fp.contrats_paliers())
                                          + taches_rep)
    assert "Check: NearPoi" in texte
    # les checks de proximite DOIVENT porter leur rayon, sinon rien ne se
    # valide quand le joueur arrive (vecu 26/11 en jeu)
    assert "TriggerDistance: 500" in texte and "TriggerDistance: 400" in texte


def test_paliers_de_reputation_verrouillent_et_paient_plus(monkeypatch,
                                                           scenario):
    """PHASE 4 : chaque famille garde son contrat de base (toujours prenable)
    et gagne trois declinaisons reservees a un palier de reputation UCH.
    Le PDA conditionne nativement (`ByReputation` + `Faction` +
    `ReputationLevel`, idiome RE2) ; le joueur DEMARRE a 20 000 avec l'UCH,
    donc tout seuil <= 20 000 serait deja ouvert."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    seuils = [p[3] for p in fp.PALIERS]
    assert seuils == sorted(seuils), "seuils croissants attendus"
    assert min(seuils) > 20000, "sous le point de depart UCH (20 000)"
    for spec in fp.contrats_paliers():
        bloc = texte.split(f"  - ChapterTitle: {spec['key']}\n", 1)[1].split(
            "  - ChapterTitle: ", 1)[0]
        assert "    Activatable: ByReputation\n" in bloc
        assert "    Visibility: ByReputation\n" in bloc
        assert "    Faction: UCH\n" in bloc
        assert f"    ReputationLevel: {spec['rep']}\n" in bloc
        assert "NumRepeats: 999\n" in bloc
    # le contrat de base reste ouvert a tous
    base = texte.split("  - ChapterTitle: pda_Frontier_ContratChasse\n", 1)[1]
    assert "    Activatable: Always\n" in base.split("  - ChapterTitle: ", 1)[0]


def test_paliers_paient_plus_que_le_contrat_de_base(monkeypatch, scenario):
    """Un palier doit valoir le detour : plus d'unites et plus de credits que
    la famille de base, et croissant d'un palier a l'autre."""
    base = {"Chasse": 10, "Livraison": 30, "Nettoyage": 1, "BA": 5,
            "Expedition": 1}
    par_famille = {}
    for spec in fp.contrats_paliers():
        famille = next(f for f in base
                       if spec["key"].startswith("pda_Frontier_Contrat" + f))
        par_famille.setdefault(famille, []).append(spec)
    for famille, specs in par_famille.items():
        assert len(specs) == len(fp.PALIERS), famille
        credits = [s["rewards"][0][2] for s in specs]
        assert credits == sorted(credits), f"{famille} : credits croissants"
        assert credits[0] > 0
        if famille != "Expedition":       # expedition : 1 par construction
            montants = [s["amount"] for s in specs]
            assert montants == sorted(montants), f"{famille} : montants"
            assert montants[0] > base[famille], f"{famille} > contrat de base"


def test_palier_invisible_sans_le_seuil(monkeypatch, scenario):
    """Sans ce controle, un seuil sous le point de depart afficherait tous
    les paliers d'un coup (le joueur est a 20 000 avec l'UCH)."""
    assert fp.PALIERS[0][3] > 20000
    # les 15 contrats couvrent les 5 familles de la phase 2, 3 paliers chacun
    familles = {}
    for s in fp.contrats_paliers():
        famille = next(f for f in fp.PALIER_VALEURS
                       if s["key"].startswith("pda_Frontier_Contrat" + f))
        familles[famille] = familles.get(famille, 0) + 1
    assert len(familles) == 5 and set(familles.values()) == {3}


def test_playfield_d_expedition_absent_refuse_l_ecriture(monkeypatch,
                                                         scenario):
    """Un `PlayfieldEntered` qui ne nomme aucun playfield du scenario ne se
    valide JAMAIS, sans un mot au log (meme piege que SunOrbit). L'outil doit
    refuser d'ecrire."""
    secteurs = scenario / "Sectors"
    secteurs.mkdir()
    (secteurs / "Sectors.yaml").write_text(
        "  - ['0,0,0', Sunrise, X]\n", encoding="utf-8")
    avant = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert _run(monkeypatch, scenario, True) == 2
    assert (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8") == avant


def test_toute_cle_citee_existe_dans_le_csv(monkeypatch, scenario):
    """Vecu 28/11 en jeu : la liste du PDA affichait « pda_Frontier_Log1 »
    et « pda_Frontier_VigieJournal » au lieu du texte — ces cles n'avaient
    jamais ete ecrites dans PDA.csv (DATALOGS absent de la boucle d'ecriture,
    titre du chapitre journal et titre du chapitre video oublies). Le jeu
    n'affiche AUCUNE erreur : il montre la cle brute."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    cles = {r[0] for r in csv_doc.rows if r}
    import re as _re
    citees = set()
    for m in _re.finditer(r"\bpda_Front[A-Za-z0-9_]*", texte):
        citees.add(m.group(0))
    # « pda_Front_Groupe » est un nom de GROUPE, pas une cle de texte : il
    # s'affiche par le titre du groupe et n'a pas de ligne CSV.
    citees.discard("pda_Front_Groupe")
    absentes = sorted(c for c in citees if c not in cles)
    assert not absentes, f"cles citees absentes du CSV : {absentes}"


def test_libelles_de_contrats_lisibles(monkeypatch, scenario):
    """« Contrat UCH : ContratLivraison » (decoupe `rsplit` sur la cle) et
    « Contrat UCH : BA » (suffixe brut) etaient affiches tels quels."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    fr = {r[0]: r[csv_doc.header.index("Français")] for r in csv_doc.rows if r}
    assert fr["pda_Frontier_ContratLivraison"] == "Contrat UCH : Livraison"
    assert fr["pda_Frontier_ContratBA"] == "Contrat UCH : Défense de base"
    assert fr["pda_Frontier_ContratNettoyage"] == "Contrat UCH : Nettoyage de POI"
    assert fr["pda_Frontier_ContratExpedition"] == "Contrat UCH : Expédition"
    assert fr["pda_Frontier_VigieJournal"] == "Journal de Vigie-1"
    assert fr["pda_Frontier_PhenixVideo"] == "Le Protocole Phénix"
    for j, _t_en, _t_fr, _en, _fr in fp.DATALOGS:
        assert j in fr and j + "_A" in fr and j + "_D" in fr, j


def test_contrats_uch_activation_manuelle(monkeypatch, scenario):
    """Demande Daflo (29/11) : « les contrats UCH... les mettre en activation
    manuel » — la chaine automatique du 28/11 est retiree : plus de
    ChapterActivation, plus de RewardedChapters/ActivateChapterOnCompletion.
    Les 5 contrats de base sont Always/Always, prenable quand le joueur veut ;
    Delay 45 garde l'anti-farm."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    for cle in (fp.CONTRAT_CHASSE_KEY, *(c["key"] for c in fp.CONTRATS)):
        bloc = texte.split(f"  - ChapterTitle: {cle}\n", 1)[1].split(
            "  - ChapterTitle: ", 1)[0]
        assert "    Activatable: Always\n" in bloc, cle
        assert "    Visibility: Always\n" in bloc, cle
        assert "ChapterActivation" not in bloc, cle
        assert "RewardedChapters" not in bloc, cle
        assert "ActivateChapterOnCompletion" not in bloc, cle
        assert "    Group: pda_Frontier_GroupeContrats\n" in bloc
        # delai par contrat (reequilibrage 05/12 : 45 pour chasse et
        # nettoyage, 120/180/240 pour livraison, defense et expedition)
        delai = next(c.get("delay", 45) for c in fp.CONTRATS
                     if c["key"] == cle) if cle != fp.CONTRAT_CHASSE_KEY else 45
        assert ("      Delay: " + str(delai) + chr(10)) in bloc


def test_paliers_paient_plus_que_le_contrat_de_base(monkeypatch, scenario):
    """Un palier doit valoir le detour : plus d'unites et plus de credits que
    la famille de base, et croissant d'un palier a l'autre."""
    base = {"Chasse": 10, "Livraison": 30, "Nettoyage": 1, "BA": 5,
            "Expedition": 1}
    par_famille = {}
    for spec in fp.contrats_paliers():
        famille = next(f for f in base
                       if spec["key"].startswith("pda_Frontier_Contrat" + f))
        par_famille.setdefault(famille, []).append(spec)
    for famille, specs in par_famille.items():
        assert len(specs) == len(fp.PALIERS), famille
        credits = [s["rewards"][0][2] for s in specs]
        assert credits == sorted(credits), f"{famille} : credits croissants"
        assert credits[0] > 0
        if famille != "Expedition":       # expedition : 1 par construction
            montants = [s["amount"] for s in specs]
            assert montants == sorted(montants), f"{famille} : montants"
            assert montants[0] > base[famille], f"{famille} > contrat de base"


def test_palier_invisible_sans_le_seuil(monkeypatch, scenario):
    """Sans ce controle, un seuil sous le point de depart afficherait tous
    les paliers d'un coup (le joueur est a 20 000 avec l'UCH)."""
    assert fp.PALIERS[0][3] > 20000
    # les 15 contrats couvrent les 5 familles de la phase 2, 3 paliers chacun
    familles = {}
    for s in fp.contrats_paliers():
        famille = next(f for f in fp.PALIER_VALEURS
                       if s["key"].startswith("pda_Frontier_Contrat" + f))
        familles[famille] = familles.get(famille, 0) + 1
    assert len(familles) == 5 and set(familles.values()) == {3}


def test_playfield_d_expedition_absent_refuse_l_ecriture(monkeypatch,
                                                         scenario):
    """Un `PlayfieldEntered` qui ne nomme aucun playfield du scenario ne se
    valide JAMAIS, sans un mot au log (meme piege que SunOrbit). L'outil doit
    refuser d'ecrire."""
    secteurs = scenario / "Sectors"
    secteurs.mkdir()
    (secteurs / "Sectors.yaml").write_text(
        "  - ['0,0,0', Sunrise, X]\n", encoding="utf-8")
    avant = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    assert _run(monkeypatch, scenario, True) == 2
    assert (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8") == avant


def test_toute_cle_citee_existe_dans_le_csv(monkeypatch, scenario):
    """Vecu 28/11 en jeu : la liste du PDA affichait « pda_Frontier_Log1 »
    et « pda_Frontier_VigieJournal » au lieu du texte — ces cles n'avaient
    jamais ete ecrites dans PDA.csv (DATALOGS absent de la boucle d'ecriture,
    titre du chapitre journal et titre du chapitre video oublies). Le jeu
    n'affiche AUCUNE erreur : il montre la cle brute."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    cles = {r[0] for r in csv_doc.rows if r}
    import re as _re
    citees = set()
    for m in _re.finditer(r"\bpda_Front[A-Za-z0-9_]*", texte):
        citees.add(m.group(0))
    # « pda_Front_Groupe » est un nom de GROUPE, pas une cle de texte : il
    # s'affiche par le titre du groupe et n'a pas de ligne CSV.
    citees.discard("pda_Front_Groupe")
    absentes = sorted(c for c in citees if c not in cles)
    assert not absentes, f"cles citees absentes du CSV : {absentes}"


def test_libelles_de_contrats_lisibles(monkeypatch, scenario):
    """« Contrat UCH : ContratLivraison » (decoupe `rsplit` sur la cle) et
    « Contrat UCH : BA » (suffixe brut) etaient affiches tels quels."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    csv_doc = parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))
    fr = {r[0]: r[csv_doc.header.index("Français")] for r in csv_doc.rows if r}
    assert fr["pda_Frontier_ContratLivraison"] == "Contrat UCH : Livraison"
    assert fr["pda_Frontier_ContratBA"] == "Contrat UCH : Défense de base"
    assert fr["pda_Frontier_ContratNettoyage"] == "Contrat UCH : Nettoyage de POI"
    assert fr["pda_Frontier_ContratExpedition"] == "Contrat UCH : Expédition"
    assert fr["pda_Frontier_VigieJournal"] == "Journal de Vigie-1"
    assert fr["pda_Frontier_PhenixVideo"] == "Le Protocole Phénix"
    for j, _t_en, _t_fr, _en, _fr in fp.DATALOGS:
        assert j in fr and j + "_A" in fr and j + "_D" in fr, j


def test_contrats_uch_activation_manuelle(monkeypatch, scenario):
    """Demande Daflo (29/11) : « les contrats UCH... les mettre en activation
    manuel » — la chaine automatique du 28/11 est retiree : plus de
    ChapterActivation, plus de RewardedChapters/ActivateChapterOnCompletion.
    Les 5 contrats de base sont Always/Always, prenable quand le joueur veut ;
    Delay 45 garde l'anti-farm."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    for cle in (fp.CONTRAT_CHASSE_KEY, *(c["key"] for c in fp.CONTRATS)):
        bloc = texte.split(f"  - ChapterTitle: {cle}\n", 1)[1].split(
            "  - ChapterTitle: ", 1)[0]
        assert "    Activatable: Always\n" in bloc, cle
        assert "    Visibility: Always\n" in bloc, cle
        assert "ChapterActivation" not in bloc, cle
        assert "RewardedChapters" not in bloc, cle
        assert "ActivateChapterOnCompletion" not in bloc, cle
        assert "    Group: pda_Frontier_GroupeContrats\n" in bloc
        # delai par contrat (reequilibrage 05/12 : 45 pour chasse et
        # nettoyage, 120/180/240 pour livraison, defense et expedition)
        delai = next(c.get("delay", 45) for c in fp.CONTRATS
                     if c["key"] == cle) if cle != fp.CONTRAT_CHASSE_KEY else 45
        assert ("      Delay: " + str(delai) + chr(10)) in bloc


def test_journal_active_a_la_descente_du_pod(monkeypatch, scenario):
    """Demande Daflo (29/11) : le journal s'active a la DESCENTE du pod sur
    Contact Point Alpha (l'entree du playfield au demarrage de partie).
    L'ancien declencheur PoiDiscovered dependait du GroupName du prefab
    (piege consigne dans limites_moteur.md) et ne matchait que si la station
    avait ete posee."""
    from core.config_hygiene import scan_pda_sequences

    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    bloc = texte.split("  - ChapterTitle: pda_Frontier_VigieJournal\n", 1)[1].split(
        "  - ChapterTitle: ", 1)[0]
    act = bloc.split("ChapterActivation:", 1)[1].split("Tasks:", 1)[0]
    assert ("      - Check: PlayfieldEntered\n"
            "        Names:\n"
            "          - Contact Point Alpha\n") in act
    assert "PoiDiscovered" not in act
    assert "Contact Alpha Orbit" not in act
    # l'activation reste une SEQUENCE (un mapping ferait rejeter tout le PDA)
    assert scan_pda_sequences(scenario) == []


def test_contrat_ba_compte_les_vraies_classes_d_attaque(monkeypatch, scenario):
    """Vecu 29/11 en jeu : le contrat ne comptait que les transports de
    troupes. Les scenarios d'attaque de base citent des CATEGORIES qui
    resolvent vers des classes communes (DroneBaseAttack*, DroneBomberAttack
    Base, DroneTroopsTransportBaseAttack*) et les troupes qui debarquent sont
    des Zirax*BaseAttack (toutes factions) — l'ancienne liste
    (DroneBatteredCannon...) ne contenait presque que des classes jamais
    spawnées."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    bloc = texte.split("  - ChapterTitle: pda_Frontier_ContratBA\n", 1)[1].split(
        "  - ChapterTitle: ", 1)[0]
    noms = bloc.split("Names:", 1)[1].split("Amount:", 1)[0]
    for classe in ("DroneBaseAttackMinigun", "DroneBaseAttackRocket",
                   "DroneBaseAttackHeavyMinigun", "DroneBaseAttackHeavyRocket",
                   "DroneBomberAttackBase", "DroneTroopsTransportBaseAttack",
                   "DroneTroopsTransportBaseAttackSmall",
                   "ZiraxMinigunBaseAttack", "ZiraxShotgunBaseAttack"):
        assert f"- {classe}\n" in noms, classe
    # chaque nom cite doit exister dans EClassConfig (sinon jamais compte)
    ecf = (scenario / "Content" / "Configuration" / "EClassConfig.ecf")
    ecf.parent.mkdir(parents=True, exist_ok=True)
    ecf.write_text(
        "".join(f"{{ +Entity Name: {c}\n" for c in
                ("DroneBaseAttackMinigun", "DroneBaseAttackRocket",
                 "DroneBaseAttackHeavyMinigun", "DroneBaseAttackHeavyRocket",
                 "DroneBomberAttackBase", "DroneTroopsTransportBaseAttack",
                 "DroneTroopsTransportBaseAttackSmall",
                 "ZiraxMinigunBaseAttack", "ZiraxShotgunBaseAttack",
                 "DroneTroopsTransport", "DroneTroopsTransport01",
                 "DroneBatteredCannon", "DroneBatteredBomber")),
        encoding="utf-8")
    import re as _re
    for classe in _re.findall(r"^\s+- ([A-Za-z0-9_]+)$", noms, _re.M):
        assert f"+Entity Name: {classe}" in ecf.read_text("utf-8"), classe


def test_la_derniere_etape_mene_a_l_offensive_finale():
    """Audit 29/11 : la derniere etape disait « provisoire » et les etapes 1
    et 5 renvoyaient a un enchainement qui n'existe plus (montee en
    vehicule, largage a l'approche). Les textes suivent l'ordre reel des
    taches : dotation a l'etape 1, outil ensuite, approche ensuite."""
    textes = {cle: (en, fr) for cle, en, fr in fp.TEXTES}
    assert "provisoire" not in textes["pda_Frontier_T6_A"][1]
    assert "Offensive finale" in textes["pda_Frontier_T6_D"][1].replace(
        "l'offensive finale", "l'Offensive finale")
    assert "ton premier outil" in textes["pda_Frontier_T1_D"][1]
    assert "largage" not in textes["pda_Frontier_T2_D"][1].split(
        "Étape suivante", 1)[1]
    ordre = [t[0] for t in fp.TACHES]
    assert ordre[:4] == ["pda_Frontier_T1", "pda_Frontier_T7",
                         "pda_Frontier_T9", "pda_Frontier_T10"]


def test_paliers_rendent_des_points_de_deblocage(monkeypatch, scenario):
    """PHASE 4, « blueprints T2 par la reputation » : chaque contrat de
    palier rend des points de deblocage (`Type: UP`, idiome vanille : pas de
    Faction, juste un Count), 3/5/8 selon le palier. L'arbre techno achete
    ses deblocages avec ces points : on ne force aucun item, le joueur
    choisit."""
    assert _run(monkeypatch, scenario, apply=True) == 0
    texte = (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")
    for palier, up in zip(fp.PALIERS, fp.UP_PALIERS):
        cle = "pda_Frontier_ContratChasse" + palier[0]
        bloc = texte.split(f"  - ChapterTitle: {cle}\n", 1)[1].split(
            "  - ChapterTitle: ", 1)[0]
        assert f"      - Type: UP\n        Count: {up}\n" in bloc, cle
        assert "Type: Reputation" in bloc        # la reputation reste
        assert "Type: UP\n        Count:" in bloc
        assert "Faction:" not in bloc.split("Type: UP", 1)[1][:60]
