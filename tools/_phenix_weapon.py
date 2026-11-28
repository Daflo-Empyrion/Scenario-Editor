# -*- coding: utf-8 -*-
"""Arme experimentale « Protocole Phenix » : `ExperimentalSniper` (calque du
`Sniper2` T2 — le calque du Sniper2Epic ne passait pas au chargement,
vecu 27/11) + sa munition `Experimental30mmRound`, non craftable.

Pourquoi : les tourelles de POI (`TurretEnemyRocket`, 15 800 PV, materiau
`metalhard`) resistent a tout ce que le joueur peut porter — le ScifiCannon
~1 100/coup (15 coups), le minigun 90/coup (176), les roquettes lentes et a
courte portee. Le sniper tire de loin (400 m, hitscan) : c'est la bonne
plateforme, il ne manquait que les degats.

REGLES VERIFIEES (fiches cerveau `ecf-rof-unite-dps-armes` et
`codex-matrice-degats`) :
- sur un `Class: Ranged`, le `Damage:` de l'ARME est bien lu (contrairement a
  un `LauncherSS`, ou les degats vivent sur la munition) ;
- une entree de multiplicateur ABSENTE vaut ×1 ; un `0` explicite annule
  tout (le lance-flammes affiche 1 000 de degats mais est à ×0 sur metalhard) ;
- une munition hitscan n'a pas besoin de composant `Projectile` (calque de
  `30mmBullet`, sans `Child`).
Ici : `Damage: 20000` et ×1 explicite sur `metal|metalhard` — les PV des
tourelles sont PAR BLOC (la tourelle fait 3x2x3) : 20 tirs mesures a 4000,
donc 20000 pour ~4-5 tirs par tourelle. PORTÉE : facteur moteur mesure ~0,45
(Range 333 -> 148 m reels, Range 400 -> 181 m) : Range 666 pour ~300 m
reels.

NON CRAFTABLE = aucun template dans `Templates.ecf` et aucun `TechTreeNames`.

Usage :
    python tools/_phenix_weapon.py                 # apercu
    python tools/_phenix_weapon.py --apply
    python tools/_phenix_weapon.py --remove --apply  # tout retirer
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ARME = "ExperimentalSniper"
MUNITION = "Experimental30mmRound"

BLOC_ARME = """{{ +Item Id: {id}, Name: {nom}
  Meshfile: Entities/Items/Weapons/Snipers/ScifiSniper3Prefab
  PickupToToolbar: true
  Material: metalweapon
  MarketPrice: 20000, display: true
  HoldType: 15
  StackSize: 1
  Category: Weapons/Items
  Mass: 10, type: float, display: true, formatter: Kilogram
  Volume: 12, type: float, display: true, formatter: Liter
  Durability: 500, display: false
  DegradationProb: 0.469, type: float, display: false
  SfxJammed: Weapons/Player/Reload/WeaponJammedSingleShot
  {{ Child 0
    Class: Ranged
    AllowRemote: false
    ROF: 0.6, type: float, display: true, formatter: ROF
    Range: 666, display: false
    NoiseStrength: 100, display: false
    CameraShake: 2
    Automatic: false
    BulletSpread: 0.023, display: true
    Recoil: 5, display: true
    Damage: 20000, display: true
    AmmoCapacity: 6, display: true
    AmmoType: {munition}, display: true
    ReloadDelay: 3.3, display: true
    SfxBegin: Weapons/Player/Sniper/Resistance-SniperRifle-02-Single_Shot-01
    SfxNoAmmo: Weapons/Misc/AK47DryFire01
    SfxReload: Weapons/Player/Reload/RifleReloadNormal
    PfxMuzzle: MuzzleFlash7
    Tracer: Weapons/Projectiles/TracerOrange1
    TracerPerBullet: 1
    DamageMultiplier_1: 5, param1: head, display: DmgMultiplierHead
    DamageMultiplier_2: 0, param1: dirt|stone|rock|wood
    DamageMultiplier_3: 1, param1: metal|metalhard
    DamageMultiplier_4: 0, param1: hullarmored|hullcombat
    DamageMultiplier_5: 0, param1: shield
  }}
  {{ Child 1
    Class: Zoom
    ZoomOverlay: Entities/Items/Weapons/SniperScopes/ScopeNew
    ZoomOut: 40
    ZoomIn: 5
    RedDot: true
  }}
}}
"""

# Munition : calque de `30mmBullet` (hitscan, aucun composant Projectile — le
# `Class: Ranged` de l'arme porte les degats). Sans `TechTreeNames` et sans
# template : non craftable, donc le prototype reste unique.
BLOC_MUNITION = """{{ +Item Id: {id}, Name: {nom}
  Meshfile: Entities/Misc/DummyPrefab
  DropMeshfile: Entities/Misc/BagSmallNewPrefab
  Material: metalweapon
  HoldType: 0
  StackSize: 1500
  Canhold: false
  Mass: 0.9, type: float, display: true, formatter: Kilogram
  Volume: 0.5, type: float, display: true, formatter: Liter
  Info: bkiAmmo, display: true
  Category: Weapons/Items
  MarketPrice: 2, display: true
  TechTreeNames: Hidden
}}
"""

TEXTES = [
    (ARME, "Experimental 30mm Sniper", "Fusil de precision 30mm experimental"),
    (MUNITION, "Experimental 30mm Round", "Cartouche 30mm experimentale"),
]




def _max_id(txt: str) -> int:
    return max(int(x) for x in re.findall(r"\{ \+Item Id: (\d+)", txt))


def _retirer_bloc(txt: str, nom: str) -> tuple:
    m = re.search(r"(?m)^\{ \+Item [^\n]*Name: " + re.escape(nom) + r"\s*$", txt)
    if not m:
        return txt, 0
    suite = re.search(r"(?m)^\{ \+Item ", txt[m.end():])
    fin = m.end() + suite.start() if suite else len(txt)
    return txt[:m.start()] + txt[fin:], txt[m.start():fin].count("\n")


def _ecrire_loc(loc_p: Path, ajouter: bool) -> int:
    """Ajoute (ou retire) les deux cles de localisation EN PRESERVANT les
    fins de ligne : le fichier est en CRLF, splitlines/join le passait en LF
    et reecrivait 4,4 Mo (vecu 27/11)."""
    if not loc_p.is_file():
        return 0
    brut = loc_p.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in brut else "\n"
    lignes = brut.splitlines()
    cles = {l.split(",", 1)[0] for l in lignes[1:] if l}
    if ajouter:
        entete = [c.strip() for c in lignes[0].split(",")]
        i_en, i_fr = entete.index("English"), entete.index("Français")
        nouvelles = []
        for cle, en, fr in TEXTES:
            if cle in cles:
                continue
            row = [""] * len(entete)
            row[0], row[i_en], row[i_fr] = cle, en, fr
            nouvelles.append(",".join(row))
        if not nouvelles:
            return 0
        lignes.extend(nouvelles)
    else:
        avant = len(lignes)
        lignes = [l for l in lignes
                  if l.split(",", 1)[0] not in (ARME, MUNITION)]
        if len(lignes) == avant:
            return 0
    loc_p.write_bytes((eol.join(lignes) + eol).encode("utf-8"))
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=r"C:/Dev/Frontier-FR")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()

    items_p = Path(args.scenario) / "Content" / "Configuration" / "ItemsConfig.ecf"
    loc_p = Path(args.scenario) / "Extras" / "Localization.csv"
    if not items_p.is_file():
        print(f"ItemsConfig.ecf introuvable : {items_p}")
        return 2

    txt = items_p.read_bytes().decode("utf-8")
    present = f"Name: {ARME}" in txt or f"Name: {MUNITION}" in txt

    if args.remove:
        if not present:
            print("items absents -- rien a faire.")
            return 0
        for nom in (ARME, MUNITION):
            txt, n = _retirer_bloc(txt, nom)
            print(f"retire       : {nom} ({n} lignes)")
        if args.apply:
            items_p.write_bytes(txt.encode("utf-8"))
            _ecrire_loc(loc_p, ajouter=False)
            apres = items_p.read_text("utf-8", errors="replace")
            assert f"Name: {ARME}" not in apres
            assert apres.count("{") == apres.count("}")
            print("supprime + relu : OK")
        else:
            print("-- dry-run : rien ecrit --")
        return 0

    if present and not args.force:
        print("items deja presents -- rien a faire (--force pour remplacer).")
        return 0
    if present:
        for nom in (ARME, MUNITION):
            txt, n = _retirer_bloc(txt, nom)
            print(f"retire       : {nom} ({n} lignes)")

    base = _max_id(txt)
    ajout = (BLOC_ARME.format(id=base + 1, nom=ARME, munition=MUNITION)
             + BLOC_MUNITION.format(id=base + 2, nom=MUNITION))
    if not txt.endswith("\n"):
        ajout = "\n" + ajout
    print(f"ids          : {base + 1} ({ARME}), {base + 2} ({MUNITION})")
    print(f"ItemsConfig  : +{len(ajout.splitlines())} lignes")

    if not args.apply:
        print("\n-- apercu (dry-run) --")
        print(ajout)
        return 0

    items_p.write_bytes((txt + ajout).encode("utf-8"))
    _ecrire_loc(loc_p, ajouter=True)
    apres = items_p.read_text("utf-8", errors="replace")
    assert f"Name: {ARME}" in apres and f"Name: {MUNITION}" in apres
    assert f"AmmoType: {MUNITION}" in apres
    assert apres.count("{") == apres.count("}")
    print("ecrit + relu : OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
