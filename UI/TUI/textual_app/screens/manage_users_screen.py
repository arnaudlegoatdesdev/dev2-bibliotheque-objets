from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Select,
    Static,
)

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import ApplicationException
from UI.TUI.textual_app.modals.user_action_modal import UserActionModal


class ManageUsersScreen(Screen):
    """Écran complet de gestion des utilisateurs : recherche, filtres, détails et actions."""

    BINDINGS = [
        ("escape", "app.pop_screen", "Retour"),
        ("r", "refresh_users", "Actualiser"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._visible_users: list[dict[str, Any]] = []
        self._selected_user: dict[str, Any] | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="manage-panel"):
            yield Label("Gestion des utilisateurs — Vue complète", classes="title")

            # 1. Recherche + filtres par rôle et statut
            with Horizontal(classes="toolbar-row"):
                yield Input(
                    placeholder="Rechercher par nom, prénom, e-mail ou matricule...",
                    id="search-input",
                    classes="search-input",
                )
                yield Select(
                    options=[
                        ("Tous les rôles", "ALL"),
                        ("Administrateur", RoleUser.ADMINISTRATEUR.name),
                        ("Bénévole", RoleUser.BENEVOLE.name),
                    ],
                    value="ALL",
                    allow_blank=False,
                    id="filter-role",
                    classes="filter-select",
                )
                yield Select(
                    options=[
                        ("Tous les statuts", "ALL"),
                        ("Actif (ACTIF)", StatutUser.ACTIF.name),
                        ("Inactif (INACTIF)", StatutUser.INACTIF.name),
                    ],
                    value="ALL",
                    allow_blank=False,
                    id="filter-status",
                    classes="filter-select",
                )
                yield Button("Filtrer", id="btn-search", variant="primary")
                yield Button("Réinitialiser", id="btn-reset-filters")

            # 2. Tableau détaillé de tous les utilisateurs
            yield DataTable(id="users-table", classes="manage-table")

            # 3. Fiche détaillée de l'utilisateur sélectionné
            yield Static(
                "Sélectionnez une ligne dans le tableau pour voir tous les détails.",
                id="user-detail-box",
                classes="detail-box",
            )

            # 4. Actions principales du module utilisateur
            with Horizontal(classes="action-row"):
                yield Button("Créer utilisateur", id="btn-create", variant="primary")
                yield Button("Modifier utilisateur", id="btn-profile")
                yield Button("Changer mon mot de passe", id="btn-password")
                yield Button(
                    "Reset mot de passe (Admin)",
                    id="btn-reset-password",
                    variant="warning",
                )

            # 5. Activation / désactivation par matricule + retour
            with Horizontal(classes="action-row"):
                yield Input(
                    placeholder="Matricule cible (ex. BEN-2026-0001)",
                    id="matricule-input",
                    classes="matricule-input",
                )
                yield Button("Activer", id="btn-activate", variant="success")
                yield Button("Désactiver", id="btn-deactivate", variant="error")
                yield Button("Retour menu", id="btn-back")

            yield Static("", id="manage-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#users-table", DataTable)
        table.cursor_type = "row"
        table.zebra_stripes = True
        table.add_columns(
            "N°",
            "Matricule",
            "Nom",
            "Prénom",
            "Date naissance",
            "E-mail",
            "Téléphone",
            "Image",
            "Rôle",
            "Statut",
            "Créé le",
            "MAJ le",
        )
        self._apply_filters_and_refresh()

    def action_refresh_users(self) -> None:
        self._apply_filters_and_refresh()

    def _normalize_role_value(self, raw_role: Any) -> str:
        if isinstance(raw_role, RoleUser):
            return raw_role.name
        text = str(raw_role or "").strip().upper()
        if "ADMIN" in text:
            return RoleUser.ADMINISTRATEUR.name
        if "BENEV" in text or "BÉNÉV" in text:
            return RoleUser.BENEVOLE.name
        return text

    def _normalize_status_value(self, raw_status: Any) -> str:
        if isinstance(raw_status, StatutUser):
            return raw_status.name
        text = str(raw_status or "").strip().upper()
        if "INACT" in text:
            return StatutUser.INACTIF.name
        if "ACT" in text:
            return StatutUser.ACTIF.name
        return text

    def _apply_filters_and_refresh(self) -> None:
        table = self.query_one("#users-table", DataTable)
        feedback = self.query_one("#manage-feedback", Static)
        search_text = self.query_one("#search-input", Input).value.strip()
        role_filter = str(self.query_one("#filter-role", Select).value or "ALL")
        status_filter = str(self.query_one("#filter-status", Select).value or "ALL")

        table.clear()
        self._visible_users = []
        self._selected_user = None

        try:
            users = (
                self.app.user_service.search_users(search_text)  # type: ignore[attr-defined]
                if search_text
                else self.app.user_service.list_users_detailed()  # type: ignore[attr-defined]
            )

            filtered: list[dict[str, Any]] = []
            for user in users:
                user_role_name = self._normalize_role_value(user.get("role"))
                user_status_name = self._normalize_status_value(user.get("statut"))

                if role_filter != "ALL" and user_role_name != role_filter:
                    continue
                if status_filter != "ALL" and user_status_name != status_filter:
                    continue
                filtered.append(user)

            self._visible_users = filtered

            for index, user in enumerate(filtered):
                table.add_row(
                    str(index + 1),
                    str(user.get("matricule") or "—"),
                    str(user.get("nom") or "—"),
                    str(user.get("prenom") or "—"),
                    str(user.get("date_naissance") or "—"),
                    str(user.get("email") or "—"),
                    str(user.get("telephone") or "—"),
                    str(user.get("image") or "—"),
                    str(user.get("role") or "—"),
                    str(user.get("statut") or "—"),
                    str(user.get("create_at") or "—"),
                    str(user.get("update_at") or "—"),
                    key=str(index),
                )

            if filtered:
                self._update_detail_box(filtered[0])
            else:
                self.query_one("#user-detail-box", Static).update(
                    "Aucun utilisateur ne correspond aux critères sélectionnés."
                )

            feedback.update(
                f"{len(filtered)} utilisateur(s) affiché(s) "
                f"(recherche: '{search_text or 'aucune'}', rôle: {role_filter}, statut: {status_filter})."
            )
        except ApplicationException as exc:
            feedback.update(f"Erreur : {exc}")

    def _update_detail_box(self, user: dict[str, Any]) -> None:
        self._selected_user = user
        detail_box = self.query_one("#user-detail-box", Static)
        matricule = str(user.get("matricule") or "—")
        created_value = user.get("created_at") or user.get("create_at") or "—"
        summary = (
            f"Matricule : {matricule} | Nom : {user.get('nom', '—')} {user.get('prenom', '—')} | "
            f"Né(e) le : {user.get('date_naissance', '—')} | Rôle : {user.get('role', '—')} | "
            f"Statut : {user.get('statut', '—')}\n"
            f"E-mail : {user.get('email', '—')} | Téléphone : {user.get('telephone', '—')} | "
            f"Image : {user.get('image', '—')} | ID : {user.get('id_user', '—')} | "
            f"Créé : {created_value} | MAJ : {user.get('update_at', '—')}"
        )
        detail_box.update(summary)

        if matricule != "—":
            self.query_one("#matricule-input", Input).value = matricule

    def _select_user_from_row_key(self, row_key: Any) -> None:
        if row_key is None:
            return
        try:
            idx = int(str(row_key.value))
            if 0 <= idx < len(self._visible_users):
                self._update_detail_box(self._visible_users[idx])
        except (ValueError, TypeError):
            pass

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self._select_user_from_row_key(event.row_key)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self._select_user_from_row_key(event.row_key)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id in ("filter-role", "filter-status"):
            self._apply_filters_and_refresh()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "search-input":
            self._apply_filters_and_refresh()

    def _open_modal(
        self, action: str, target_user: dict[str, Any] | None = None
    ) -> None:
        def _after_modal(message: str | None) -> None:
            if message:
                self._apply_filters_and_refresh()
                self.query_one("#manage-feedback", Static).update(message)

        self.app.push_screen(
            UserActionModal(action=action, target_user=target_user),
            _after_modal,
        )


    def _change_status(self, status: StatutUser) -> None:
        matricule = self.query_one("#matricule-input", Input).value.strip()
        feedback = self.query_one("#manage-feedback", Static)
        session = getattr(self.app, "current_session", None) or {}
        user_info = session.get("user", {})

        try:
            res = self.app.user_service.set_user_status_by_matricule(  # type: ignore[attr-defined]
                matricule=matricule,
                statut=status,
                admin_id=user_info.get("id_user"),
                session_id=session.get("session_id"),
                auth_service=self.app.auth_service,  # type: ignore[attr-defined]
            )
            feedback.update(f"Succès : {res['message']}")
            self._apply_filters_and_refresh()
        except ApplicationException as exc:
            feedback.update(f"Erreur : {exc}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-search":
            self._apply_filters_and_refresh()
        elif btn_id == "btn-reset-filters":
            self.query_one("#search-input", Input).value = ""
            self.query_one("#filter-role", Select).value = "ALL"
            self.query_one("#filter-status", Select).value = "ALL"
            self._apply_filters_and_refresh()
        elif btn_id == "btn-create":
            self._open_modal("create")
        elif btn_id == "btn-profile":
            if self._selected_user is None:
                self.query_one("#manage-feedback", Static).update(
                    "Erreur : sélectionnez d'abord un utilisateur dans la liste."
                )
                return
            self._open_modal("profile", target_user=self._selected_user)
        elif btn_id == "btn-password":
            self._open_modal("password")
        elif btn_id == "btn-reset-password":
            if self._selected_user is None:
                self.query_one("#manage-feedback", Static).update(
                    "Erreur : sélectionnez d'abord un utilisateur dans la liste."
                )
                return
            self._open_modal("reset", target_user=self._selected_user)
        elif btn_id == "btn-activate":
            self._change_status(StatutUser.ACTIF)
        elif btn_id == "btn-deactivate":
            self._change_status(StatutUser.INACTIF)
        elif btn_id == "btn-back":
            self.app.pop_screen()