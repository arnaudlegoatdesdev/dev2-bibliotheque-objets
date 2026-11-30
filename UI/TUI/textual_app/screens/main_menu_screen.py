from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Label, Static

from UI.TUI.textual_app.screens.manage_users_screen import ManageUsersScreen


class MainMenuScreen(Screen):
    """Menu principal après authentification."""

    BINDINGS = [
        ("u", "open_manage_users", "Gérer utilisateur"),
        ("l", "logout", "Déconnexion"),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="menu-panel"):
            yield Label("Menu Principal — Bibliothèque d'Objets", classes="title")
            yield Static(
                "Sélectionnez un module pour continuer.",
                classes="subtitle",
            )

            yield Static("", id="session-info", classes="session-card")

            with Horizontal(classes="button-row"):
                session = self.app.current_session or {}
                session_user = session.get("user", {})
                if session_user.get("role") == "administrateur":
                    yield Button(
                        "Gérer utilisateur (U)",
                        id="btn-manage-users",
                        variant="primary",
                    )
                yield Button(
                    "Se déconnecter (L)",
                    id="btn-logout",
                    variant="warning",
                )

            yield Static("", id="main-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self._refresh_session_card()

    def on_screen_resume(self) -> None:
        self._refresh_session_card()

    def _refresh_session_card(self) -> None:
        session = self.app.current_session or {}
        session_user = session.get("user", {})
        nom_complet = (
            f"{session_user.get('prenom', '')} {session_user.get('nom', '')}".strip()
            or session_user.get("email", "Utilisateur")
        )
        email = session_user.get("email", "—")
        matricule = session_user.get("matricule") or "—"
        role = session_user.get("role", "—")
        statut = session_user.get("statut", "—")
        session_id = session.get("session_id", "—")

        self.query_one("#session-info", Static).update(
            f"Utilisateur : {nom_complet} ({email})\n"
            f"Matricule   : {matricule} | Rôle : {role} | Statut : {statut}\n"
            f"Session ID  : {session_id}"
        )

    def action_open_manage_users(self) -> None:
        self.app.push_screen(ManageUsersScreen())

    def action_logout(self) -> None:
        session_id = (self.app.current_session or {}).get("session_id")
        if session_id and hasattr(self.app.auth_service, "logout"):
            self.app.auth_service.logout(session_id)
        self.app.current_session = None
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-manage-users":
            session = self.app.current_session or {}
            session_user = session.get("user", {})
            if session_user.get("role") == "administrateur":
                self.action_open_manage_users()
        elif event.button.id == "btn-logout":
            self.action_logout()