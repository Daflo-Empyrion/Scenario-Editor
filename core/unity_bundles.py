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

"""Comparaison de BUNDLES UNITY des scenarios (demande du 29/09/2026) :
les Prefabs de scenario peuvent embarquer des asset bundles (UnityFS —
`decals`, `eden_decalmodels`...) qui ne se fusionnent pas en binaire ; on
liste les assets du container de chaque bundle et on diff. Lecture via
UnityPy (DEPENDANCE OPTIONNELLE : import paresseux, le reste de
l'editeur n'en depend pas). Le diff pur (dict contre dict) est testable
sans UnityPy."""

from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass
class BundleDiff:
    """Resultat d'une comparaison A -> B (par chemin de container)."""
    added: Dict[str, str] = field(default_factory=dict)   # dans B seulement
    removed: Dict[str, str] = field(default_factory=dict)  # dans A seulement
    changed: Dict[str, Tuple[str, str]] = field(default_factory=dict)  # type A->B
    same: int = 0                                          # communs identiques
    na: int = 0
    nb: int = 0

    @property
    def differences(self) -> int:
        return len(self.added) + len(self.removed) + len(self.changed)


def diff_asset_maps(a: Dict[str, str], b: Dict[str, str]) -> BundleDiff:
    """Diff pur de deux cartes chemin -> type (sans UnityPy : testable)."""
    d = BundleDiff(na=len(a), nb=len(b))
    for path, ta in a.items():
        tb = b.get(path)
        if tb is None:
            d.removed[path] = ta
        elif tb != ta:
            d.changed[path] = (ta, tb)
        else:
            d.same += 1
    for path, tb in b.items():
        if path not in a:
            d.added[path] = tb
    return d


def unitypy_available() -> bool:
    try:
        import UnityPy  # noqa: F401
        return True
    except ImportError:
        return False


def bundle_assets(path) -> Dict[str, str]:
    """Carte chemin de container -> type d'asset d'un bundle (fichier ou
    dossier UnityFS). Leve ValueError avec message lisible si le fichier
    n'est pas un bundle."""
    try:
        import UnityPy
    except ImportError as e:
        raise ValueError("UnityPy") from e
    try:
        env = UnityPy.load(str(path))
        return {key: obj.type.name for key, obj in env.container.items()}
    except Exception as e:
        raise ValueError(str(e)) from e


def compare_bundles(path_a, path_b) -> BundleDiff:
    return diff_asset_maps(bundle_assets(path_a), bundle_assets(path_b))


def bundle_prefabs(path, motif: str = "") -> Dict[str, str]:
    """Carte nom de prefab -> chemin dans le bundle (modele utilisable).

    Les bundles d'Empyrion laissent `env.container` VIDE : la liste des
    assets est dans l'objet `AssetBundle.m_Container`. Le jeu resout une
    reference `@bundle/<Nom>` PAR NOM de prefab, dossier ignore — preuve :
    `assets/eden_blockmodels/build 47/eden_atmt2.prefab` (bundle RE2) est
    reference `@eden_blockmodels/Eden_ATMT2` ; les configs vanilla
    ecrivent, elles, le chemin complet puisqu'il finit par le meme nom.
    D'ou cette carte : le NOM est ce qu'on ecrit apres `@bundle/`, et il
    porte la casse reelle du GameObject (les chemins, eux, sont en
    minuscules).

    `motif` pre-filtre sur le CHEMIN avant de lire le nom des objets :
    sur un bundle de 3,7 Go (models2) lire 2000 GameObjects coute deux
    minutes. Le nom de fichier reprend le nom du prefab en minuscules,
    donc filtrer sur le chemin ne perd rien en pratique."""
    try:
        import UnityPy
    except ImportError as e:
        raise ValueError("UnityPy") from e
    env = UnityPy.load(str(path))
    out: Dict[str, str] = {}
    for obj in env.objects:
        if obj.type.name != "AssetBundle":
            continue
        for chemin, info in obj.read().m_Container:
            if not chemin.lower().endswith(".prefab"):
                continue
            if motif and motif.lower() not in chemin.lower():
                continue
            try:
                nom = info.asset.read().m_Name
            except Exception:
                nom = chemin.rsplit("/", 1)[-1][: -len(".prefab")]
            out.setdefault(nom, chemin)
    return out


def _emplacements_vides(ptr) -> int:
    """Emplacements de materiau NON RESOLUS sous un Transform, descendants
    compris. `ptr` = pointeur vers le Transform. Un rendu DESACTIVE (maillage
    de collision : `Turbine_ColliderMesh` du GeneratorMST3 de Frontier) ou
    pose sous un GameObject inactif ne dessine jamais : son emplacement vide
    est legitime."""
    n, a_voir, vus = 0, [ptr], set()
    while a_voir:
        ptr = a_voir.pop()
        if not ptr.path_id or ptr.path_id in vus:
            continue
        vus.add(ptr.path_id)
        go = ptr.read().m_GameObject.read()
        if not go.m_IsActive:
            continue
        for p in go.m_Components:
            c = p.read()
            sorte = type(c).__name__
            if sorte == "Transform":
                a_voir.extend(c.m_Children)
            elif (sorte in ("MeshRenderer", "SkinnedMeshRenderer")
                  and c.m_Enabled):
                n += sum(1 for m in c.m_Materials if not m.path_id)
    return n


def materiaux_manquants(bundle, prefabs) -> Dict[str, int]:
    """{nom de prefab : emplacements de materiau non resolus} des prefabs de
    `prefabs` (ensemble de noms) ; ceux absents du bundle sont omis.

    Vecu 13/12 (baies hydroponiques de Frontier) : Unity EFFACE un materiau
    recree sous un nom deja pris ; un prefab construit AVANT garde un
    emplacement vide (pointeur nul) et la piece ne se dessine pas. Ni le
    build Unity ni le jeu ne le disent : seule la lecture du bundle le montre."""
    import UnityPy
    env = UnityPy.load(str(bundle))
    vus: Dict[str, int] = {}
    for obj in env.objects:
        if obj.type.name != "AssetBundle":
            continue
        for chemin, info in obj.read().m_Container:
            if not chemin.lower().endswith(".prefab"):
                continue
            go = info.asset.read()
            nom = go.m_Name
            if nom not in prefabs or nom in vus:
                continue
            vus[nom] = 0
            for p in go.m_Components:
                if type(p.read()).__name__ == "Transform":
                    vus[nom] += _emplacements_vides(p)
    return vus


def trouver_bundle(nom: str, racines) -> "object":
    """Chemin du bundle `nom` dans la premiere racine qui le contient
    (`<racine>/Bundles/nom` puis `<racine>/SharedData/Content/Bundles/nom`),
    sinon None. Les scenarios rangent leurs bundles dans SharedData."""
    from pathlib import Path

    for racine in racines:
        r = Path(racine)
        for rel in (Path("Bundles") / nom,
                    Path("SharedData") / "Content" / "Bundles" / nom,
                    Path("Content") / "Bundles" / nom):
            p = r / rel
            if p.is_file():
                return p
    return None
