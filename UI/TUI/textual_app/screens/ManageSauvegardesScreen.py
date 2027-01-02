from __future__ import annotations

from pathlib import Path
from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Static,
)


def _get_current_session_id(app: Any) -> str:
    session = getattr(app, "current_session", None)
    if isinstance(session, dict):
        return str(session.get("session_id", "")).strip()
    if isinstance(session, str):
        return session.strip()
    return ""


def _read_field(item: Any, *keys: str) -> str:
    if item is None:
        return ""
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is not None and not isinstance(val, bool):
            if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                val = val.value
            if hasattr(val, "isoformat"):
                return val.isoformat()[:19].replace("T", " ")
            text = str(val).strip()
            if text:
                return text
    return ""


def _resolve_sauvegarde_service(app: Any) -> Any:
    for attr in ("sauvegarde_service", "sauvegardes_service", "backup_service"):
        svc = getattr(app, attr, None)
        if svc is not None:
            return svc
    return None


def _build_benevoles_cache(app: Any) -> dict[str, str]:
    """Construit un index {MATRICULE: 'Prénom Nom'} depuis la session et les services."""
    cache: dict[str, str] = {}

    for attr in ("user_service", "auth_service", "user_repo", "utilisateur_service"):
        source = getattr(app, attr, None)
        if source is None:
            continue
        for method_name in ("lister", "list_users", "get_all", "lister_utilisateurs"):
            fn = getattr(source, method_name, None)
            if not callable(fn):
                continue
            try:
                for u in fn() or []:
                    mat = (
                        _read_field(u, "matricule", "matricule_admin", "id_benevole", "id")
                        .strip()
                        .upper()
                    )
                    if not mat:
                        continue
                    nom_complet = f"{_read_field(u, 'prenom')} {_read_field(u, 'nom')}".strip()
                    label = nom_complet or _read_field(u, "email")
                    if label and mat not in cache:
                        cache[mat] = label
            except Exception:
                continue

    session = getattr(app, "current_session", None)
    if isinstance(session, dict):
        user = session.get("user")
        if isinstance(user, dict):
            mat = (
                str(user.get("matricule") or user.get("matricule_admin") or "")
                .strip()
                .upper()
            )
            nom_complet = f"{user.get('prenom', '')} {user.get('nom', '')}".strip()
            if mat and (nom_complet or user.get("email")):
                cache[mat] = nom_complet or str(user.get("email")).strip()

    return cache


def _resolve_benevole_name(
    app: Any,
    matricule: str,
    cache: dict[str, str] | None = None,
) -> str:
    """Retourne le nom complet du bénévole pour un matricule donné, sinon le matricule."""
    cible = (matricule or "").strip().upper()
    if not cible:
        return "—"
    if cache and cible in cache:
        return cache[cible]

    fallback_cache = _build_benevoles_cache(app)
    return fallback_cache.get(cible, cible)


def _default_backup_url(app: Any) -> str:
    service = _resolve_sauvegarde_service(app)
    dossier_data = getattr(service, "_dossier_data", None)
    if isinstance(dossier_data, Path):
        return str(dossier_data.parent / "Sauvegardes")
    return "Sauvegardes"


def _parse_local_path(url: str) -> Path | None:
    raw = (url or "").strip()
    if not raw or raw.startswith(("http://", "https://")):
        return None
    chemin = raw[7:] if raw.startswith("file://") else raw
    if len(chemin) >= 3 and chemin[0] == "/" and chemin[2] == ":":
        chemin = chemin[1:]
    return Path(chemin)


def _count_json_files(url: str, id_sauvegarde: str = "") -> str:
    dossier = _parse_local_path(url)
    if dossier is None or not dossier.exists() or not dossier.is_dir():
        return "—"
    if dossier.name.startswith("sauvegarde_"):
        return str(len(list(dossier.glob("*.json"))))

    subdirs = [p for p in dossier.iterdir() if p.is_dir() and p.name.startswith("sauvegarde_")]
    if id_sauvegarde:
        matched = [p for p in subdirs if f"_{id_sauvegarde}_" in p.name]
        if matched:
            latest = max(matched, key=lambda p: (p.name, p.stat().st_mtime))
            return str(len(list(latest.glob("*.json"))))
    if subdirs:
        latest = max(subdirs, key=lambda p: (p.name, p.stat().st_mtime))
        return str(len(list(latest.glob("*.json"))))
    return str(len(list(dossier.glob("*.json"))))


class _CreerSauvegardeModal(ModalScreen[str | None]):
    """Modale de création et d'exécution d'une sauvegarde."""

    def compose(self) -> ComposeResult:
        default_url = _default_backup_url(self.app)
        with Container(classes="modal-panel"):
            yield Static("Nouvelle sauvegarde", classes="modal-title")
            yield Static(
                "Copie les fichiers JSON vers un dossier local ou une URL file://.",
                classes="modal-subtitle",
            )

            yield Label("Titre")
            yield Input(placeholder="Ex. Sauvegarde hebdomadaire", id="s-titre")

            yield Label("Description")
            yield Input(placeholder="Ex. Export avant inventaire", id="s-description")

            yield Label("Destination (dossier local ou file://)")
            yield Input(value=default_url, id="s-url")

            feedback = ""
            if _resolve_sauvegarde_service(self.app) is None:
                feedback = "Avertissement : service de sauvegarde non initialisé."
            yield Static(feedback, id="modal-feedback", classes="modal-feedback")

            with Horizontal(classes="modal-actions"):
                yield Button("Exécuter", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            feedback = self.query_one("#modal-feedback", Static)
            titre = self.query_one("#s-titre", Input).value.strip()
            description = self.query_one("#s-description", Input).value.strip()
            url = self.query_one("#s-url", Input).value.strip()
            session_id = _get_current_session_id(self.app)

            if not titre:
                feedback.update("Erreur : le titre est obligatoire.")
                return
            if not url:
                feedback.update("Erreur : la destination est obligatoire.")
                return
            if not session_id:
                feedback.update("Erreur : session utilisateur introuvable.")
                return

            service = _resolve_sauvegarde_service(self.app)
            if service is None:
                feedback.update("Erreur : service de sauvegarde indisponible.")
                return

            try:
                sauvegarde = service.creer_et_executer_sauvegarde(
                    titre=titre,
                    description=description,
                    url=url,
                    id_session=session_id,
                )
                sid = _read_field(sauvegarde, "id_sauvegarde", "id")
                self.dismiss(f"Succès : sauvegarde {sid} exécutée.")
            except Exception as exc:
                feedback.update(f"Erreur : {exc}")


class _ConfirmerReexecutionModal(ModalScreen[bool]):
    """Modale de confirmation avant réexécution d'une sauvegarde."""

    def __init__(self, id_sauvegarde: str, titre: str, url: str) -> None:
        super().__init__()
        self.id_sauvegarde = id_sauvegarde
        self.titre = titre
        self.url = url

    def compose(self) -> ComposeResult:
        with Container(classes="modal-panel"):
            yield Static("Confirmer la réexécution", classes="modal-title")
            yield Static(
                "Une nouvelle copie des fichiers JSON sera générée vers la destination enregistrée.",
                classes="modal-subtitle",
            )
            yield Static(f"ID : {self.id_sauvegarde} — {self.titre}")
            yield Static(f"Destination : {self.url}")
            with Horizontal(classes="modal-actions"):
                yield Button("Réexécuter", variant="warning", id="btn-confirm")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "btn-confirm")


class _ConfirmerRestaurationModal(ModalScreen[str | None]):
    """Modale de confirmation avant restauration des fichiers JSON."""

    def __init__(self, id_sauvegarde: str, titre: str, url: str) -> None:
        super().__init__()
        self.id_sauvegarde = id_sauvegarde
        self.titre = titre
        self.url = url

    def compose(self) -> ComposeResult:
        with Container(classes="modal-panel"):
            yield Static("Confirmer la restauration", classes="modal-title")
            yield Static(
                "Cette action remplacera les fichiers JSON actuels par ceux de la sauvegarde.",
                classes="modal-subtitle",
            )
            yield Static(f"ID : {self.id_sauvegarde} — {self.titre}")
            yield Static(f"Source par défaut : {self.url}")
            yield Label("Dossier d'archive précis (optionnel)")
            yield Input(
                placeholder="Laisser vide pour résolution automatique",
                id="restore-archive-dir",
            )
            with Horizontal(classes="modal-actions"):
                yield Button("Restaurer", variant="error", id="btn-confirm")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-confirm":
            archive_dir = self.query_one("#restore-archive-dir", Input).value.strip()
            self.dismiss(archive_dir)


class ManageSauvegardesScreen(Screen[None]):
    """Écran TUI de gestion, réexécution et restauration des sauvegardes JSON."""

    BINDINGS = [("escape", "app.pop_screen", "Retour")]

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._benevoles_cache: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des sauvegardes", classes="title")
            yield Static(
                "Création, consultation, réexécution et restauration des sauvegardes JSON.",
                classes="subtitle",
            )

            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID, titre, bénévole, destination)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="backup-table", classes="manage-table", cursor_type="row")
            yield Static(
                "Sélectionnez une sauvegarde pour afficher ses détails.",
                id="detail-box",
                classes="detail-box",
            )

            with Horizontal(classes="action-row"):
                yield Button("Nouvelle sauvegarde", variant="primary", id="btn-create")
                yield Button("Réexécuter", variant="warning", id="btn-rerun")
                yield Button("Restaurer", variant="error", id="btn-restore")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Fermer", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#backup-table", DataTable).add_columns(
            "ID",
            "Titre",
            "Date",
            "JSON",
            "Bénévole",
            "Destination",
        )
        self._refresh_data()

    def on_screen_resume(self) -> None:
        self._refresh_data()

    def _refresh_data(self, status_message: str | None = None) -> None:
        self._benevoles_cache = _build_benevoles_cache(self.app)
        service = _resolve_sauvegarde_service(self.app)
        try:
            if service is None:
                raw = []
                if not status_message:
                    status_message = "Avertissement : service de sauvegarde non initialisé."
            elif hasattr(service, "lister"):
                raw = service.lister() or []
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in raw]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement sauvegardes : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        result = list(self._items)
        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_sauvegarde", "id").lower()
                or query in _read_field(x, "titre").lower()
                or query in _read_field(x, "description").lower()
                or query in _read_field(x, "id_benevole").lower()
                or query
                in _resolve_benevole_name(
                    self.app,
                    _read_field(x, "id_benevole"),
                    self._benevoles_cache,
                ).lower()
                or query in _read_field(x, "url").lower()
            ]

        self._filtered = result
        table = self.query_one("#backup-table", DataTable)
        table.clear()

        for item in self._filtered:
            sid = _read_field(item, "id_sauvegarde", "id")
            url = _read_field(item, "url")
            benevole_nom = _resolve_benevole_name(
                self.app,
                _read_field(item, "id_benevole"),
                self._benevoles_cache,
            )
            table.add_row(
                sid or "—",
                _read_field(item, "titre") or "—",
                _read_field(item, "date", "update_at") or "—",
                _count_json_files(url, sid),
                benevole_nom,
                url or "—",
            )

        self._set_selected(self._filtered[0] if self._filtered else None)
        summary = f"{len(self._filtered)} sauvegarde(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        detail = self.query_one("#detail-box", Static)
        if not item:
            detail.update("Sélectionnez une sauvegarde pour afficher ses détails.")
            return
        sid = _read_field(item, "id_sauvegarde", "id") or "—"
        titre = _read_field(item, "titre") or "—"
        description = _read_field(item, "description") or "—"
        date_txt = _read_field(item, "date") or "—"
        matricule = _read_field(item, "id_benevole")
        benevole = _resolve_benevole_name(self.app, matricule, self._benevoles_cache)
        url = _read_field(item, "url") or "—"
        detail.update(
            f"ID : {sid} | Titre : {titre} | Date : {date_txt} | Bénévole : {benevole}\n"
            f"Description : {description}\n"
            f"Destination : {url}"
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        idx = event.cursor_row
        self._set_selected(
            self._filtered[idx] if idx is not None and 0 <= idx < len(self._filtered) else None
        )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self._apply_filters()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "btn-back":
            self.app.pop_screen()
        elif bid == "btn-refresh":
            self._refresh_data("Liste actualisée.")
        elif bid == "btn-reset":
            self.query_one("#search-input", Input).value = ""
            self._apply_filters("Filtres réinitialisés.")
        elif bid == "btn-create":
            self.app.push_screen(
                _CreerSauvegardeModal(),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-rerun":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Sélectionnez une sauvegarde.")
                return
            sid = _read_field(self._selected, "id_sauvegarde", "id")
            titre = _read_field(self._selected, "titre") or sid
            url = _read_field(self._selected, "url")
            self.app.push_screen(
                _ConfirmerReexecutionModal(sid, titre, url),
                lambda confirmed: self._exec_rerun(sid) if confirmed else None,
            )
        elif bid == "btn-restore":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Sélectionnez une sauvegarde.")
                return
            sid = _read_field(self._selected, "id_sauvegarde", "id")
            titre = _read_field(self._selected, "titre") or sid
            url = _read_field(self._selected, "url")
            self.app.push_screen(
                _ConfirmerRestaurationModal(sid, titre, url),
                lambda archive_dir: self._exec_restore(sid, archive_dir)
                if archive_dir is not None
                else None,
            )

    def _exec_rerun(self, id_sauvegarde: str) -> None:
        service = _resolve_sauvegarde_service(self.app)
        if service is None:
            self.query_one("#manage-feedback", Static).update("Service de sauvegarde indisponible.")
            return
        try:
            service.reexecuter_sauvegarde(id_sauvegarde)
            self._refresh_data(f"Sauvegarde {id_sauvegarde} réexécutée.")
        except Exception as exc:
            self.query_one("#manage-feedback", Static).update(f"Erreur réexécution : {exc}")

    def _exec_restore(self, id_sauvegarde: str, archive_dir: str) -> None:
        service = _resolve_sauvegarde_service(self.app)
        if service is None:
            self.query_one("#manage-feedback", Static).update("Service de sauvegarde indisponible.")
            return
        try:
            restaures = service.restaurer_sauvegarde(
                id_sauvegarde,
                dossier_archive=archive_dir or None,
            )
            nb = len(restaures) if isinstance(restaures, (list, tuple, set)) else 0
            self._refresh_data(
                f"Restauration effectuée depuis {id_sauvegarde} ({nb} fichier(s) JSON)."
            )
        except Exception as exc:
            self.query_one("#manage-feedback", Static).update(f"Erreur restauration : {exc}")