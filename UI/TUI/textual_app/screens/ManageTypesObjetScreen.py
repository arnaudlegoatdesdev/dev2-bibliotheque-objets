from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Select, Static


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
        if val is not None:
            if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                val = val.value
            if hasattr(val, "isoformat"):
                return val.isoformat()[:10]
            if isinstance(val, bool):
                return "true" if val else "false"
            text = str(val).strip()
            if text:
                return text
    return ""


def _parse_bool(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    txt = _read_field({"v": raw}, "v").lower()
    return txt in ("true", "1", "oui", "yes", "y")


class _TypeObjetModal(ModalScreen[str | None]):
    """Modale interne pour créer ou modifier un Type_Objet."""

    def __init__(self, action: str = "create", target: Any | None = None) -> None:
        super().__init__()
        self.action = action
        self.target = target

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        tid = _read_field(self.target, "id_type_objet", "id")
        titre = _read_field(self.target, "titre", "nom", "libelle")
        description = _read_field(self.target, "description")
        piece_manquante = _parse_bool(
            _read_field(self.target, "piece_manquante_possible")
        )
        admin_id = _read_field(self.target, "id_administrateur")

        with Container(classes="modal-panel"):
            yield Static(
                "Modifier un type d'objet" if is_edit else "Créer un type d'objet",
                classes="modal-title",
            )
            yield Static(
                f"Type sélectionné : {titre or '—'} ({tid or 'auto'}) — Admin : {admin_id or 'session'}"
                if is_edit
                else "Titre, description et possibilité de pièce manquante (admin lié à la session).",
                classes="modal-subtitle",
            )

            yield Label("Titre")
            yield Input(value=titre, placeholder="Ex. Perceuse, Jeu de société", id="t-titre")

            yield Label("Description")
            yield Input(value=description, placeholder="Description du type d'objet", id="t-desc")

            yield Label("Pièce manquante possible")
            yield Select(
                options=[("Oui", "YES"), ("Non", "NO")],
                value="YES" if piece_manquante else "NO",
                id="t-piece",
            )

            yield Static("", id="modal-feedback", classes="modal-feedback")
            with Horizontal(classes="modal-actions"):
                yield Button("Valider", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
        elif event.button.id == "btn-submit":
            self._submit()

    def _submit(self) -> None:
        feedback = self.query_one("#modal-feedback", Static)
        try:
            titre = self.query_one("#t-titre", Input).value.strip()
            description = self.query_one("#t-desc", Input).value.strip()
            piece_val = self.query_one("#t-piece", Select).value == "YES"
            if not titre:
                feedback.update("Erreur : le titre est obligatoire.")
                return

            session_id = _get_current_session_id(self.app)
            service = self.app.type_objet_service  # type: ignore[attr-defined]

            if self.action == "edit":
                tid = _read_field(self.target, "id_type_objet", "id")
                if not tid:
                    feedback.update("Erreur : identifiant introuvable.")
                    return
                if hasattr(service, "update_type_objet"):
                    service.update_type_objet(
                        id_type_objet=tid,
                        titre=titre,
                        description=description,
                        piece_manquante_possible=piece_val,
                    )
                else:
                    service.modifier_type_objet(
                        id_type_objet=tid,
                        titre=titre,
                        description=description,
                        piece_manquante_possible=piece_val,
                    )
                self.dismiss("Succès : type d'objet modifié.")
            else:
                if hasattr(service, "create_type_objet"):
                    service.create_type_objet(
                        session_id=session_id,
                        titre=titre,
                        description=description,
                        piece_manquante_possible=piece_val,
                    )
                else:
                    service.creer_type_objet(
                        session_id=session_id,
                        titre=titre,
                        description=description,
                        piece_manquante_possible=piece_val,
                    )
                self.dismiss("Succès : type d'objet créé.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")


class ManageTypesObjetScreen(Screen[None]):
    """Écran de gestion des types d'objets (modèle Type_Objet)."""

    BINDINGS = [("escape", "app.pop_screen", "Retour")]

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._admin_labels: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des types d'objets", classes="title")
            yield Static(
                "Consultez, recherchez, créez ou modifiez les types d'objets (pièce manquante, admin, dates).",
                classes="subtitle",
            )
            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID, titre, description, admin)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Pièce manquante : Tous", "ALL"),
                        ("Oui", "YES"),
                        ("Non", "NO"),
                    ],
                    value="ALL",
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")
            yield Static(
                "Sélectionnez un type d'objet pour afficher ses détails.",
                id="detail-box",
                classes="detail-box",
            )

            with Horizontal(classes="action-row"):
                yield Button("Créer", variant="primary", id="btn-create")
                yield Button("Modifier", id="btn-edit")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Retour", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#manage-table", DataTable).add_columns(
            "ID",
            "Titre",
            "Pièce manquante",
            "Admin",
            "Création",
            "Mise à jour",
            "Description",
        )
        self._refresh_data()

    def _load_admin_labels(self, items: list[dict[str, Any]]) -> dict[str, str]:
        labels: dict[str, str] = {}
        ids = {_read_field(x, "id_administrateur") for x in items if _read_field(x, "id_administrateur")}
        user_service = getattr(self.app, "user_service", None)
        if user_service is not None and callable(getattr(user_service, "list_users_detailed", None)):
            try:
                users = user_service.list_users_detailed() or []
            except Exception:
                users = []
            for user in users:
                uid = _read_field(user, "matricule", "id_utilisateur", "id")
                if uid:
                    prenom = _read_field(user, "prenom", "first_name")
                    nom = _read_field(user, "nom", "last_name")
                    labels[uid] = f"{prenom} {nom}".strip() or uid
        for uid in ids:
            labels.setdefault(uid, uid)
        return labels

    def _refresh_data(self, status_message: str | None = None) -> None:
        service = getattr(self.app, "type_objet_service", None)
        try:
            if service is None:
                raw = []
            elif hasattr(service, "list_types_objets"):
                raw = service.list_types_objets()
            elif hasattr(service, "list_types_objet"):
                raw = service.list_types_objet()
            elif hasattr(service, "lister"):
                raw = service.lister()
            else:
                raw = []
                status_message = "Méthode de liste introuvable sur type_objet_service."
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in (raw or [])]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement types d'objets : {type(exc).__name__}: {exc}"

        self._admin_labels = self._load_admin_labels(self._items)
        self._apply_filters(status_message)

    def _piece_label(self, item: dict[str, Any]) -> str:
        return "Oui" if _parse_bool(_read_field(item, "piece_manquante_possible")) else "Non"

    def _admin_label(self, item: dict[str, Any]) -> str:
        admin_id = _read_field(item, "id_administrateur")
        return self._admin_labels.get(admin_id, admin_id) if admin_id else "—"

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        piece_filter = self.query_one("#filter-select", Select).value
        result = list(self._items)

        if piece_filter == "YES":
            result = [x for x in result if _parse_bool(_read_field(x, "piece_manquante_possible"))]
        elif piece_filter == "NO":
            result = [x for x in result if not _parse_bool(_read_field(x, "piece_manquante_possible"))]

        if query:
            result = [
                x
                for x in result
                if query in _read_field(x, "id_type_objet", "id").lower()
                or query in _read_field(x, "titre", "nom", "libelle").lower()
                or query in _read_field(x, "description").lower()
                or query in self._admin_label(x).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()
        for item in self._filtered:
            table.add_row(
                _read_field(item, "id_type_objet", "id"),
                _read_field(item, "titre", "nom", "libelle"),
                self._piece_label(item),
                self._admin_label(item),
                _read_field(item, "create_at", "created_at")[:10] or "—",
                _read_field(item, "update_at", "updated_at")[:10] or "—",
                _read_field(item, "description") or "—",
            )

        self._set_selected(self._filtered[0] if self._filtered else None)
        summary = f"{len(self._filtered)} type(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        detail = self.query_one("#detail-box", Static)
        if not item:
            detail.update("Sélectionnez un type d'objet pour afficher ses détails.")
            return
        detail.update(
            f"ID : {_read_field(item, 'id_type_objet', 'id') or '—'} | "
            f"Titre : {_read_field(item, 'titre', 'nom', 'libelle') or '—'} | "
            f"Pièce manquante : {self._piece_label(item)}\n"
            f"Admin : {self._admin_label(item)} | "
            f"Création : {_read_field(item, 'create_at', 'created_at')[:10] or '—'} | "
            f"Mise à jour : {_read_field(item, 'update_at', 'updated_at')[:10] or '—'}\n"
            f"Description : {_read_field(item, 'description') or '—'}"
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        idx = event.cursor_row
        self._set_selected(
            self._filtered[idx] if idx is not None and 0 <= idx < len(self._filtered) else None
        )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self._apply_filters()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "filter-select":
            self._apply_filters()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "btn-back":
            self.app.pop_screen()
        elif bid == "btn-refresh":
            self._refresh_data("Liste actualisée.")
        elif bid == "btn-reset":
            self.query_one("#search-input", Input).value = ""
            self.query_one("#filter-select", Select).value = "ALL"
            self._apply_filters("Filtres réinitialisés.")
        elif bid == "btn-create":
            self.app.push_screen(
                _TypeObjetModal("create"),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif bid == "btn-edit":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez sélectionner un type d'objet."
                )
                return
            self.app.push_screen(
                _TypeObjetModal("edit", self._selected),
                lambda msg: self._refresh_data(msg) if msg else None,
            )