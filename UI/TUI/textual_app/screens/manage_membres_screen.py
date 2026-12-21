from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Select, Static

from UI.TUI.textual_app.modals.membre_action_modal import MembreActionModal


def _get_current_session_id(app: Any) -> str:
    session = getattr(app, "current_session", None)
    if isinstance(session, dict):
        return str(session.get("session_id", "")).strip()
    if isinstance(session, str):
        return session.strip()
    return ""


class ManageMembresScreen(Screen[None]):
    """Écran de gestion des membres (même design que ManageUsersScreen)."""

    BINDINGS = [
        ("escape", "app.pop_screen", "Retour"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._membres: list[dict[str, Any]] = []
        self._filtered: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None
        self._benevole_labels: dict[str, str] = {}
        self._formule_labels: dict[str, str] = {}
        self._latest_abn_by_membre: dict[str, dict[str, Any]] = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des membres", classes="title")
            yield Static(
                "Consultez, recherchez, créez (avec abonnement), modifiez ou résiliez l'abonnement.",
                classes="subtitle",
            )

            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher (nom, prénom, e-mail, ID, formule, bénévole)...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Tous les bénévoles", "ALL"),
                    ],
                    value="ALL",
                    id="filter-select",
                    classes="filter-select",
                )
                yield Button("Réinitialiser", id="btn-reset")

            yield DataTable(id="manage-table", classes="manage-table", cursor_type="row")

            yield Static(
                "Sélectionnez un membre pour afficher ses détails.",
                id="detail-box",
                classes="detail-box",
            )

            with Horizontal(classes="action-row"):
                yield Button("Créer", variant="primary", id="btn-create")
                yield Button("Modifier", id="btn-edit")
                yield Button("Résilier abonnement", variant="warning", id="btn-resilier")
                yield Button("Rafraîchir", id="btn-refresh")
                yield Button("Retour", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#manage-table", DataTable)
        table.add_columns(
            "ID",
            "Nom",
            "Prénom",
            "Téléphone",
            "E-mail",
            "Adresse",
            "Formule",
            "Statut abn.",
            "Expiration",
            "Bénévole",
        )
        self._refresh_data()

    def _get_val(self, item: Any, *keys: str) -> str:
        target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
        for key in keys:
            if isinstance(target, dict):
                val = target.get(key)
            else:
                val = getattr(target, key, None)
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

    def _load_benevole_labels(self, membres: list[dict[str, Any]]) -> dict[str, str]:
        labels: dict[str, str] = {}
        matricules = {
            self._get_val(m, "mat_benevole").upper()
            for m in membres
            if self._get_val(m, "mat_benevole")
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

    def _load_formule_labels(self) -> dict[str, str]:
        labels: dict[str, str] = {}
        formule_service = getattr(self.app, "formule_service", None)
        if formule_service is not None and callable(getattr(formule_service, "list_formules", None)):
            try:
                raw_formules = formule_service.list_formules() or []
            except Exception:
                raw_formules = []

            for f in raw_formules:
                fid = self._get_val(f, "id_type_abonnement", "id_formule_abonnement")
                titre = self._get_val(f, "titre", "nom", "libelle")
                if fid:
                    labels[fid] = titre or fid
        return labels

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

    def _load_latest_abonnements(self) -> dict[str, dict[str, Any]]:
        abn_service = getattr(self.app, "abonnement_service", None)
        if abn_service is None or not callable(getattr(abn_service, "list_abonnements", None)):
            return {}
        try:
            raw_abns = abn_service.list_abonnements() or []
        except Exception:
            return {}

        by_membre: dict[str, dict[str, Any]] = {}
        for abn in raw_abns:
            id_membre = self._get_val(abn, "id_membre")
            if not id_membre:
                continue
            statut = self._get_val(
                abn,
                "status_abonnement",
                "statut",
                "statut_abonnement",
                "etat",
                "status",
            ).lower()
            current = by_membre.get(id_membre)
            if current is None:
                by_membre[id_membre] = abn if isinstance(abn, dict) else {"_obj": abn}
            else:
                current_statut = self._get_val(
                    current,
                    "status_abonnement",
                    "statut",
                    "statut_abonnement",
                    "etat",
                    "status",
                ).lower()
                if statut == "actif" or current_statut != "actif":
                    by_membre[id_membre] = abn if isinstance(abn, dict) else {"_obj": abn}
        return by_membre

    def _abn_info_for_membre(self, id_membre: str) -> tuple[str, str, str]:
        abn = self._latest_abn_by_membre.get(id_membre)
        if not abn:
            return "—", "Aucun", "—"
        id_formule = self._get_val(abn, "id_type_abonnement", "id_formule_abonnement")
        formule_nom = self._formule_display(id_formule) if id_formule else "—"
        statut = (
            self._get_val(
                abn,
                "status_abonnement",
                "statut",
                "statut_abonnement",
                "etat",
                "status",
            )
            or "—"
        )
        date_exp = self._get_val(abn, "date_fin", "date_expiration", "fin") or "—"
        return formule_nom, statut, date_exp

    def _rebuild_benevole_options(self) -> None:
        select = self.query_one("#filter-select", Select)
        current_value = select.value
        benevoles = sorted(
            {
                self._get_val(m, "mat_benevole").upper()
                for m in self._membres
                if self._get_val(m, "mat_benevole")
            }
        )
        options: list[tuple[str, str]] = [("Tous les bénévoles", "ALL")] + [
            (f"Bénévole : {self._benevole_display(b)}", b) for b in benevoles
        ]
        select.set_options(options)
        valid_values = {val for _, val in options}
        select.value = current_value if current_value in valid_values else "ALL"

    def _refresh_data(self, status_message: str | None = None) -> None:
        try:
            raw = self.app.membre_service.list_membres()  # type: ignore[attr-defined]
            self._membres = list(raw) if raw is not None else []
        except Exception as exc:
            self._membres = []
            status_message = f"Erreur chargement membres : {type(exc).__name__}: {exc}"

        self._benevole_labels = self._load_benevole_labels(self._membres)
        self._formule_labels = self._load_formule_labels()
        self._latest_abn_by_membre = self._load_latest_abonnements()
        self._rebuild_benevole_options()
        self._apply_filters(status_message)

    def _apply_filters(self, status_message: str | None = None) -> None:
        query = self.query_one("#search-input", Input).value.strip().lower()
        benevole_filter = self.query_one("#filter-select", Select).value

        result = list(self._membres)
        if benevole_filter and benevole_filter != "ALL" and benevole_filter != Select.BLANK:
            result = [
                m
                for m in result
                if self._get_val(m, "mat_benevole").upper() == str(benevole_filter).upper()
            ]
        if query:
            result = [
                m
                for m in result
                if query in self._get_val(m, "id_membre").lower()
                or query in self._get_val(m, "nom").lower()
                or query in self._get_val(m, "prenom").lower()
                or query in self._get_val(m, "email").lower()
                or query in self._abn_info_for_membre(self._get_val(m, "id_membre"))[0].lower()
                or query in self._benevole_display(self._get_val(m, "mat_benevole")).lower()
            ]

        self._filtered = result
        table = self.query_one("#manage-table", DataTable)
        table.clear()

        for m in self._filtered:
            id_membre = self._get_val(m, "id_membre")
            formule_nom, statut_abn, date_exp = self._abn_info_for_membre(id_membre)
            benevole_nom = self._benevole_display(self._get_val(m, "mat_benevole"))
            table.add_row(
                id_membre,
                self._get_val(m, "nom"),
                self._get_val(m, "prenom"),
                self._get_val(m, "tel", "telephone"),
                self._get_val(m, "email"),
                self._get_val(m, "adresse"),
                formule_nom,
                statut_abn,
                date_exp,
                benevole_nom,
            )

        if self._filtered:
            self._set_selected(self._filtered[0])
        else:
            self._set_selected(None)

        summary = f"{len(self._filtered)} membre(s) affiché(s)."
        msg = f"{status_message} — {summary}" if status_message else summary
        self.query_one("#manage-feedback", Static).update(msg)

    def _set_selected(self, membre: dict[str, Any] | None) -> None:
        self._selected = membre
        detail = self.query_one("#detail-box", Static)
        if not membre:
            detail.update("Sélectionnez un membre pour afficher ses détails.")
            return
        id_membre = self._get_val(membre, "id_membre")
        tel_val = self._get_val(membre, "tel", "telephone") or "—"
        formule_nom, statut_abn, date_exp = self._abn_info_for_membre(id_membre)
        benevole_nom = self._benevole_display(self._get_val(membre, "mat_benevole"))
        detail.update(
            f"ID : {id_membre or '—'} | "
            f"Nom complet : {self._get_val(membre, 'prenom')} {self._get_val(membre, 'nom')}\n"
            f"E-mail : {self._get_val(membre, 'email') or '—'} | Tél : {tel_val}\n"
            f"Adresse : {self._get_val(membre, 'adresse') or '—'} | "
            f"Formule : {formule_nom} | Statut : {statut_abn} | Expiration : {date_exp}\n"
            f"Bénévole / Admin : {benevole_nom}"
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

    def _resilier_membre_abonnement(self, id_membre: str) -> str:
        abonnements = self.app.abonnement_service.list_abonnements()  # type: ignore[attr-defined]
        membre_abns = [
            a for a in abonnements if self._get_val(a, "id_membre") == id_membre
        ]
        if not membre_abns:
            raise ValueError(f"Aucun abonnement trouvé pour le membre {id_membre}.")

        cible = next(
            (
                a
                for a in membre_abns
                if self._get_val(
                    a,
                    "status_abonnement",
                    "statut",
                    "statut_abonnement",
                    "etat",
                    "status",
                ).lower()
                == "actif"
            ),
            membre_abns[-1],
        )
        id_abonnement = self._get_val(cible, "id_abonnement")
        self.app.abonnement_service.resilier_abonnement(  # type: ignore[attr-defined]
            id_abonnement=id_abonnement,
        )
        return f"Succès : abonnement {id_abonnement} résilié pour {id_membre}."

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
            try:
                formules = self.app.formule_service.list_formules()  # type: ignore[attr-defined]
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(
                    f"Erreur chargement formules : {exc}"
                )
                return
            self.app.push_screen(
                MembreActionModal(action="create", formules=formules),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif btn_id == "btn-edit":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez sélectionner un membre."
                )
                return
            self.app.push_screen(
                MembreActionModal(action="edit", target_membre=self._selected),
                lambda msg: self._refresh_data(msg) if msg else None,
            )
        elif btn_id == "btn-resilier":
            if not self._selected:
                self.query_one("#manage-feedback", Static).update(
                    "Veuillez sélectionner un membre dont l'abonnement doit être résilié."
                )
                return
            try:
                msg = self._resilier_membre_abonnement(
                    self._get_val(self._selected, "id_membre")
                )
                self._refresh_data(msg)
            except Exception as exc:
                self.query_one("#manage-feedback", Static).update(f"Erreur : {exc}")