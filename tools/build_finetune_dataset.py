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

"""Construit le dataset chat (JSONL) pour le fine-tuning Empyrion.

Sources : code et docs du depot, fiches du cerveau, doc de modding Eleon
(HTML Doxygen), configurations ECF vanilla et des scenarios, missions PDA.
Sortie : train.jsonl / val.jsonl / stats.json / samples.txt.

    python tools/build_finetune_dataset.py --out C:/Dev/finetune_empyrion/data
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = Path("C:/Program Files (x86)/Steam/steamapps/common/"
            "Empyrion - Galactic Survival")
BRAIN = Path("C:/ZCODE_BRAIN")
OWN_SCENARIOS = (Path("C:/Dev/Frontier-FR"), Path("C:/Dev/RE2-FR"))
MODELS = Path("C:/Dev/EmpyrionModels")
OUT = Path("C:/Dev/finetune_empyrion/data")

SYSTEM = ("Tu es un expert d'Empyrion Galactic Survival et de l'editeur de "
          "scenarios Empyrion Scenario Editor : syntaxe ECF, PDA, playfields, "
          "prefabs Unity, pieges du moteur et outils Python de l'editeur. "
          "Reponds en francais, precisement, sans blabla.")

# Volumes par source (avant dedup). --scale multiplie tout.
CAPS = {
    "brain": 700,
    "docs": 500,
    "code": 4000,
    "eleon_api": 200,
    "ecf_props": 400,
    "ecf_vanilla": 1800,
    "ecf_own": 2500,
    "pda": 900,
    "cs_models": 120,
    "eleon_docs": 160,
    "engine": 200,
    "qa": 2000,
}
MAX_CHARS = 6000
# Sources ou les listes geantes (recopie d'enumeration) n'apprennent rien
FILTER_TAGS = {"brain", "docs", "engine"}


def listish(text: str) -> bool:
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if not lines:
        return True
    huge = sum(1 for ln in lines if ln.count(",") >= 12)
    short = sum(1 for ln in lines if len(ln) < 20)
    return huge >= 2 or (len(lines) > 60 and short > len(lines) * 0.5)


def read(p: Path) -> str:
    try:
        t = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    return t.replace("\r\n", "\n").replace("\r", "\n")


def clean(t: str) -> str:
    lines = [ln.rstrip() for ln in t.split("\n")]
    out, blanks = [], 0
    for ln in lines:
        blanks = blanks + 1 if not ln.strip() else 0
        if blanks < 3:
            out.append(ln)
    return "\n".join(out).strip()


def fit(t: str, max_chars: int = MAX_CHARS) -> str:
    """Coupe sur une frontiere de ligne, jamais en plein milieu."""
    if len(t) <= max_chars:
        return t
    cut = t.rfind("\n", 0, max_chars)
    return t[:cut if cut > max_chars // 2 else max_chars].rstrip()


# ---------------------------------------------------------------- fiches cerveau
GENE = re.compile(r"<!--gene(.*?)-->", re.S)


def fiches(path: Path):
    for md in sorted(path.glob("*.md")):
        text = read(md)
        m = GENE.search(text)
        if not m:
            continue
        head = {}
        for ln in m.group(1).splitlines():
            if ":" in ln:
                k, _, v = ln.partition(":")
                head[k.strip()] = v.strip()
        subject, kind = head.get("s"), head.get("t")
        body = clean(text[m.end():])
        if not subject:
            continue
        # reponse courte : la ligne `v` de l'en-tete (le fait en une phrase)
        short = head.get("v", "")
        if len(short) >= 40:
            yield "brain", (f"En une phrase, quel est le point clé sur "
                            f"« {subject} » ?"), short
        if kind == "piege":
            ask = (f"Piege Empyrion : « {subject} ». Donne le symptome, la "
                   "cause et le correctif.")
            fix = re.search(r"(?ms)^##\s*(?:CORRECTIF|Correctif|FIX|Fix)\s*$\n(.*?)(?=^## |\Z)",
                            body)
            if fix:
                yield "brain", (f"Correctif du piege « {subject} » : que "
                                "faut-il faire ?"), fit(clean(fix.group(1)), 900)
        elif kind == "decision":
            ask = f"Quelle decision a ete prise sur « {subject} » et pourquoi ?"
        else:
            ask = f"Explique en detail : {subject}."
        if len(body) >= 80:
            yield "brain", ask, fit(body, 2500)


def limites_pairs(path: Path):
    """Une paire courte par piege moteur : symptome -> cause -> correctif."""
    for part in re.split(r"(?m)^(?=## )", read(path)):
        part = clean(part)
        if not part.startswith("## ") or len(part) < 120:
            continue
        title = part.splitlines()[0].lstrip("# ").strip()
        body = part.split("\n", 1)[1] if "\n" in part else ""
        yield "engine", (f"Empyrion — « {title} ». Quel est le symptome, la "
                         "cause et le correctif ?"), fit(clean(body), 1200)


# ------------------------------------------------------------------- docs depot
def doc_chunks(path: Path):
    for md in sorted(path.glob("*.md")):
        text = read(md)
        for part in re.split(r"(?m)^(?=## )", text):
            part = clean(part)
            if len(part) < 200 or part.startswith("# ") and len(part) < 400:
                continue
            head = part.splitlines()[0].lstrip("# ").strip()
            yield "docs", (f"Documentation interne du projet Empyrion "
                           f"Scenario Editor — « {head} » ({md.name}). "
                           "Explique precisement."), part


# ------------------------------------------------------------------- code depot
def py_pairs(root: Path):
    for folder in ("core", "tools", "gui", "cli"):
        for py in sorted((root / folder).rglob("*.py")):
            if "__pycache__" in py.parts:
                continue
            src = read(py)
            try:
                tree = ast.parse(src)
            except SyntaxError:
                continue
            rel = py.relative_to(root).as_posix()
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                doc = ast.get_docstring(node)
                seg = ast.get_source_segment(src, node) or ""
                if not doc or len(doc.strip()) < 20 or seg.count("\n") < 4:
                    continue
                first = doc.strip().splitlines()[0][:160]
                yield "code", (f"Ecris la fonction Python `{node.name}` de "
                               f"`{rel}`. Role : {first}"), seg


# ------------------------------------------------------------- doc Eleon (HTML)
SKIP_TAGS = {"script", "style"}
TITLE = re.compile(r"<title>(.*?)</title>", re.S)
TITLE_TAIL = re.compile(r"\s+(Class|Struct|Member List|Reference|"
                        r"Collaboration diagram|Member List).*$", re.S)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip and len(data.strip()) > 1:
            self.out.append(data.strip())


NOISE = re.compile(r"(Empyrion Modding|\[WIP\]|Member List$|Class Reference|"
                   r"Struct Reference|^This is the complete list of members|"
                   r"including all inherited members|^List of all members|"
                   r"^Public Member Functions|^Private Member Functions|"
                   r"^Public Attributes|^Private Attributes|"
                   r"^Detailed Description|^Member Function Documentation|"
                   r"^◆ |^Definition at line|Generated by|Generated on|"
                   r"^Here is the call graph|^The documentation for this|"
                   r"^Go to the source code|^Protected Member Functions|"
                   r"^Static Public Member Functions)")


def html_text(p: Path) -> tuple[str, str]:
    raw = read(p)
    m = TITLE.search(raw)
    title = clean(m.group(1)) if m else ""
    parser = _Text()
    try:
        parser.feed(raw)
    except Exception:
        return "", ""
    lines = [ln for ln in parser.out if not NOISE.search(ln)]
    return clean("\n".join(lines)), title


def eleon_pages(roots):
    for root in roots:
        pages = []
        for pat in ("class_*.html", "struct_*.html", "page_*.html"):
            pages += sorted(root.glob(pat))
        for p in pages:
            if p.stem.endswith("-members"):
                continue
            text, title = html_text(p)
            if len(text) < 300:
                continue
            name = TITLE_TAIL.sub("", title).strip() or p.stem
            yield "eleon_api", (f"API de modding Empyrion (documentation "
                                f"Eleon) — {name}. Donne les membres, "
                                "signatures et l'usage."), text


# ------------------------------------------------------------------------ ECF
ECF_NAME = re.compile(r"\b(?:Block|Item|Template)\s+(?:Id:\s*\d+,\s*)?Name:\s*([\w]+)")


def ecf_entries(p: Path):
    depth, buf = 0, []
    for ln in read(p).split("\n"):
        if not buf:
            if ln.lstrip().startswith("{"):
                buf, depth = [ln], ln.count("{") - ln.count("}")
            continue
        buf.append(ln)
        depth += ln.count("{") - ln.count("}")
        if depth <= 0:
            block = clean("\n".join(buf))
            buf, depth = [], 0
            if 2 <= block.count("\n") <= 80:
                yield block


def ecf_pairs(p: Path, tag: str):
    for block in ecf_entries(p):
        m = ECF_NAME.search(block.split("\n", 1)[0])
        label = m.group(1) if m else block.split("\n", 1)[0][:60]
        yield tag, (f"Ecris l'entree ECF `{label}` ({p.name}) telle qu'elle "
                    "apparait dans la configuration du scenario."), block


PROP = re.compile(r"^#\s{0,3}([A-Za-z][A-Za-z0-9_]*)\s*[:=]\s*(\S.*)$")


def ecf_props(p: Path):
    for ln in read(p).split("\n"):
        m = PROP.match(ln.rstrip())
        if not m:
            continue
        name, desc = m.group(1), m.group(2).strip()
        if len(desc) < 40 or desc.startswith(("http", "-")):
            continue
        yield "ecf_props", (f"En configuration Empyrion (.ecf), a quoi sert "
                            f"la propriete `{name}` ? Donne format et exemple."), \
            f"{name}: {desc}"
        yield "ecf_props", (f"Quelle est la signification de la cle ECF "
                            f"`{name}` ?"), f"{name}: {desc}"


# ------------------------------------------------------------------------ PDA
CHAPTER = re.compile(r"(?m)^  - ChapterTitle: ")


def pda_pairs(p: Path, scenario: str):
    text = read(p)
    if not text:
        return
    yield "pda", (f"Quelle est la structure d'un fichier PDA.yaml Empyrion ? "
                  f"Exemple du scenario {scenario}."), fit(text, 4000)
    for i, chunk in enumerate(CHAPTER.split(text)[1:], 1):
        chunk = clean("  - ChapterTitle: " + chunk)
        if len(chunk) < 60:
            continue
        cat = re.search(r"(?m)^\s+Category:\s*(\w+)", chunk)
        yield "pda", (f"Ecris un chapitre PDA (scenario {scenario}, chapitre "
                      f"{i}, categorie {cat.group(1) if cat else '?'}) : "
                      "structure YAML complete."), chunk


# --------------------------------------------------------------- C# des modeles
def cs_pairs(root: Path):
    for p in sorted(root.rglob("Setup*.cs")):
        if "Library" in p.parts or "Temp" in p.parts:
            continue
        yield "cs_models", (f"Script Unity `{p.name}` du pipeline de prefabs "
                            "Empyrion. Explique et reproduis la construction."), \
            fit(clean(read(p)))
    for md in sorted(root.glob("*.md")):
        text = clean(read(md))
        if len(text) > 500:
            yield "cs_models", (f"Pipeline de modeles Empyrion (Blender, "
                                f"Unity, bundle) — {md.name}. Resume les "
                                "regles et les pieges."), text


# ------------------------------------------------------------------ QA ecrites
def qa_pairs(folder: Path):
    """Paires ecrites a la main : tools/finetune_qa/*.jsonl -> {"q","a"}."""
    for p in sorted(folder.glob("*.jsonl")):
        for line in read(p).splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            q, a = row.get("q", ""), row.get("a", "")
            if q and a:
                yield "qa", q, a


# -------------------------------------------------------------------- assemblage
def build(source_roots: dict, caps: dict, out: Path) -> dict:
    seen: set[str] = set()
    rows, stats = [], {}
    dropped = {"dup": 0, "court": 0, "liste": 0}

    def add(tag: str, ask: str, ans: str):
        ans, ask = clean(ans), clean(ask)
        if len(ans) < 60 or len(ask) < 10:
            dropped["court"] += 1
            return
        if tag in FILTER_TAGS and listish(ans):
            dropped["liste"] += 1
            return
        ans = fit(ans)
        key = hashlib.sha1((ask + "\n" + ans).encode()).hexdigest()
        if key in seen:
            dropped["dup"] += 1
            return
        if len(stats.setdefault(tag, [])) >= caps.get(tag, 0):
            return
        seen.add(key)
        stats[tag].append(len(ans) + len(ask))
        rows.append({"messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": ask},
            {"role": "assistant", "content": ans}], "source": tag})

    repo = source_roots["repo"]
    for gen in (fiches(source_roots["brain"] / "projects" / "empyrion-editor"),
                doc_chunks(repo / "docs"),
                limites_pairs(repo / "docs" / "limites_moteur.md"),
                qa_pairs(source_roots["qa"]),
                py_pairs(repo),
                eleon_pages(source_roots["eleon"]),
                ecf_pairs_vanilla(source_roots["game"]),
                eleon_config_docs(source_roots["game"]),
                ecf_pairs_own(source_roots["own"]),
                pda_pairs_all(source_roots["game"], source_roots["own"]),
                cs_pairs(source_roots["models"])):
        for tag, ask, ans in gen:
            add(tag, ask, ans)

    random.Random(42).shuffle(rows)
    val = [r for r in rows if int(hashlib.sha1(
        r["messages"][2]["content"].encode()).hexdigest(), 16) % 100 < 3]
    train = [r for r in rows if r not in val]

    out.mkdir(parents=True, exist_ok=True)
    for name, data in (("train.jsonl", train), ("val.jsonl", val)):
        with (out / name).open("w", encoding="utf-8", newline="\n") as fh:
            for row in data:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    report = {"total": len(rows), "train": len(train), "val": len(val),
              "chars": sum(len(r["messages"][1]["content"]) +
                           len(r["messages"][2]["content"]) for r in rows) // 4,
              "dropped": dropped,
              "sources": {k: {"n": len(v), "chars": sum(v),
                              "tok_est": sum(v) // 4}
                          for k, v in sorted(stats.items())}}
    (out / "stats.json").write_text(json.dumps(report, indent=1), "utf-8")
    with (out / "samples.txt").open("w", encoding="utf-8") as fh:
        for tag in sorted(stats):
            row = next(r for r in rows if r["source"] == tag)
            fh.write(f"### {tag}\nUSER: {row['messages'][1]['content']}\n"
                     f"ASSISTANT: {row['messages'][2]['content'][:700]}\n\n")
    return report


def ecf_pairs_vanilla(game: Path):
    cfg = game / "Content" / "Configuration"
    for p in sorted(cfg.glob("*.ecf")):
        yield from ecf_props(p)
        if p.name in ("BlocksConfig.ecf", "Templates.ecf", "ItemsConfig.ecf",
                      "Dialogues.ecf", "TokenConfig.ecf"):
            yield from ecf_pairs(p, "ecf_vanilla")


def eleon_config_docs(game: Path):
    """Dialogues, tokens, SQL : les .md/.txt de Content/Configuration."""
    cfg = game / "Content" / "Configuration"
    for p in sorted(cfg.glob("*.md")) + sorted(cfg.glob("*.txt")):
        text = read(p)
        if len(text) < 500:
            continue
        parts = re.split(r"(?m)^(?=#{1,3} )", text)
        if len(parts) == 1:
            parts = [text]
        for part in parts:
            part = clean(part)
            if len(part) < 200:
                continue
            head = part.splitlines()[0].lstrip("# ").strip() or p.stem
            yield "eleon_docs", (f"Documentation Eleon ({p.name}) — « {head} ». "
                                 "Explique et donne un exemple concret."), part


def ecf_pairs_own(own):
    for scen in own:
        for cfg in sorted((scen / "Content" / "Configuration").glob("*.ecf")):
            yield from ecf_pairs(cfg, "ecf_own")
        for pf in sorted((scen / "Playfields").rglob("*.ecf"))[:40]:
            yield from ecf_pairs(pf, "ecf_own")


def pda_pairs_all(game: Path, own):
    seen = set()
    files = list((game / "Content" / "Scenarios").glob("*/Extras/PDA/PDA.yaml"))
    files += [s / "Extras" / "PDA" / "PDA.yaml" for s in own]
    for p in files:
        key = p.parent.parent.parent.name
        if key in seen:
            continue
        seen.add(key)
        yield from pda_pairs(p, key)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--scale", type=float, default=1.0,
                    help="multiplie les volumes par source")
    ap.add_argument("--game", type=Path, default=GAME)
    a = ap.parse_args(argv)
    roots = {
        "repo": ROOT,
        "brain": BRAIN,
        "game": a.game,
        "own": () if not all(p.is_dir() for p in OWN_SCENARIOS) else OWN_SCENARIOS,
        "models": MODELS,
        "eleon": (a.game / "Content" / "Extras" / "Modding Doc" / "html",
                  a.game / "Content" / "Extras" / "PdaScriptDoc" / "html"),
        "qa": ROOT / "tools" / "finetune_qa",
    }
    caps = {k: max(1, int(v * a.scale)) for k, v in CAPS.items()}
    report = build(roots, caps, a.out)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
