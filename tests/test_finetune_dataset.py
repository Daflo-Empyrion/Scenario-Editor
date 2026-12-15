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

"""Dataset de fine-tuning : parseurs ECF/PDA/docs et sortie JSONL."""
import json

from tools.build_finetune_dataset import build, ecf_entries, pda_pairs

GENE = """<!--gene
id: projects/x/piege-test
t: piege
s: collider du prefab
p: bloc inretirable
v: collider sur enfant -> visee vide ; le mettre sur la racine
tags: blocs
st: active
from: 2026-11-21
to:
supersedes:
hits: 0
last: 2026-11-21
-->

# Collider

## SYMPTOME
Bloc visible mais impossible a viser.

## CAUSE
BoxCollider sur un enfant nu.

## CORRECTIF
Deplacer le collider sur la racine du prefab.
"""

ECF = """# Class: RepairStation    ; Requires VolumeCapacity to be set for the whole thing
{ +Block Id: 207, Name: Frontier_Console
  Class: NPCDialogue
  SizeInBlocks: "2,1,1"
}
{ +Block Id: 208, Name: Frontier_Petite
  Class: NPCDialogue
}
"""

PDA = """Chapters:
  - ChapterTitle: pda_a
    Category: SoloMission
    Tasks:
      - TaskTitle: pda_b
        Actions:
          - ActionTitle: pda_c
  - ChapterTitle: pda_d
    Category: FAQ
    Tasks:
      - TaskTitle: pda_e
        Description: pda_f
"""

PY = '''"""Module de test."""


def calcul_long(x):
    """Calcule une valeur utile pour le scenario et ses blocs."""
    total = 0
    for i in range(x):
        total += i * 2
    return total
'''


def _tree(tmp_path):
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "core").mkdir()
    (repo / "docs" / "doc.md").write_text(
        "## Blocs custom\n\n" + "Une entree ECF decrit un bloc." * 12 + "\n",
        "utf-8")
    (repo / "core" / "mod.py").write_text(PY, "utf-8")

    brain = tmp_path / "brain"
    (brain / "projects" / "empyrion-editor").mkdir(parents=True)
    (brain / "projects" / "empyrion-editor" / "f.md").write_text(GENE, "utf-8")

    game = tmp_path / "game"
    (game / "Content" / "Configuration").mkdir(parents=True)
    (game / "Content" / "Configuration" / "BlocksConfig.ecf").write_text(ECF, "utf-8")
    scen = game / "Content" / "Scenarios" / "Test" / "Extras" / "PDA"
    scen.mkdir(parents=True)
    (scen / "PDA.yaml").write_text(PDA, "utf-8")

    own = tmp_path / "own"
    (own / "Content" / "Configuration").mkdir(parents=True)
    (own / "Content" / "Configuration" / "BlocksConfig.ecf").write_text(ECF, "utf-8")

    models = tmp_path / "models"
    models.mkdir()
    (models / "SetupTest.cs").write_text(
        "// setup\npublic static class SetupTest { }\n", "utf-8")

    qa = tmp_path / "qa"
    qa.mkdir()
    (qa / "faits.jsonl").write_text(
        '{"q": "Quelle cle ECF definit la classe ?", '
        '"a": "Class: NPCDialogue, c\'est la classe de comportement du bloc."}\n',
        "utf-8")

    return {"repo": repo, "brain": brain, "game": game, "own": (own,),
            "models": models, "eleon": (), "qa": qa}


def test_ecf_entries_lit_les_blocs():
    import tempfile
    from pathlib import Path
    p = Path(tempfile.mkdtemp()) / "BlocksConfig.ecf"
    p.write_text(ECF, "utf-8")
    blocks = list(ecf_entries(p))
    assert len(blocks) == 2
    assert "Frontier_Console" in blocks[0] and blocks[1].endswith("}")


def test_pda_decoupe_par_chapitre():
    import tempfile
    from pathlib import Path
    p = Path(tempfile.mkdtemp()) / "PDA.yaml"
    p.write_text(PDA, "utf-8")
    pairs = list(pda_pairs(p, "Test"))
    assert len(pairs) == 3          # 1 structure + 2 chapitres
    assert "Category: FAQ" in pairs[2][2]


def test_build_produit_un_dataset_valide(tmp_path):
    roots = _tree(tmp_path)
    caps = {"brain": 5, "docs": 5, "code": 5, "eleon_api": 5, "ecf_props": 5,
            "ecf_vanilla": 5, "ecf_own": 5, "pda": 5, "cs_models": 5,
            "qa": 5}
    out = tmp_path / "out"
    stats = build(roots, caps, out)

    rows = [json.loads(ln) for ln in (out / "train.jsonl").read_text("utf-8").splitlines()]
    assert rows and stats["total"] == len(rows) + stats["val"]
    for row in rows:
        assert [m["role"] for m in row["messages"]] == ["system", "user", "assistant"]
        assert 60 <= len(row["messages"][2]["content"]) <= 6000
    tags = {r["source"] for r in rows}
    assert {"code", "docs", "brain", "ecf_vanilla", "pda", "qa"} <= tags
    # dedup : le meme bloc ECF dans deux scenarios ne passe qu'une fois
    assert stats["dropped"]["dup"] > 0
