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

"""Equilibrage du scenario en un clic (conception : MODULE_EQUILIBRAGE.md,
demande du 24/09/2026) : regles avec politiques (conserve / vanille /
plafond), APERCU MODIFIABLE des changements proposes, application avec
backups, undo espace de travail et rechargement des onglets ouverts."""
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDialog,
                             QHBoxLayout, QLabel, QPushButton,
                             QDoubleSpinBox, QStyledItemDelegate,
                             QTableWidget, QTableWidgetItem, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout)

from core.balance_rules import (FAMILLES, POLICIES, RULE_CATALOG, TOUT,
                                BalanceConfig, apply_proposals,
                                load_inventory, propose_changes)
from core.i18n import t
from gui.module_info import add_info_button
from gui.window_geometry import track

COL_NEW = 4


class _NewValueDelegate(QStyledItemDelegate):
    """Seule la colonne « Nouveau » accepte l'edition (les flags
    QTreeWidgetItem sont valables pour TOUTES les colonnes)."""

    def createEditor(self, parent, option, index):
        if index.column() != COL_NEW:
            return None
        return super().createEditor(parent, option, index)


class _FamillesDialog(QDialog):
    """Valeurs par famille d'une regle : « Tout » en PREMIERE ligne (une
    seule valeur pour tous), puis une case par famille. Cocher « Tout »
    desactive les autres lignes — on n'a jamais a cocher 15 familles."""

    def __init__(self, rule: str, valeurs: dict, defaut: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("balance.families_title", rule=rule))
        self.resize(420, 520)
        self.rule = rule
        self._defaut = defaut
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(t("balance.families_help", rule=rule)))
        self.table = QTableWidget(len(FAMILLES) + 1, 2)
        self.table.setHorizontalHeaderLabels(
            [t("balance.col_family"), t("balance.col_value")])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 240)
        self._spins = {}
        lignes = [(TOUT, t("balance.all_families"))] + [
            (f, f) for f in FAMILLES]
        for i, (cle, libelle) in enumerate(lignes):
            case = QTableWidgetItem(libelle)
            case.setFlags(Qt.ItemFlag.ItemIsUserCheckable
                          | Qt.ItemFlag.ItemIsEnabled)
            actif = cle in valeurs or (not valeurs and cle == TOUT)
            case.setCheckState(Qt.CheckState.Checked if actif
                               else Qt.CheckState.Unchecked)
            self.table.setItem(i, 0, case)
            spin = QDoubleSpinBox()
            spin.setDecimals(2)
            spin.setGroupSeparatorShown(True)
            spin.setMaximum(1_000_000_000)
            spin.setValue(float(valeurs.get(cle, defaut)))
            spin.setEnabled(actif)
            self._spins[cle] = spin
            self.table.setCellWidget(i, 1, spin)
        self.table.item(0, 0).setCheckState(
            Qt.CheckState.Checked if not valeurs
            or TOUT in valeurs else Qt.CheckState.Unchecked)
        self._maj = False
        self.table.itemChanged.connect(self._sur_case)
        lay.addWidget(self.table, 1)
        btn = QPushButton(t("balance.families_ok"))
        btn.setObjectName("primaryButton")
        btn.clicked.connect(self._ok)
        lay.addWidget(btn)
        self._sur_case(self.table.item(0, 0))

    def _sur_case(self, item):
        if item is None or item.column() != 0 or self._maj:
            return
        self._maj = True
        try:
            self._appliquer_cases()
        finally:
            self._maj = False

    def _appliquer_cases(self):
        tout = self.table.item(0, 0).checkState() == Qt.CheckState.Checked
        for i in range(1, self.table.rowCount()):
            it = self.table.item(i, 0)
            if tout:
                it.setCheckState(Qt.CheckState.Unchecked)
            it.setFlags(Qt.ItemFlag.ItemIsUserCheckable
                        | Qt.ItemFlag.ItemIsEnabled if not tout
                        else Qt.ItemFlag.ItemIsEnabled)
            spin = self.table.cellWidget(i, 1)
            if spin is not None:
                spin.setEnabled(not tout and
                                it.checkState() == Qt.CheckState.Checked)
        self._spins[TOUT].setEnabled(tout)

    def resultat(self) -> tuple:
        """(valeur globale, exceptions par famille). La valeur globale reste
        celle de la LIGNE de la regle : la memoriser ici aussi la faisait
        ecraser ensuite un 50 000 tape dans la ligne (vecu 05/12 : apercu a
        1000 alors que la ligne affichait 50 000)."""
        tout = self._spins[TOUT].value()
        if self.table.item(0, 0).checkState() == Qt.CheckState.Checked:
            return tout, {}
        out = {}
        for i, fam in enumerate(FAMILLES, start=1):
            if self.table.item(i, 0).checkState() == Qt.CheckState.Checked:
                out[fam] = self._spins[fam].value()
        return tout, out

    def _ok(self):
        self.accept()


class BalanceDialog(QDialog):
    """Etape 1 : regles + politiques ; Etape 2 : apercu coche des
    changements ; application atomique avec backups et undo."""

    def __init__(self, main_window, parent=None):
        from PyQt6.QtWidgets import QWidget
        qt_parent = parent if isinstance(parent, QWidget) else (
            main_window if isinstance(main_window, QWidget) else None)
        super().__init__(qt_parent)
        self.setWindowTitle(t("balance.title"))
        self.main_window = main_window
        self._inv = None
        self._proposals = []
        track(self, "balance", (900, 620))
        self._build_ui()

    # ------------------------------------------------------------- interface

    def _build_ui(self):
        lay = QVBoxLayout(self)
        add_info_button(lay, "balance1.info_html")
        lay.addWidget(QLabel(t("balance.intro")))

        row = QHBoxLayout()
        row.addWidget(QLabel(t("balance.preset_label")))
        self.combo_preset = QComboBox()
        self.combo_preset.addItem(t("balance.preset_custom"))
        self.combo_preset.addItem(t("balance.preset_vanille"))
        self.combo_preset.currentIndexChanged.connect(self._apply_preset)
        row.addWidget(self.combo_preset, 1)
        lay.addLayout(row)

        # regles groupees, dans une zone defilante (24 proprietes)
        from PyQt6.QtWidgets import QScrollArea, QWidget
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QVBoxLayout(inner)
        form.setSpacing(2)
        self._rule_policies = {}
        self._rule_values = {}
        self._rule_familles = {}
        self._rule_fam_labels = {}
        current_group = None
        for spec in RULE_CATALOG:
            if spec.group != current_group:
                current_group = spec.group
                gl = QLabel(t(current_group))
                gl.setStyleSheet("font-weight: 700; margin-top: 6px;")
                form.addWidget(gl)
            rrow = QHBoxLayout()
            lbl = QLabel(spec.key)
            lbl.setMinimumWidth(190)
            rrow.addWidget(lbl)
            combo = QComboBox()
            for pol in POLICIES:
                combo.addItem(t(f"balance.policy_{pol}"), pol)
            combo.setCurrentIndex(0)
            rrow.addWidget(combo, 1)
            spin = QDoubleSpinBox()
            spin.setDecimals(2)
            spin.setGroupSeparatorShown(True)
            spin.setMaximum(1_000_000_000)
            spin.setValue(spec.plafond)
            sync = self._make_rule_sync(spec, combo, spin)
            combo.currentIndexChanged.connect(sync)
            # changer un reglage apres l'analyse rend l'apercu PERIME :
            # on le vide plutot que de laisser croire que rien ne marche
            combo.currentIndexChanged.connect(self._sur_regle_changee)
            spin.valueChanged.connect(self._sur_regle_changee)
            sync()
            rrow.addWidget(spin)
            btn_fam = QPushButton(t("balance.families_btn"))
            btn_fam.setToolTip(t("balance.families_tip"))
            btn_fam.clicked.connect(
                lambda _=False, r=spec.key: self._ouvrir_familles(r))
            rrow.addWidget(btn_fam)
            lbl_fam = QLabel(t("balance.all_families"))
            lbl_fam.setMinimumWidth(90)
            rrow.addWidget(lbl_fam)
            self._rule_familles[spec.key] = {}
            self._rule_fam_labels[spec.key] = lbl_fam
            form.addLayout(rrow)
            self._rule_policies[spec.key] = combo
            self._rule_values[spec.key] = spin
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        self.btn_analyze = QPushButton(t("epb.analyze"))
        self.btn_analyze.setObjectName("primaryButton")
        self.btn_analyze.clicked.connect(self._analyze)
        lay.addWidget(self.btn_analyze)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([t("balance.col_file"),
                                   t("balance.col_block"),
                                   t("balance.col_prop"),
                                   t("balance.col_old"),
                                   t("balance.col_new")])
        self.tree.setItemDelegate(_NewValueDelegate(self.tree))
        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tree.headerItem().setToolTip(COL_NEW, t("balance.new_tip"))
        self.tree.setColumnWidth(0, 220)
        self.tree.setColumnWidth(1, 240)
        self.tree.setColumnWidth(2, 160)
        self.tree.setColumnWidth(3, 90)
        lay.addWidget(self.tree, 1)

        self.status_label = QLabel("")
        lay.addWidget(self.status_label)

        bottom = QHBoxLayout()
        self.btn_apply = QPushButton(t("balance.apply"))
        self.btn_apply.setObjectName("primaryButton")
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._apply)
        bottom.addWidget(self.btn_apply, 1)
        self.btn_close = QPushButton(t("btn.close"))
        self.btn_close.clicked.connect(self.reject)
        bottom.addWidget(self.btn_close)
        lay.addLayout(bottom)

    def _make_rule_sync(self, spec, combo, spin):
        """Le spin sert de PLAFOND ou de POURCENTAGE selon la politique ;
        sa valeur est reinitialisee a un defaut sensible au changement."""
        def sync(*_args):
            pol = combo.currentData()
            pol_val = ("plafond", "pourcentage", "plancher", "fixer")
            spin.setEnabled(pol in pol_val)
            # Ne PAS ecraser une valeur tapee en changeant de politique : on
            # ne remet le defaut que si la case porte encore le repere de
            # l'autre monde (100 = pourcentage, 0 = vide). Vecu 05/12 : taper
            # 50 000 puis choisir « Fixer a » ramenait la case a 1 000.
            if pol == "pourcentage":
                if spin.value() != 100.0:
                    spin.setValue(100.0)
            elif pol in ("plafond", "plancher", "fixer"):
                if spin.value() in (0.0, 100.0):
                    spin.setValue(spec.plafond)
        return sync

    def _ouvrir_familles(self, rule: str):
        """Valeurs par famille : « Tout » en tete, puis une case par famille."""
        dlg = _FamillesDialog(rule, self._rule_familles.get(rule, {}),
                              self._rule_values[rule].value(), self)
        if not dlg.exec():
            return
        tout, choix = dlg.resultat()
        spin = self._rule_values[rule]
        if abs(spin.value() - tout) > 1e-9:
            spin.setValue(tout)          # la ligne porte la valeur globale
        self._rule_familles[rule] = choix
        self._rule_fam_labels[rule].setText(
            t("balance.all_families") if not choix
            else t("balance.families_count", n=len(choix)))
        self._sur_regle_changee()

    def _sur_regle_changee(self, *_args):
        if self.tree.topLevelItemCount():
            self.tree.clear()
            self._proposals = []
            self.btn_apply.setEnabled(False)
            self.status_label.setText(t("balance.stale"))

    def _apply_preset(self, index: int):
        if index == 1:                       # retour aux valeurs vanille
            for combo in self._rule_policies.values():
                combo.setCurrentIndex(combo.findData("vanille"))

    def _current_config(self) -> BalanceConfig:
        cfg = BalanceConfig()
        for rule, combo in self._rule_policies.items():
            cfg.policies[rule] = combo.currentData()
            cfg.plafonds[rule] = self._rule_values[rule].value()
            cfg.pourcentages[rule] = self._rule_values[rule].value()
            cfg.cibles[rule] = dict(self._rule_familles.get(rule) or {})
        return cfg

    # ------------------------------------------------------------- analyse

    def _paths(self):
        from core.settings import get_vanilla_content_path
        ws = self.main_window.workspace if self.main_window else None
        vanilla = get_vanilla_content_path() or ""
        van = str(Path(vanilla) / "Configuration") if vanilla else ""
        scen = str(Path(ws.working_root) / "Content" / "Configuration") \
            if ws else ""
        return van, scen

    def _analyze(self):
        """Inventaire + propositions, hors thread GUI (gerbe plasma > 1 s)."""
        from gui.busy import run_long
        van, scen = self._paths()
        if not scen:
            self.status_label.setText(t("balance.no_project"))
            return
        cfg = self._current_config()
        self.tree.clear()
        self._inv, self._proposals = run_long(
            self, lambda: self._compute(van, scen, cfg))
        for pr in self._proposals:
            item = QTreeWidgetItem([pr.path.name, f"{pr.block} ({pr.block_id})",
                                    pr.prop, pr.old, pr.new])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                          | Qt.ItemFlag.ItemIsEditable)
            item.setCheckState(0, Qt.CheckState.Checked)
            item.setData(0, Qt.ItemDataRole.UserRole, pr)
            item.setToolTip(COL_NEW, t("balance.new_tip"))
            self.tree.addTopLevelItem(item)
        self.btn_apply.setEnabled(bool(self._proposals))
        self.status_label.setText(
            t("balance.found", n=len(self._proposals))
            if self._proposals else t("balance.none"))

    @staticmethod
    def _compute(van, scen, cfg):
        inv = load_inventory([van], [scen])
        return inv, propose_changes(inv, cfg)

    # ------------------------------------------------------------- application

    def _checked(self):
        """Lignes cochees, avec la valeur « Nouveau » REELLE (l'utilisateur
        peut avoir edite la cellule). Vide = proposition ignoree."""
        out = []
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if item.checkState(0) != Qt.CheckState.Checked:
                continue
            pr = item.data(0, Qt.ItemDataRole.UserRole)
            val = item.text(COL_NEW).strip()
            if not val:
                continue
            if val != pr.new:
                pr.new = val
            out.append(pr)
        return out

    def _apply(self):
        """Capture undo par fichier, ecriture atomique avec .bak, undo
        espace de travail, rechargement des onglets ouverts."""
        from core.workspace_undo import FileStateUndo, capture_file
        from gui.busy import run_long
        from gui.msgboxes import info
        items = self._checked()
        if not items:
            return
        paths = sorted({it.path for it in items})
        priors = {p: capture_file(p) for p in paths}
        done = run_long(self, lambda: apply_proposals(items))
        for path, n in done.items():
            undo = FileStateUndo(
                path, priors[path],
                t("balance.undo_label", file=Path(path).name))
            if self.main_window is not None:
                self.main_window._push_workspace_undo(undo)
                self.main_window._reload_tab_if_open_and_unmodified(path)
        self.btn_apply.setEnabled(False)
        self.status_label.setText(
            t("balance.done", f=len(done),
              n=sum(done.values())) if done else t("balance.none"))
        info(self, t("balance.done_title"),
             t("balance.done_msg", f=len(done), n=sum(done.values())))
