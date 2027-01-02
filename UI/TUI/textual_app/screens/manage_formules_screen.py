from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Select, Static

from UI.TUI.textual_app.modals.formule_action_modal import FormuleActionModal


class ManageFormulesScreen(Screen[None]):
    """Écran de gestion des formules d'abonnement (même design que ManageUsersScreen)."""

    BINDINGS = [
        ("escape", "app.pop_screen", "Retour"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._formules: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._admin_labels: dict[str, str] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des formules d'abonnement", classes="title")
            yield Static(
                "Consultez, recherchez, créez ou modifiez les formules d'abonnement.",
                classes="subtitle",
            )

            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID, titre, administrateur)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Tous les quotas", "ALL"),
                        ("1 emprunt", "1"),
                        ("2 à 3 emprunts", "2_3"),
                        ("4 emprunts et +", "4_PLUS"),
                    ],
                    value="ALL",
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")

            yield Static(
                "Sélectionnez une formule pour afficher ses détails.",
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
        table = self.query_one("#manage-table", DataTable)
        table.add_columns("ID", "Titre", "Prix (€)", "Emprunts max", "Admin")

        self._refresh_data()

    def _get_val(self, item: Any, *keys: str) -> str:
        for key in keys:
            if isinstance(item, dict):
                val = item.get(key)
            else:
                val = getattr(item, key, None)
            if val is not None:
                if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                    val = val.value
                text = str(val).strip()
                if text:
                    return text
        return ""

    def _format_person_name(self, person: Any, fallback: str = "") -> str:
        prenom = self._get_val(person, "prenom", "first_name")
        nom = self._get_val(person, "nom", "last_name")
        full_name = f"{prenom} {nom}".strip()
        return full_name or fallback

    def _load_admin_labels(self, formules: list[dict[str, Any]]) -> dict[str, str]:
        labels: dict[str, str] = {}
        matricules = {
            self._get_val(f, "matricule_admin", "mat_benevole").upper()
            for f in formules
            if self._get_val(f, "matricule_admin", "mat_benevole")
        }

        user_service = getattr(self.app, "user_service", None)
        if user_service is not None and callable(
            getattr(user_service, "list_users_detailed", None)
        ):
            try:
                users = user_service.list_users_detailed() or []
            except Exception:
                users = []

            for user in users:
                mat = self._get_val(user, "matricule", "matricule_admin", "mat_benevole").upper()
                if mat:
                    labels[mat] = self._format_person_name(user, fallback=mat)

        for mat in matricules:
            if mat not in labels:
                labels[mat] = mat
        return labels

    def _admin_display(self, matricule_admin: str) -> str:
        clean_mat = matricule_admin.strip().upper()
        if not clean_mat:
            return "—"
        return self._admin_labels.get(clean_mat, clean_mat)

    def _match_quota_filter(self, formule: dict[str, Any], filter_val: Any) -> bool:
        if not filter_val or filter_val == "ALL":
            return True
        try:
            nbr = int(formule.get("nbr_emprunts_possible", 0))
        except (TypeError, ValueError):
            return False
        if filter_val == "1":
            return nbr == 1
        if filter_val == "2_3":
            return 2 <= nbr <= 3
        if filter_val == "4_PLUS":
            return nbr >= 4
        return True

    def _refresh_data(self, status_message: str | None = None) -> None:
        try:
            raw = self.app.formule_service.list_formules()  # type: ignore[attr-defined]
            self._formules = list(raw) if raw is not None else []
        except Exception as exc:
            self._formules = []
            status_message = f"Erreur lors du chargement des formules : {exc}"

        self._admin_labels = self._load_admin_labels(self._formules)
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        quota_filter = self.query_one("#filter-select", Select).value

        result = [
            f for f in self._formules if self._match_quota_filter(f, quota_filter)
        ]
        if query:
            result = [
                f
                for f in result
                if query in str(f.get("id_type_abonnement", "")).lower()
                or query in str(f.get("titre", "")).lower()
                or query in str(f.get("matricule_admin", "")).lower()
                or query in self._admin_display(str(f.get("matricule_admin", ""))).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()

        for f in self._filtered:
            mat_admin = str(f.get("matricule_admin", "") or "")
            table.add_row(
                str(f.get("id_type_abonnement", "")),
                str(f.get("titre", "")),
                str(f.get("prix_abonnement", "")),
                str(f.get("nbr_emprunts_possible", "")),
                self._admin_display(mat_admin),
            )

        if self._filtered:
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} formule(s) affichée(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, formule: dict[str, Any] | None) -> None:
        self._selected = formule
        detail = self.query_one("#detail-box", Static)
        if not formule:
            detail.update("Sélectionnez une formule pour afficher ses détails.")
            return
        mat_admin = str(formule.get("matricule_admin", "") or "")
        detail.update(
            f"ID : {formule.get('id_type_abonnement', '—')} | "
            f"Titre : {formule.get('titre', '—')}\n"
            f"Prix : {formule.get('prix_abonnement', '—')} € | "
            f"Emprunts max : {formule.get('nbr_emprunts_possible', '—')}\n"
            f"Administrateur : {self._admin_display(mat_admin)}"
        )

    def _sync_selection_from_row(self, row_index: int | None) -> None:
        if row_index is not None and 0 <= row_index < len(self._filtered):
            self._set_selected(self._filtered[row_index])
        else:
            self._set_selected(None)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self._sync_selection_from_row(event.cursor_row)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self._sync_selection_from_row(event.cursor_row)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self._apply_filters()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "filter-select":
            self._apply_filters()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-back":
            self.app.pop_screen()
        elif btn_id == "btn-refresh":
            self._refresh_data("Liste actualisée.")
        elif btn_id == "btn-reset":
            self.query_one("#search-input", Input).value = ""
            self.query_one("#filter-select", Select).value = "ALL"
            self._apply_filters("Filtres réinitialisés.")
        elif btn_id == "btn-create":
            self.app.push_screen(
                FormuleActionModal(action="create"),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif btn_id == "btn-edit":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez sélectionner une formule."
                )
                return
            self.app.push_screen(
                FormuleActionModal(action="edit", target_formule=self._selected),
                lambda msg: self._refresh_data(msg) if msg else None,
            )