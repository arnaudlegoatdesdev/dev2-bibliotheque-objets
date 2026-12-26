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
            text = str(val).strip()
            if text:
                return text
    return ""


class _CategorieValeurModal(ModalScreen[str | None]):
    """Modale interne pour créer ou modifier une catégorie de valeur."""

    def __init__(self, action: str = "create", target: Any | None = None) -> None:
        super().__init__()
        self.action = action
        self.target = target

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        cid = _read_field(self.target, "id_categorie", "id_categorie_valeur", "id")
        nom = _read_field(self.target, "nom", "titre", "libelle")
        caution = _read_field(self.target, "caution", "montant_caution")
        description = _read_field(self.target, "description")

        with Container(classes="modal-panel"):
            yield Static(
                "Modifier une catégorie de valeur" if is_edit else "Créer une catégorie de valeur",
                classes="modal-title",
            )
            yield Static(
                f"Catégorie sélectionnée : {nom or '—'} ({cid or 'auto'})"
                if is_edit
                else "Définissez le libellé, la caution et la description.",
                classes="modal-subtitle",
            )

            yield Label("Nom / Libellé")
            yield Input(value=nom, placeholder="Ex. Haute valeur", id="cv-nom")

            yield Label("Caution (€)")
            yield Input(value=caution, placeholder="Ex. 50.0", id="cv-caution")

            yield Label("Description")
            yield Input(value=description, placeholder="Description courte", id="cv-desc")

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
            nom = self.query_one("#cv-nom", Input).value.strip()
            caution_raw = self.query_one("#cv-caution", Input).value.strip().replace(",", ".")
            description = self.query_one("#cv-desc", Input).value.strip()
            if not nom:
                feedback.update("Erreur : le nom est obligatoire.")
                return
            caution = float(caution_raw) if caution_raw else 0.0
            session_id = _get_current_session_id(self.app)
            service = self.app.categorie_valeur_service  # type: ignore[attr-defined]

            if self.action == "edit":
                cid = _read_field(self.target, "id_categorie", "id_categorie_valeur", "id")
                if not cid:
                    feedback.update("Erreur : identifiant introuvable.")
                    return
                if hasattr(service, "update_categorie"):
                    service.update_categorie(cid, titre= nom, montant_caution= caution, description=description)
                else:
                    service.modifier_categorie(cid, titre= nom, montant_caution= caution, description=description)
                self.dismiss("Succès : catégorie modifiée.")
            else:
                if hasattr(service, "create_categorie"):
                    service.create_categorie( session_id= session_id, titre= nom, description= description, montant_caution= caution)
                else:
                    service.creer_categorie(nom=nom, caution=caution, description=description)
                self.dismiss("Succès : catégorie créée.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")


class ManageCategoriesValeurScreen(Screen[None]):
    """Écran de gestion des catégories de valeur."""

    BINDINGS = [("escape", "app.pop_screen", "Retour")]

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des catégories de valeur", classes="title")
            yield Static(
                "Consultez, recherchez, créez ou modifiez les catégories de valeur et cautions.",
                classes="subtitle",
            )
            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID, nom, description)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[("Toutes les cautions", "ALL"), ("Avec caution", "WITH"), ("Sans caution", "NONE")],
                    value="ALL",
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")
            yield Static("Sélectionnez une catégorie pour afficher ses détails.", id="detail-box", classes="detail-box")

            with Horizontal(classes="action-row"):
                yield Button("Créer", variant="primary", id="btn-create")
                yield Button("Modifier", id="btn-edit")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Retour", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#manage-table", DataTable).add_columns("ID", "Nom", "Caution", "Description")
        self._refresh_data()

    def _refresh_data(self, status_message: str | None = None) -> None:
        service = getattr(self.app, "categorie_valeur_service", None)
        try:
            if service is None:
                raw = []
            elif hasattr(service, "list_categories"):
                raw = service.list_categories()
            elif hasattr(service, "lister"):
                raw = service.lister()
            else:
                raw = []
            self._items = [x if isinstance(x, dict) else {"_obj": x} for x in (raw or [])]
        except Exception as exc:
            self._items = []
            status_message = f"Erreur chargement catégories : {exc}"
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        mode = self.query_one("#filter-select", Select).value
        result = list(self._items)

        if mode in ("WITH", "NONE"):
            filtered_mode = []
            for item in result:
                c_txt = _read_field(item, "caution", "montant_caution").replace(",", ".")
                try:
                    val = float(c_txt) if c_txt else 0.0
                except ValueError:
                    val = 0.0
                if (mode == "WITH" and val > 0) or (mode == "NONE" and val <= 0):
                    filtered_mode.append(item)
            result = filtered_mode

        if query:
            result = [
                item
                for item in result
                if query in _read_field(item, "id_categorie", "id_categorie_valeur", "id").lower()
                or query in _read_field(item, "nom", "titre", "libelle").lower()
                or query in _read_field(item, "description").lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()
        for item in self._filtered:
            caution = _read_field(item, "caution", "montant_caution") or "0.0"
            table.add_row(
                _read_field(item, "id_categorie", "id_categorie_valeur", "id"),
                _read_field(item, "nom", "titre", "libelle"),
                f"{caution} €",
                _read_field(item, "description") or "—",
            )

        self._set_selected(self._filtered[0] if self._filtered else None)
        summary = f"{len(self._filtered)} catégorie(s) affichée(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, item: dict[str, Any] | None) -> None:
        self._selected = item
        detail = self.query_one("#detail-box", Static)
        if not item:
            detail.update("Sélectionnez une catégorie pour afficher ses détails.")
            return
        detail.update(
            f"ID : {_read_field(item, 'id_categorie', 'id_categorie_valeur', 'id') or '—'} | "
            f"Nom : {_read_field(item, 'nom', 'titre', 'libelle') or '—'} | "
            f"Caution : {_read_field(item, 'caution', 'montant_caution') or '0.0'} €\n"
            f"Description : {_read_field(item, 'description') or '—'}"
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        idx = event.cursor_row
        self._set_selected(self._filtered[idx] if idx is not None and 0 <= idx < len(self._filtered) else None)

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
            self.app.push_screen(_CategorieValeurModal("create"), lambda msg: self._refresh_data(msg) if msg else None)
        elif bid == "btn-edit":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update("Veuillez sélectionner une catégorie.")
                return
            self.app.push_screen(_CategorieValeurModal("edit", self._selected), lambda msg: self._refresh_data(msg) if msg else None)