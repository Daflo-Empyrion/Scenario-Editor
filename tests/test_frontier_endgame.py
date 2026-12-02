"""Tests de l'injection des PHASES 5, 6 et 7 du plan de retention
(tools/_frontier_endgame.py) : donjons, evenements rares, offensive finale."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import _frontier_endgame as fe  # noqa: E402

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


def _classes() -> set:
    s = {fe.DRONE, "DroneSmallFast01Rocket"}
    for d in fe.DONJONS:
        for _f, cs, _n, _lab in fe._vagues_de(d):
            s |= set(cs)
    for ev in fe.EVENEMENTS:
        for _f, cs, _n in ev["vagues"]:
            s |= set(cs)
    return s


def _items() -> set:
    s = {"MoneyCard"}
    for d in fe.DONJONS:
        s |= {i for i, _n in d["loot"]}
    for ev in fe.EVENEMENTS:
        s |= {i for i, _n in ev["loot"]}
    return s | {i for i, _n in fe.FINALE["loot"]}


def _factions() -> set:
    s = {c["tenu"] for c in fe.CAPITALES} | {"UCH"}
    for d in fe.DONJONS:
        s |= {f for f, _cs, _n, _lab in fe._vagues_de(d)}
    for ev in fe.EVENEMENTS:
        s |= {f for f, _cs, _n in ev["vagues"]}
    return s


def _sites() -> list:
    """(playfield, dossier, site) : une liste -- Nomad Moon porte DEUX sites
    (Relais et Naufrage), un dictionnaire en perdrait un."""
    return ([(d["pf"], d["dossier"], d["site"]) for d in fe.DONJONS]
            + [(ev["pf"], ev["dossier"], ev["site"]) for ev in fe.EVENEMENTS]
            + [(c["pf"], c["dossier"], c["site"]) for c in fe.CAPITALES])


@pytest.fixture
def scenario(tmp_path):
    """PDA minimal + tout ce que l'outil verifie avant d'ecrire."""
    pda = tmp_path / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(PDA_YAML, encoding="utf-8")
    (pda / "PDA.csv").write_text(PDA_CSV, encoding="utf-8")
    sect = tmp_path / "Sectors"
    sect.mkdir()
    (sect / "Sectors.yaml").write_text(
        "SolarSystems:\n"
        + "".join(f"          - ['0,0,0', {pf}, {dossier}, '']\n"
                  for pf, dossier, _site in _sites())
        + "".join(f"          - ['0,0,0', {pf}, {dossier}, '']\n"
                  for pf, dossier in fe.SOL_PFS), encoding="utf-8")
    cfg = tmp_path / "Content" / "Configuration"
    cfg.mkdir(parents=True)
    (cfg / "EClassConfig.ecf").write_text(
        "".join(f"{{ +Entity Name: {c}, Ref: X\n" for c in sorted(_classes())),
        encoding="utf-8")
    (cfg / "ItemsConfig.ecf").write_text(
        "".join(f"{{ +Item Id: {1000 + i}, Name: {n}\n"
                for i, n in enumerate(sorted(_items() | {fe.COEUR}))),
        encoding="utf-8")
    (cfg / "Factions.ecf").write_text(
        "".join(f'{{ Faction Id: 1, Name: "{f}"\n' for f in sorted(_factions())),
        encoding="utf-8")
    groupes = {}
    for _pf, dossier, site in _sites():
        groupes.setdefault(dossier, [])
        if site and site not in groupes[dossier]:
            groupes[dossier].append(site)
    for dossier, sites in groupes.items():
        d = tmp_path / "Playfields" / dossier
        d.mkdir(parents=True, exist_ok=True)
        (d / "playfield_static.yaml").write_text(
            "POIs:\n    Random:\n"
            + "".join(f"        - GroupName: {s}\n" for s in sites),
            encoding="utf-8")
    return tmp_path


def _run(monkeypatch, scenario, *flags):
    argv = ["_frontier_endgame.py", "--scenario", str(scenario), *flags]
    monkeypatch.setattr(sys, "argv", argv)
    return fe.main()


def _yaml(scenario):
    return (scenario / "Extras" / "PDA" / "PDA.yaml").read_text("utf-8")


def _bloc(texte: str, cle: str) -> str:
    """Le texte d'un chapitre, de son titre au titre suivant."""
    return texte.split(f"  - ChapterTitle: {cle}\n", 1)[1].split(
        "  - ChapterTitle: ", 1)[0]


def _csv(scenario):
    return parse_csv_text(
        (scenario / "Extras" / "PDA" / "PDA.csv").read_text("utf-8"))


def test_dry_run_n_ecrit_rien(monkeypatch, scenario):
    avant = _yaml(scenario)
    assert _run(monkeypatch, scenario) == 0
    assert _yaml(scenario) == avant


def test_apply_ajoute_les_chapitres_et_les_cles(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    assert texte.count("  - ChapterTitle: ") == 1 + len(fe.cles_chapitres()) == 17
    csv_doc = _csv(scenario)
    keys = [r[0] for r in csv_doc.rows]
    assert len(keys) == len(set(keys)), "cle CSV en double"
    for tok, en, fr in fe.textes():
        assert keys.count(tok) == 1, tok
        row = next(r for r in csv_doc.rows if r[0] == tok)
        # le CSV porte `\n` litteral (render_csv), que le jeu traduit en saut
        assert row[csv_doc.header.index("English")] == en.replace("\n", "\\n")
        assert row[csv_doc.header.index("Français")] == fr.replace("\n", "\\n")
        assert en and fr, tok


def test_tout_jeton_du_yaml_a_sa_ligne_csv(monkeypatch, scenario):
    """Un jeton absent du CSV s'affiche BRUT en jeu, sans erreur au log
    (vecu 28/11). Couvre ici les trois familles."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    cles = {r[0] for r in _csv(scenario).rows if r}
    cites = set(re.findall(r"pda_Front(?:Donjon|Event|Fin)_[A-Za-z0-9_]+",
                           _yaml(scenario)))
    assert cites, "aucun jeton cite"
    assert cites <= cles, sorted(cites - cles)


def test_apply_est_idempotent_et_force_reste_identique(monkeypatch, scenario):
    assert _run(monkeypatch, scenario, "--apply") == 0
    apres = _yaml(scenario)
    csv_apres = (scenario / "Extras" / "PDA" / "PDA.csv").read_bytes()
    assert _run(monkeypatch, scenario, "--apply") == 0
    assert _run(monkeypatch, scenario, "--apply", "--force") == 0
    assert _yaml(scenario) == apres
    assert (scenario / "Extras" / "PDA" / "PDA.csv").read_bytes() == csv_apres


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


def test_les_ops_sont_cotees(monkeypatch, scenario):
    """Une op nue est un mapping YAML : le YamlDotNet du jeu rejette TOUT le
    PDA (vecu 28/11 sur le contrat de Livraison)."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    lignes = _yaml(scenario).splitlines()
    for i, ligne in enumerate(lignes):
        if ligne.strip().endswith("Ops:"):
            item = lignes[i + 1].strip()
            assert item.startswith("- '") and item.endswith("'"), item


def test_donjon_voyage_puis_site_puis_vagues_et_gardien(monkeypatch,
                                                         scenario):
    """Phase 5 : T0 voyage (PlayfieldEntered, coche manuelle), T1 site
    (guide 60 km, 400 m), puis une tache par vague et le gardien en dernier.
    Vague = `SpawnEnemy: n; classe; distance; faction` a l'ACTIVATION de la
    tache + SubjectKilled sur les memes classes (idiome vanille). On spawn le
    DOUBLE des kills : des tiers peuvent en tuer une partie (vecu 29/11)."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    for d in fe.DONJONS:
        bloc = _bloc(texte, fe.cle_donjon(d))
        assert bloc.index("Check: PlayfieldEntered") < bloc.index("Check: NearPoi")
        assert f"              - {d['pf']}\n" in bloc
        assert f"              - {d['site']}\n" in bloc
        assert "GuidingDistance: 60000\n" in bloc
        assert "TriggerDistance: 400\n" in bloc
        vagues = fe._vagues_de(d)
        positions = [bloc.index(f"TaskTitle: {fe.cle_donjon(d)}_V{i}_T\n")
                     for i in range(1, len(vagues) + 1)]
        assert positions == sorted(positions)
        assert positions[0] > bloc.index("Check: NearPoi")
        for i, (faction, classes, kills, _lab) in enumerate(vagues, 1):
            v = bloc.split(f"TaskTitle: {fe.cle_donjon(d)}_V{i}_T\n", 1)[1]
            v = v.split("      - TaskTitle:", 1)[0]
            assert "OnActivatePlayfieldOps:\n" in v
            for c in classes:
                n = -(-(2 * kills) // len(classes))
                ligne = f"- 'SpawnEnemy: {n}; {c}; {fe.DIST_VAGUE}; {faction}'\n"
                assert ligne in v, ligne
            assert f"Amount: {kills}\n" in v
            assert "AllowManualCompletion: true\n" in v
            for c in classes:
                assert f"              - {c}\n" in v
        assert f"Delay: {fe.HEBDO}\n" in bloc        # une fois par semaine
        assert "NumRepeats: 999\n" in bloc
        # butin du plan : Relais = 1 epique + 1 arme T2, Forteresse = epique
        # garanti + ressources rares (le Convoi ne livre que des lingots)
        if d["id"] != "Convoi":
            loot = [i for i, _n in d["loot"]]
            assert any("Epic" in i for i in loot), d["id"]
        if d["id"] == "Relais":
            assert any(i.endswith("T2") for i in loot), d["id"]
        for i, n in d["loot"]:
            assert f"      - Item: {i}\n        Count: {n}\n" in bloc


def test_evenement_alerte_radio_puis_vague_de_drones(monkeypatch, scenario):
    """Phase 6 : activation manuelle = l'alerte radio (StartMessage en tete de
    la tache de vague), les gardes arrivent en SpawnDrone (7 champs, forme du
    front, prouvee en jeu). La rarete = delai de reprise long."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    for ev in fe.EVENEMENTS:
        cle = fe.cle_event(ev)
        bloc = _bloc(texte, cle)
        assert "ChapterActivation" not in bloc        # activation manuelle
        assert "VisibleOnStartPlayfields" not in bloc  # aucune restriction
        vague = bloc.split(f"TaskTitle: {cle}_V_T\n", 1)[1].split(
            "      - TaskTitle:", 1)[0]
        assert f"StartMessage: high;15|{cle}_R\n" in vague
        total = 0
        for faction, classes, kills in ev["vagues"]:
            total += kills
            for c in classes:
                n = -(-(2 * kills) // len(classes))
                assert (f"- 'SpawnDrone: {n}; {c}; NearPlayer; dummy; "
                        f"{faction};false;false'\n") in vague
        assert f"Amount: {total}\n" in vague
        assert f"Delay: {ev['delai']}\n" in bloc
        assert ev["delai"] >= 1440                    # rare : 24 h de jeu mini
        assert (f"              - {ev['site']}\n" in bloc) == bool(ev["site"])
        assert f"              - {ev['pf']}\n" in bloc


def test_offensive_finale_chaine_manuelle(monkeypatch, scenario):
    """Phase 7 : trois capitales debloquees l'une apres l'AUTRE par
    `RewardedChapters` (idiome vanille : 213 usages, 2 avec auto-demarrage).
    Activation MANUELLE (demande Daflo 29/11) : jamais
    d'ActivateChapterOnCompletion. La premiere est visible des le depart
    (piege du premier d'une chaine), la derniere debloque la finale."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    assert "ActivateChapterOnCompletion" not in texte
    cles = [fe.cle_capitale(c) for c in fe.CAPITALES] + [fe.CLE_FINALE]
    for i, cle in enumerate(cles):
        bloc = _bloc(texte, cle)
        if i == 0:
            assert "    Activatable: Always\n" in bloc
            assert "    Visibility: Always\n" in bloc
        else:
            assert "    Activatable: WhenRewarded\n" in bloc
            assert "    Visibility: WhenRewarded\n" in bloc
            assert (f"    RewardedChapters:\n      - {cle}\n") in _bloc(
                texte, cles[i - 1])
        if i == len(cles) - 1:
            # la finale ne s'arrete plus au moteur : elle ouvre l'arc
            # « Reconstruction de la Terre » (phase 9)
            assert (f"    RewardedChapters:\n      - {fe.CLE_SOL[0]}\n") in bloc
        assert f"Group: {fe.GROUPE_FIN}\n" in bloc
    for cap in fe.CAPITALES:
        bloc = _bloc(texte, fe.cle_capitale(cap))
        assert bloc.index("Check: PlayfieldEntered") < bloc.index("Check: NearPoi")
        assert bloc.index("Check: NearPoi") < bloc.index("Check: BlockDestroyed")
        assert bloc.index("Check: BlockDestroyed") < bloc.index("Check: SubjectKilled")
        assert f"              - {cap['site']}\n" in bloc
        # la cible DOIT etre destructible : deux des trois capitales ont un
        # noyau `CoreNPCAdmin` (IsDestructible: false -- invulnerable), leur
        # objectif est le generateur de bouclier (vecu 29/11 : Mivoi bloquait).
        types = [ligne.strip()[2:] for ligne in
                 bloc.split("Check: BlockDestroyed", 1)[1].split("Amount:", 1)[0]
                 .splitlines() if ligne.strip().startswith("- ")]
        assert types == list(cap["types"]), cap["id"]
        assert not set(types) <= fe.NOYAUX_ADMIN, cap["id"]
        # Contre-offensive progressive (audit 01/12) : 2/3/4 x les kills.
        # Des vaisseaux tiers descendent les drones et la tache ne compte que
        # les kills du joueur (2 retours en jeu, 29 et 30/11).
        assert (f"        - 'SpawnDrone: {fe.CONTRE * cap['contre']}; "
                + fe.DRONE +
                f"; NearPlayer; dummy; {cap['tenu']};false;false'\n") in bloc
        assert f"Amount: {fe.CONTRE}\n" in bloc.split("Check: SubjectKilled", 1)[1]
        assert "RepeatConditions" not in bloc   # une capitale ne se prend qu'une fois
    # la finale : recompense reelle (Moteur warp Frontier + Portail Phenix)
    for i, n in fe.FINALE["loot"]:
        assert f"      - Item: {i}\n        Count: {n}\n" in _bloc(
            texte, fe.CLE_FINALE)


def test_poi_auxiliaire_sans_ancre_detecte():
    """Vecu 30/11 (Zeyhines) : `ZiraxDefense` est declare `IsAuxPOI: True` et
    AUCUN POI ne le cite dans `AuxiliaryPOIs:` -> il n'est JAMAIS pose, quelle
    que soit la graine, et `NearPoi:` n'a aucun marqueur en jeu. L'outil doit
    refuser d'ecrire sur une telle cible."""
    orphelin = ("POIs:\n  Random:\n    - GroupName: ZiraxDefense\n"
                "      IsAuxPOI: True\n      SpawnPOINearRange: [500, 800]\n")
    ancre = ("POIs:\n  Random:\n    - GroupName: SerduMain\n"
             "      AuxiliaryPOIs: [SerduDefense]\n"
             "    - GroupName: SerduDefense\n      IsAuxPOI: True\n")
    assert fe.aux_sans_ancre(orphelin, "ZiraxDefense") is True
    assert fe.aux_sans_ancre(ancre, "SerduDefense") is False
    assert fe.aux_sans_ancre(ancre, "SerduMain") is False
    assert fe.aux_sans_ancre(ancre, "Inconnu") is False


def test_deux_sites_du_meme_playfield_sont_tous_verifies(monkeypatch, scenario):
    """Nomad Moon porte le Relais (ProgenitorArray) ET le Naufrage
    (CrashedShipLargeSnow) : un garde-fou indexe par playfield n'en verrait
    qu'un (vecu a l'ecriture de l'outil)."""
    cible = scenario / "Playfields" / "MoonIce2" / "playfield_static.yaml"
    cible.write_text("POIs:\n    Random:\n        - GroupName: CrashedShipLargeSnow\n",
                     encoding="utf-8")
    assert fe.cibles_manquantes(scenario) == [
        "groupe de POI introuvable dans MoonIce2 : ProgenitorArray"]


def test_cible_absente_refuse_d_ecriture(monkeypatch, scenario):
    d = fe.DONJONS[0]
    cible = scenario / "Playfields" / d["dossier"] / "playfield_static.yaml"
    cible.write_text("POIs:\n    Random:\n", encoding="utf-8")
    avant = _yaml(scenario)
    assert _run(monkeypatch, scenario, "--apply") == 2
    assert _yaml(scenario) == avant
    assert fe.cibles_manquantes(scenario) == [
        f"groupe de POI introuvable dans {d['dossier']}: {d['site']}".replace(": ", " : "),
        f"groupe de POI introuvable dans {d['dossier']} : CrashedShipLargeSnow"]
    # playfield branche sur un autre dossier, classe, objet, faction
    (scenario / "Sectors" / "Sectors.yaml").write_text(
        "SolarSystems:\n", encoding="utf-8")
    (scenario / "Content" / "Configuration" / "EClassConfig.ecf").write_text(
        "", encoding="utf-8")
    (scenario / "Content" / "Configuration" / "ItemsConfig.ecf").write_text(
        "", encoding="utf-8")
    (scenario / "Content" / "Configuration" / "Factions.ecf").write_text(
        "", encoding="utf-8")
    problemes = fe.cibles_manquantes(scenario)
    # 10 playfields + 3 du systeme Sol + les 2 sites de MoonIce2 (fichier
    # vide ci-dessus) + 13 classes + 21 objets (dont 1 bloc au loot de la
    # finale, le Moteur) + 8 factions + 1 objet de l'arc (CoeurPhenix)
    assert len(problemes) == len(_sites()) + len(fe.SOL_PFS) + 2 \
        + len(_classes()) + len(_items()) + len(_factions()) + 1 == 58


def test_le_reste_du_fichier_est_intact(monkeypatch, scenario):
    """Le round-trip doit etre byte-identique : seule la fin du fichier bouge."""
    assert _run(monkeypatch, scenario, "--apply") == 0
    texte = _yaml(scenario)
    assert texte.startswith(PDA_YAML)
    taches = (sum(2 + len(fe._vagues_de(d)) for d in fe.DONJONS)
              + sum(2 + bool(ev["site"]) for ev in fe.EVENEMENTS)
              + 4 * len(fe.CAPITALES) + 1 + 10)   # 10 = taches de l'arc Sol
    assert texte.count("      - TaskTitle:") == 1 + taches
    assert texte.count("          - ActionTitle:") == 1 + taches   # une action par tache


def test_les_noms_du_scenario_reel_sont_stables():
    """Les identifiants tire des fichiers du jeu (EClassConfig, ItemsConfig,
    Factions) : une faute de frappe ferait une recompense vide ou un spawn
    muet, sans un mot au log."""
    assert fe.DRONE == "DroneSmallFast01Minigun"
    assert fe.MECA == "Mechanoid"
    assert "AssaultCyborgDamaged" in fe.DONJONS[0]["vagues"][1][1]
    assert {c["id"] for c in fe.CAPITALES} == {"Mivoi", "Botarokk", "Zeyhines"}
    assert [c["tenu"] for c in fe.CAPITALES] == ["TheLegacy", "Pirates", "Serdu"]
    assert {ev["id"] for ev in fe.EVENEMENTS} == {"Comete", "Cargo", "Mega", "Naufrage"}
    assert len(fe.build_tous(fe.ff._outils("\r\n"))) == 16 == len(fe.cles_chapitres())


def test_aucun_objectif_invulnerable(monkeypatch, scenario):
    """Vecu 29/11 en jeu : « Mivoi » demandait de detruire le noyau de
    l'Infecteur, or ce noyau est un `CoreNPCAdmin` (`IsDestructible: false` :
    invulneurable) et le POI est sous un bouclier de 50 000 PV. La tache ne
    pouvait pas se valider. Regle : la cible d'une capitale contient toujours
    un bloc destructible, et l'outil refuse d'ecrire si ce n'est pas le cas."""
    for cap in fe.CAPITALES:
        assert not set(cap["types"]) <= fe.NOYAUX_ADMIN, cap["id"]
    # les capitales visent des sites SANS bouclier a noyau destructible ; les
    # deux sites blindes (Infector, Palais) sont volontairement ecartes
    par_id = {c["id"]: c["types"] for c in fe.CAPITALES}
    for cap in fe.CAPITALES:
        assert "CoreNPC" in par_id[cap["id"]], cap["id"]
    sites = {c["id"]: c["site"] for c in fe.CAPITALES}
    assert sites["Mivoi"] == "LegacyFloatingT2"        # BAF_LegacyArtifactT2
    # `SerduMain` porte des tours `SerduDefense` REELLEMENT posees ; l'ancien
    # `ZiraxDefense` est un auxiliaire sans ancre -> jamais pose (vecu 30/11)
    assert sites["Zeyhines"] == "SerduMain"
    assert sites["Botarokk"] == "PiratesMain"
    assert "LegacyInfector" not in sites.values()
    assert "ZiraxEmpressPalace" not in sites.values()
    # garde-fou : une capitale bidon dont la seule cible est un noyau admin
    vieux = fe.CAPITALES
    monkeypatch.setattr(fe, "CAPITALES", tuple(
        dict(c, types=("CoreNPCAdmin",)) for c in vieux))
    problemes = fe.cibles_manquantes(scenario)
    assert any("objectif invulnerable" in p for p in problemes)
