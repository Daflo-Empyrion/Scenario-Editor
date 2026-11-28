# -*- coding: utf-8 -*-
"""Test A14 : ItemsCrafted exige des machines dans Names / l'item dans Types."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.csv_handler import parse_csv_text  # noqa: E402
from core.pda import validation as V  # noqa: E402
from core.pda.model import PdaModel  # noqa: E402
from core.yamllite.parser import parse_yaml_text  # noqa: E402

YAML = (
    "Chapters:\n"
    "  - ChapterTitle: Chap\n"
    "    Tasks:\n"
    "      - TaskTitle: Tbad\n"
    "        Actions:\n"
    "          - ActionTitle: Abad\n"
    "            Check: ItemsCrafted\n"
    "            Names:\n"
    "              - SurvivalTool\n"
    "            Amount: 1\n"
    "      - TaskTitle: Tgood\n"
    "        Actions:\n"
    "          - ActionTitle: Agood\n"
    "            Check: ItemsCrafted\n"
    "            Names:\n"
    "              - FoodProcessorV2\n"
    "            Types:\n"
    "              - Medikit01\n"
    "            Amount: 1\n"
)


def test_a14_items_crafted_names_sans_machine(tmp_path):
    """Vecu 27/11 : Names = nom d'ITEM (SurvivalTool) dans un ItemsCrafted
    -> « Cannot create 'ItemsCrafted' event » + NRE IsRequiredType au craft.
    Les machines vont dans Names, l'item fabrique dans Types (corpus)."""
    pda = tmp_path / "Extras" / "PDA"
    pda.mkdir(parents=True)
    (pda / "PDA.yaml").write_text(YAML, encoding="utf-8")
    (pda / "PDA.csv").write_text("KEY,English,Français\n", encoding="utf-8")
    m = PdaModel(parse_yaml_text(YAML), parse_csv_text(
        "KEY,English,Français\n", "utf-8") if False else parse_csv_text(
        (pda / "PDA.csv").read_text("utf-8")))
    issues = [i for i in V.validate_model(m) if i.code == "PDA-A14"]
    assert len(issues) == 1
    assert "Tbad" in issues[0].path
    assert issues[0].severity == "warning"
