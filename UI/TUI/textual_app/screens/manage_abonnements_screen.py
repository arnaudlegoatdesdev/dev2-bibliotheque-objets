from __future__ import annotations

from Enums.StatutAbonnement import StatutAbonnement
from UI.TUI.textual_app.modals.abonnement_action_modal import AbonnementActionModal

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Select, Static

class ManageAbonnementsScreen(Screen[None]):
    """Écran de gestion des abonnements (même design que ManageUsersScreen)."""

    BINDINGS = [
        ("escape", "app.pop_screen", "Retour"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._abonnements: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._membre_labels: dict[str, str] = {}
        self._benevole_labels: dict[str, str] = {}
        self._formule_labels: dict[str, str] = {}
        self._formules: list[dict[str, Any]] = []

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des abonnements", classes="title")
            yield Static(
                "Les abonnements sont créés lors de l'inscription d'un membre (validité 1 an).",
                classes="subtitle",
            )

            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (ID abonnement, membre, formule, bénévole)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Tous les statuts", "ALL"),
                        (str(StatutAbonnement.ACTIF), str(StatutAbonnement.ACTIF)),
                        (str(StatutAbonnement.EXPIRE), str(StatutAbonnement.EXPIRE)),
                        (str(StatutAbonnement.SUSPENDU), str(StatutAbonnement.SUSPENDU)),
                    ],
                    value="ALL",
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")

            yield Static(
                "Sélectionnez un abonnement pour afficher ses détails.",
                id="detail-box",
                classes="detail-box",
            )

            with Horizontal(classes="action-row"):
                yield Button("Renouveler (+1 an)", variant="primary", id="btn-renew")
                yield Button("Résilier abonnement", variant="warning", id="btn-resilier")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Retour", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#manage-table", DataTable)
        table.add_columns(
            "ID", "Membre", "Formule", "Début", "Fin", "Statut", "Bénévole"
        )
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
                if hasattr(val, "isoformat"):
                    return val.isoformat()[:10]
                text = str(val).strip()
                if text:
                    return text
        return ""

    def _format_person_name(self, person: Any, fallback: str = "") -> str:
        prenom = self._get_val(person, "prenom", "first_name")
        nom = self._get_val(person, "nom", "last_name")
        full_name = f"{prenom} {nom}".strip()
        return full_name or fallback

    def _load_membre_labels(self, abonnements: list[dict[str, Any]]) -> dict[str, str]:
        labels: dict[str, str] = {}
        ids = {
            self._get_val(ab, "id_membre")
            for ab in abonnements
            if self._get_val(ab, "id_membre")
        }

        membre_service = getattr(self.app, "membre_service", None)
        if membre_service is not None and callable(getattr(membre_service, "list_membres", None)):
            try:
                membres = membre_service.list_membres() or []
            except Exception:
                membres = []

            for m in membres:
                mid = self._get_val(m, "id_membre")
                if mid:
                    labels[mid] = self._format_person_name(m, fallback=mid)

        for mid in ids:
            if mid not in labels:
                labels[mid] = mid
        return labels

    def _load_benevole_labels(self, abonnements: list[dict[str, Any]]) -> dict[str, str]:
        labels: dict[str, str] = {}
        matricules = {
            self._get_val(ab, "mat_benevole").upper()
            for ab in abonnements
            if self._get_val(ab, "mat_benevole")
        }

        user_service = getattr(self.app, "user_service", None)
        if user_service is not None and callable(getattr(user_service, "list_users_detailed", None)):
            try:
                users = user_service.list_users_detailed() or []
            except Exception:
                users = []

            for user in users:
                mat = self._get_val(user, "matricule", "mat_benevole").upper()
                if mat:
                    labels[mat] = self._format_person_name(user, fallback=mat)

        for mat in matricules:
            if mat not in labels:
                labels[mat] = mat
        return labels

    def _load_formule_labels(
        self, abonnements: list[dict[str, Any]]
    ) -> tuple[dict[str, str], list[dict[str, Any]]]:
        labels: dict[str, str] = {}
        formules_list: list[dict[str, Any]] = []
        ids = {
            self._get_val(ab, "id_type_abonnement", "id_formule_abonnement")
            for ab in abonnements
            if self._get_val(ab, "id_type_abonnement", "id_formule_abonnement")
        }

        formule_service = getattr(self.app, "formule_service", None)
        if formule_service is not None and callable(getattr(formule_service, "list_formules", None)):
            try:
                raw_formules = formule_service.list_formules() or []
            except Exception:
                raw_formules = []

            for f in raw_formules:
                f_dict = f if isinstance(f, dict) else {"_obj": f}
                formules_list.append(f_dict)
                fid = self._get_val(f, "id_type_abonnement", "id_formule_abonnement")
                titre = self._get_val(f, "titre", "nom", "libelle")
                if fid:
                    labels[fid] = titre or fid

        for fid in ids:
            if fid not in labels:
                labels[fid] = fid
        return labels, formules_list

    def _membre_display(self, id_membre: str) -> str:
        clean_id = id_membre.strip()
        if not clean_id:
            return "—"
        return self._membre_labels.get(clean_id, clean_id)

    def _benevole_display(self, mat_benevole: str) -> str:
        clean_mat = mat_benevole.strip().upper()
        if not clean_mat:
            return "—"
        return self._benevole_labels.get(clean_mat, clean_mat)

    def _formule_display(self, id_formule: str) -> str:
        clean_id = id_formule.strip()
        if not clean_id:
            return "—"
        return self._formule_labels.get(clean_id, clean_id)

    def _get_statut(self, ab: dict[str, Any]) -> str:
        return self._get_val(ab, "status_abonnement", "statut")

    def _refresh_data(self, status_message: str | None = None) -> None:
        try:
            raw = self.app.abonnement_service.list_abonnements()  # type: ignore[attr-defined]
            self._abonnements = list(raw) if raw is not None else []
        except Exception as exc:
            self._abonnements = []
            status_message = f"Erreur lors du chargement des abonnements : {exc}"

        self._membre_labels = self._load_membre_labels(self._abonnements)
        self._benevole_labels = self._load_benevole_labels(self._abonnements)
        self._formule_labels, self._formules = self._load_formule_labels(self._abonnements)
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        status_filter = self.query_one("#filter-select", Select).value

        result = list(self._abonnements)
        if status_filter and status_filter != "ALL" and status_filter != Select.BLANK:
            result = [
                ab
                for ab in result
                if self._get_statut(ab).strip().lower() == str(status_filter).lower()
            ]
        if query:
            result = [
                ab
                for ab in result
                if query in self._get_val(ab, "id_abonnement").lower()
                or query in self._get_val(ab, "id_membre").lower()
                or query in self._membre_display(self._get_val(ab, "id_membre")).lower()
                or query in self._get_val(ab, "id_type_abonnement", "id_formule_abonnement").lower()
                or query
                in self._formule_display(
                    self._get_val(ab, "id_type_abonnement", "id_formule_abonnement")
                ).lower()
                or query in self._get_val(ab, "mat_benevole").lower()
                or query in self._benevole_display(self._get_val(ab, "mat_benevole")).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()

        for ab in self._filtered:
            id_membre = self._get_val(ab, "id_membre")
            id_formule = self._get_val(ab, "id_type_abonnement", "id_formule_abonnement")
            mat_benevole = self._get_val(ab, "mat_benevole")
            table.add_row(
                self._get_val(ab, "id_abonnement"),
                self._membre_display(id_membre),
                self._formule_display(id_formule),
                self._get_val(ab, "date_debut"),
                self._get_val(ab, "date_fin"),
                self._get_statut(ab),
                self._benevole_display(mat_benevole),
            )

        if self._filtered:
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} abonnement(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, abonnement: dict[str, Any] | None) -> None:
        self._selected = abonnement
        detail = self.query_one("#detail-box", Static)
        if not abonnement:
            detail.update("Sélectionnez un abonnement pour afficher ses détails.")
            return
        id_membre = self._get_val(abonnement, "id_membre")
        id_formule = self._get_val(abonnement, "id_type_abonnement", "id_formule_abonnement")
        mat_benevole = self._get_val(abonnement, "mat_benevole")
        detail.update(
            f"Abonnement : {self._get_val(abonnement, 'id_abonnement') or '—'} | "
            f"Statut : {self._get_statut(abonnement) or '—'}\n"
            f"Membre : {self._membre_display(id_membre)} | "
            f"Formule : {self._formule_display(id_formule)}\n"
            f"Période : {self._get_val(abonnement, 'date_debut') or '—'} -> "
            f"{self._get_val(abonnement, 'date_fin') or '—'} | "
            f"Bénévole / Admin : {self._benevole_display(mat_benevole)}"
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
        elif btn_id == "btn-renew":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez sélectionner un abonnement à renouveler."
                )
                return
            id_membre = self._get_val(self._selected, "id_membre")
            self.app.push_screen(
                AbonnementActionModal(
                    action="renew",
                    target_abonnement=self._selected,
                    formules=self._formules,
                    membre_label=self._membre_display(id_membre),
                ),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif btn_id == "btn-resilier":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez sélectionner un abonnement à résilier."
                )
                return
            id_abonnement = self._get_val(self._selected, "id_abonnement")
            if not id_abonnement:
                self.query_one("#manage-feedback", Static).update(
                    "Identifiant d'abonnement introuvable."
                )
                return
            try:
                self.app.abonnement_service.resilier_abonnement(  # type: ignore[attr-defined]
                    id_abonnement=id_abonnement,
                )
                self._refresh_data(f"Succès : abonnement {id_abonnement} résilié.")
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(f"Erreur : {exc}")