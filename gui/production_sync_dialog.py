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

"""Synchronisation vers le scenario EN PRODUCTION (demande utilisateur
24/09/2026) : a la fermeture de l'application (et depuis le menu Projet),
proposer de copier (remplacer) tous les fichiers modifies dans l'appli
vers le repertoire du scenario que charge le jeu — plus de copier-coller
manuel. Les fichiers ecrases sont sauvegardes avant remplacement."""
import time
from pathlib import Path

from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                             QFileDialog, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QPushButton, QVBoxLayout)

from core.i18n import t
from gui.module_info import add_info_button
from gui.window_geometry import track


class ProductionSyncDialog(QDialog):
    """Liste les fichiers modifies (vs source A), laisse choisir le dossier
    de production (deduit du nom une premiere fois, persiste ensuite),
    sauvegarde les fichiers ecrases puis copie (remplace)."""

    def __init__(self, main_window, parent=None, from_close: bool = False):
        from PyQt6.QtWidgets import QWidget
        # main_window sert aux chemins ; seul un QWidget reel peut servir
        # de parent Qt (les tests passent un simple namespace)
        qt_parent = parent if isinstance(parent, QWidget) else (
            main_window if isinstance(main_window, QWidget) else None)
        super().__init__(qt_parent)
        self.setWindowTitle(t("prodsync.title"))
        self.main_window = main_window
        self._from_close = from_close
        self._files = []
        self._extras = []
        self._backup_root = None
        track(self, "production_sync", (760, 520))
        self._build_ui()
        self._scan()

    # ------------------------------------------------------------- construction

    def _build_ui(self):
        lay = QVBoxLayout(self)

        ws = self.main_window.workspace if self.main_window else None
        self._working_root = Path(ws.working_root) if ws else None

        lay.addWidget(QLabel(t("prodsync.target_label")))
        row = QHBoxLayout()
        self.target_edit = self._line_edit()
        row.addWidget(self.target_edit, 1)
        self.btn_browse = QPushButton(t("prodsync.browse"))
        self.btn_browse.clicked.connect(self._pick_target)
        row.addWidget(self.btn_browse)
        lay.addLayout(row)

        self.hint_label = QLabel("")
        self.hint_label.setStyleSheet("color: gray;")
        self.hint_label.setWordWrap(True)
        lay.addWidget(self.hint_label)

        # CE QU'EST ce dossier + le piege Workshop (demande 05/12) : sans ce
        # texte, un dossier renomme `<nom>__<ID>` par le jeu passe pour une
        # erreur, et s'abonner a son propre item casse les mises a jour.
        self.explain_label = QLabel(t("prodsync.explain"))
        self.explain_label.setWordWrap(True)
        self.explain_label.setStyleSheet("color: #9fb3c8;")
        lay.addWidget(self.explain_label)
        self.warn_label = QLabel(t("prodsync.workshop_warn"))
        self.warn_label.setWordWrap(True)
        self.warn_label.setStyleSheet("color: #ffb86b;")
        lay.addWidget(self.warn_label)
        self.btn_browse.setToolTip(t("prodsync.browse_tip"))
        self.target_edit.textChanged.connect(self._check_target)

        self.files_label = QLabel(t("prodsync.scanning"))
        lay.addWidget(self.files_label)
        self.list_files = QListWidget()
        lay.addWidget(self.list_files, 1)

        self.chk_backup = QCheckBox(t("prodsync.backup_box"))
        self.chk_backup.setChecked(True)
        lay.addWidget(self.chk_backup)

        # vecu 05/10 : la production gardait des fichiers de l'ANCIEN etat
        # du scenario (et le jeu servait des caches .bin perimes) — miroir
        # demande par l'utilisateur : supprimer ce qui ne vient plus du
        # working, sauvegarde a l'appui.
        self.chk_delete = QCheckBox(t("prodsync.delete_box"))
        self.chk_delete.setChecked(True)
        lay.addWidget(self.chk_delete)

        row_btn = QHBoxLayout()
        self.btn_copy = QPushButton(t("prodsync.copy_btn"))
        self.btn_copy.setObjectName("primaryButton")
        self.btn_copy.setEnabled(False)
        self.btn_copy.clicked.connect(self._do_copy)
        row_btn.addWidget(self.btn_copy, 1)
        self.btn_close = QPushButton(t("prodsync.close_btn"))
        self.btn_close.clicked.connect(self.reject)
        row_btn.addWidget(self.btn_close)
        add_info_button(row_btn, "prodsync.info_html")
        lay.addLayout(row_btn)

        self.chk_ask = QCheckBox(t("prodsync.no_more_propose"))
        from core.settings import get_propose_sync_on_close
        self.chk_ask.setChecked(not get_propose_sync_on_close())
        self.chk_ask.toggled.connect(
            lambda on: self._set_propose(not on))
        lay.addWidget(self.chk_ask)

        restore_row = QHBoxLayout()
        restore_row.addWidget(QLabel(t("prodsync.restore_label")))
        self.combo_backups = QComboBox()
        restore_row.addWidget(self.combo_backups, 1)
        self.btn_restore = QPushButton(t("prodsync.restore"))
        self.btn_restore.setObjectName("secondaryButton")
        self.btn_restore.clicked.connect(self._restore_backup)
        restore_row.addWidget(self.btn_restore)
        lay.addLayout(restore_row)
        self._refresh_backups()

    def _refresh_backups(self):
        from core.production_sync import list_sync_backups
        from gui.busy import run_long
        self.combo_backups.clear()
        self.combo_backups.addItems(
            [b.name for b in run_long(self, list_sync_backups)])

    def _restore_backup(self):
        """Restaure une sauvegarde de synchro (fichiers ecrases lors d'une
        copie precedente) vers la production : meme retour en arriere que
        le module cartoon, cible production."""
        from core.production_sync import (restore_production_backup,
                                          sync_backup_root)
        from gui.busy import run_long
        from gui.msgboxes import ask_yes_no, critical, info
        name = self.combo_backups.currentText()
        if not name or self._working_root is None:
            return
        prod = Path(self.target_edit.text().strip())
        if not prod.is_dir():
            self.hint_label.setStyleSheet("color: #ff7070;")
            self.hint_label.setText(t("prodsync.choose_target"))
            return
        if not ask_yes_no(self, t("prodsync.restore"),
                          t("prodsync.restore_confirm", name=name)):
            return
        backup_dir = sync_backup_root() / name
        try:
            restored, archived, bins, safety = run_long(
                self, lambda: restore_production_backup(prod, backup_dir))
        except Exception as e:  # noqa: BLE001 - message en place
            critical(self, t("err.title"), t("prodsync.copy_failed", error=e))
            return
        info(self, t("prodsync.restore"),
             t("prodsync.restore_done", n=restored, a=archived, b=bins,
               safety=safety))
        self._refresh_backups()
        self._scan()

    def _line_edit(self):
        from PyQt6.QtWidgets import QLineEdit
        edit = QLineEdit()
        edit.textEdited.connect(lambda _t: self._refresh_buttons())
        # changement de dossier (Entree / sortie de champ) : recalcul — la
        # liste est une DIFFERENCE AVEC LA PRODUCTION, pas avec la source.
        # PIEGE vecu 17/10 : editingFinished emet AUSSI au focus-out SANS
        # edition — un simple clic dans le champ re-lancait le scan complet
        # (64 s sur RE2). On ne rescanne que si le texte a vraiment change.
        edit.editingFinished.connect(self._scan_if_changed)
        return edit

    def _scan_if_changed(self):
        text = self.target_edit.text().strip()
        if text and text == getattr(self, "_scanned_target", None):
            return               # clic sans edition : pas de re-scan
        self._scan()

    # ------------------------------------------------------------- donnees

    def _scan(self):
        """Liste les fichiers DIFFERENTS DU DOSSIER DE PRODUCTION + ceux
        presents en production SEULEMENT (miroir, a supprimer) — hors
        thread GUI. Vecu 24/09 : une difference vs la source A listait a
        l'infini les memes fichiers — apres une copie reussie, production
        == copie de travail, donc plus rien a proposer."""
        from gui.busy import run_long
        self._files = []
        self._extras = []
        self.list_files.clear()
        self.hint_label.setStyleSheet("color: gray;")
        if self._working_root is None:
            self.files_label.setText(t("prodsync.no_project"))
            self._refresh_buttons()
            return
        self._autodetect_target()
        target = self.target_edit.text().strip()
        if not target or not Path(target).is_dir():
            self.files_label.setText(t("prodsync.choose_target"))
            self._refresh_buttons()
            return
        from gui.modified_files_dialog import list_changed_files
        from core.production_sync import list_extra_files
        self._files, self._extras = run_long(
            self, lambda: (list_changed_files(self._working_root,
                                              Path(target)),
                           list_extra_files(self._working_root,
                                            Path(target))))
        for src, state in self._files:
            key = ("prodsync.state_added" if state == "added"
                   else "prodsync.state_modified")
            rel = Path(src).relative_to(self._working_root)
            self.list_files.addItem(QListWidgetItem(f"[{t(key)}] {rel}"))
        for path in self._extras:
            rel = Path(path).relative_to(Path(target))
            self.list_files.addItem(
                QListWidgetItem(f"[{t('prodsync.state_delete')}] {rel}"))
        self.files_label.setText(
            t("prodsync.files", n=len(self._files) + len(self._extras)))
        self._scanned_target = self.target_edit.text().strip()
        self._refresh_buttons()

    def _autodetect_target(self):
        """Dossier de production MEMORISE POUR CE PROJET, sinon deduit du
        nom (<vanille>/Content/Scenarios/<copie de travail>)."""
        from core.production_sync import find_default_production_root
        from core.settings import get_production_scenario_path
        target = get_production_scenario_path(str(self._working_root))
        if target and Path(target).is_dir():
            self.hint_label.setStyleSheet("color: gray;")
            self.target_edit.setText(target)
            self.hint_label.setText(t("prodsync.hint_saved"))
            self._check_target()
            return
        from core.settings import get_vanilla_content_path
        guess = find_default_production_root(get_vanilla_content_path(),
                                             self._working_root)
        if guess is not None:
            self.target_edit.setText(str(guess))
            self.hint_label.setText(t("prodsync.hint_detected"))
        else:
            self.hint_label.setText(t("prodsync.hint_manual"))
        # l'ID Workshop prime sur le message de detection (dossier renomme
        # `<nom>__<ID>` par le jeu apres publication)
        self._check_target()

    def _check_target(self):
        """Verifie le dossier choisi et affiche l'ID Workshop s'il existe."""
        import re as _re
        chemin = self.target_edit.text().strip()
        if not chemin:
            return
        p = Path(chemin)
        m = _re.search(r"__(\d{6,})$", p.name)
        if m:
            self.hint_label.setStyleSheet("color: gray;")
            self.hint_label.setText(t("prodsync.workshop_id", n=m.group(1)))
        if p.is_dir() and not ((p / "Content").is_dir()
                               or (p / "Playfields").is_dir()):
            self.hint_label.setStyleSheet("color: #ff7070;")
            self.hint_label.setText(t("prodsync.not_scenario"))

    def _pick_target(self):
        start = self.target_edit.text() or str(self._working_root or ".")
        chosen = QFileDialog.getExistingDirectory(self, t("prodsync.browse"),
                                                  start)
        if chosen:
            self.target_edit.setText(chosen)
            self._check_target()
            self._scan()

    def has_files(self) -> bool:
        return bool(self._files or self._extras)

    def _refresh_buttons(self):
        target = self.target_edit.text().strip()
        self.btn_copy.setEnabled(
            self.has_files()
            and target
            and Path(target).is_dir()
            and Path(target).resolve() != (
                self._working_root.resolve()
                if self._working_root else None))

    # ------------------------------------------------------------- action

    def _do_copy(self):
        """Copie (remplace) vers la production + suppression (miroir) des
        fichiers presents en production seulement, hors du thread GUI, avec
        sauvegarde prealable des fichiers ecrases ET supprimes ; les caches
        .bin perimes sont invalides par le core. A la reussite : message de
        confirmation puis fermeture du dialogue (demande 24/09/2026)."""
        from core.production_sync import sync_to_production
        from core.settings import set_production_scenario_path
        from gui.busy import run_long
        from gui.msgboxes import critical, info

        prod = Path(self.target_edit.text().strip())
        set_production_scenario_path(str(self._working_root), str(prod))
        backup = None
        if self.chk_backup.isChecked():
            backup = (Path.home() / ".empyrion_editor" / "production_sync"
                      / time.strftime("%Y%m%d_%H%M%S"))
        try:
            copied, deleted, bins, saved = run_long(
                self, lambda: sync_to_production(
                    self._files, self._working_root, prod, backup,
                    delete_files=self._extras if self.chk_delete.isChecked()
                    else ()))
        except Exception as e:  # noqa: BLE001 - message et dialogue ouvert
            # vecu 26/09 : l'erreur ne restait que dans une boite de
            # dialogue, la fenetre semblait ne "rien faire" -- afficher
            # l'erreur EN PLACE (fichier fautif inclus par le core)
            self.hint_label.setStyleSheet("color: #ff7070;")
            self.hint_label.setText(t("prodsync.copy_failed", error=e))
            self.hint_label.repaint()
            QApplication.processEvents()
            critical(self, t("err.title"),
                     t("prodsync.copy_failed", error=e))
            return
        self._backup_root = saved
        self.files_label.setText(t("prodsync.done", n=copied))
        msg = t("prodsync.done_msg", n=copied,
                target=prod)
        if deleted or bins:
            msg += "\n" + t("prodsync.done_extra", d=deleted, b=bins)
        if saved is not None:
            self.hint_label.setText(t("prodsync.saved_to", path=saved))
            msg += "\n" + t("prodsync.saved_to", path=saved)
        info(self, t("prodsync.done_title"), msg)
        self.accept()

    def _set_propose(self, on: bool):
        from core.settings import set_propose_sync_on_close
        set_propose_sync_on_close(on)
