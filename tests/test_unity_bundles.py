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

"""Comparaison de bundles Unity (core/unity_bundles.py, demande du
29/09/2026) : diff PUR testable sans UnityPy + lecture container si
UnityPy est installe (dependance optionnelle)."""
import pytest

from core.unity_bundles import BundleDiff, diff_asset_maps


def test_diff_pure_added_removed_changed_same():
    a = {"x/prefab1.prefab": "GameObject", "x/tex1.png": "Texture2D",
         "x/mesh1": "Mesh"}
    b = {"x/prefab1.prefab": "GameObject", "x/tex1.png": "Mesh",
         "x/new.png": "Texture2D"}
    d = diff_asset_maps(a, b)
    assert d.added == {"x/new.png": "Texture2D"}
    assert d.removed == {"x/mesh1": "Mesh"}
    assert d.changed == {"x/tex1.png": ("Texture2D", "Mesh")}
    assert d.same == 1
    assert (d.na, d.nb) == (3, 3)
    assert d.differences == 3


def test_diff_empty_maps():
    d = diff_asset_maps({}, {})
    assert d.differences == 0 and d.same == 0 and (d.na, d.nb) == (0, 0)


def test_bundle_diff_dataclass_defaults():
    d = BundleDiff()
    assert d.added == {} and d.removed == {} and d.changed == {}
    assert d.same == 0 and d.differences == 0


def test_bundle_assets_non_bundle_file(tmp_path):
    """Comportement documente : UnityPy ne leve PAS sur un non-bundle, il
    rend un container VIDE — le dialogue affiche l'avertissement."""
    pytest.importorskip("UnityPy")
    from core.unity_bundles import bundle_assets
    f = tmp_path / "notabundle.bin"
    f.write_text("ceci n'est pas un bundle", encoding="utf-8")
    assert bundle_assets(f) == {}


def test_compare_bundles_missing_module(monkeypatch):
    """compare_bundles leve ValueError('UnityPy') si le module absent —
    le dialogue traduit en message d'installation."""
    import sys
    from core import unity_bundles
    monkeypatch.setitem(sys.modules, "UnityPy", None)
    with pytest.raises(ValueError) as e:
        unity_bundles.bundle_assets(__file__)   # fichier quelconque
    assert str(e.value) == "UnityPy"


def test_trouver_bundle_ordre_des_racines(tmp_path):
    """Un bundle se cherche dans CE bundle : `Bundles/` du jeu, puis
    `SharedData/Content/Bundles/` d'un scenario (ou vivent les bundles
    custom : eden_blockmodels...), puis `Content/Bundles/`."""
    from core.unity_bundles import trouver_bundle
    jeu, scen = tmp_path / "jeu", tmp_path / "scen"
    (jeu / "Bundles").mkdir(parents=True)
    (scen / "SharedData" / "Content" / "Bundles").mkdir(parents=True)
    (jeu / "Bundles" / "models").write_bytes(b"x")
    (scen / "SharedData" / "Content" / "Bundles" / "eden_blockmodels"
     ).write_bytes(b"x")
    assert trouver_bundle("eden_blockmodels", [scen]) == \
        scen / "SharedData/Content/Bundles/eden_blockmodels"
    # le bundle du jeu n'est pas dans le scenario : la 2e racine le trouve
    assert trouver_bundle("models", [scen, jeu]) == jeu / "Bundles/models"
    assert trouver_bundle("absent", [scen, jeu]) is None


class _Ptr:
    def __init__(self, obj):
        self._obj = obj
        self.path_id = 0 if obj is None else id(obj)   # pointeur NUL = materiau efface

    def read(self):
        return self._obj


class _Go:
    def __init__(self, actif, *composants):
        self.m_IsActive, self.m_Components = actif, [_Ptr(c) for c in composants]


class Transform:
    def __init__(self, *enfants):
        self.m_GameObject, self.m_Children = None, [_Ptr(e) for e in enfants]


class MeshRenderer:
    def __init__(self, actif, *materiaux):
        self.m_Enabled, self.m_Materials = actif, [_Ptr(m) for m in materiaux]


class SkinnedMeshRenderer(MeshRenderer):
    pass


def _noeud(actif, *enfants, rendus=()):
    """Un GameObject actif/inactif portant son Transform (ses `enfants`) et
    ses `rendus` — la structure reelle : le Transform est UN composant du GO."""
    tr = Transform(*enfants)
    tr.m_GameObject = _Ptr(_Go(actif, tr, *rendus))
    return tr


def test_emplacements_vides_compte_les_rendus_actifs_seuls():
    """Vecu 13/12 (baies hydroponiques de Frontier) : un materiau Unity
    recree sous un nom deja pris EFFACE le premier, deja reference —
    l'emplacement reste vide et la piece ne se dessine pas. Ne comptent que
    les rendus ACTIFS : un maillage de collision au rendu coupe (GeneratorMST3
    de Frontier) ou pose sous un GameObject inactif ne dessine jamais."""
    from core.unity_bundles import _emplacements_vides
    materiau = object()
    tige = _noeud(True, rendus=(MeshRenderer(True, materiau),))
    collision = _noeud(True, rendus=(MeshRenderer(False, None),))
    cache = _noeud(False, rendus=(MeshRenderer(True, None),))
    feuille = _noeud(True, rendus=(SkinnedMeshRenderer(True, materiau, None, materiau),))
    sans = _noeud(True, rendus=(MeshRenderer(False),))
    racine = _noeud(True, tige, collision, cache, feuille, sans)
    racine.m_Children.append(_Ptr(racine))            # un cycle ne bloque pas
    assert _emplacements_vides(_Ptr(racine)) == 1
    feuille.m_GameObject.read().m_Components[1].read().m_Materials[1] = _Ptr(materiau)
    assert _emplacements_vides(_Ptr(racine)) == 0
    assert _emplacements_vides(_Ptr(None)) == 0
