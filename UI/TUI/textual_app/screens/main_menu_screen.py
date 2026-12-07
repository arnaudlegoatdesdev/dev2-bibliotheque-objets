
from UI.TUI.textual_app.screens.manage_abonnements_screen import ManageAbonnementsScreen
from UI.TUI.textual_app.screens.manage_formules_screen import ManageFormulesScreen
from UI.TUI.textual_app.screens.manage_membres_screen import ManageMembresScreen
from UI.TUI.textual_app.screens.manage_users_screen import ManageUsersScreen

from dataclasses import dataclass
from typing import Callable

from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Label, Static


@dataclass(frozen=True)
class MenuModule:
    id: str
    title: str
    shortcut: str
    description: str
    category: str
    action_name: str
    admin_only: bool = False
    variant: str = "default"


class MainMenuScreen(Screen):
    """Menu principal modulaire après authentification."""

    MODULES: tuple[MenuModule, ...] = (
        # --- Domaine : Membres & Abonnements ---
        MenuModule(
            id="btn-manage-membres",
            title="Membres (M)",
            shortcut="m",
            description="Inscrire, rechercher et gérer les adhérents",
            category="Adhérents & Abonnements",
            action_name="open_manage_membres",
            variant="primary",
        ),
        MenuModule(
            id="btn-manage-abonnements",
            title="Abonnements (A)",
            shortcut="a",
            description="Renouveler, suspendre ou suivre les validités",
            category="Adhérents & Abonnements",
            action_name="open_manage_abonnements",
            variant="primary",
        ),
        MenuModule(
            id="btn-manage-formules",
            title="Formules (F)",
            shortcut="f",
            description="Tarifs, quotas d'emprunts et offres",
            category="Adhérents & Abonnements",
            action_name="open_manage_formules",
        ),
        # --- Domaine : Administration ---
        MenuModule(
            id="btn-manage-users",
            title="Utilisateurs (U)",
            shortcut="u",
            description="Comptes bénévoles, administrateurs et rôles",
            category="Administration",
            action_name="open_manage_users",
            admin_only=True,
        ),
        # Ajoute tes futurs modules ici (ex. Objets, Emprunts, Réservations...)
    )

    BINDINGS = [
        ("u", "open_manage_users", "Utilisateurs"),
        ("m", "open_manage_membres", "Membres"),
        ("f", "open_manage_formules", "Formules"),
        ("a", "open_manage_abonnements", "Abonnements"),
        ("l", "logout", "Déconnexion"),
    ]

    DEFAULT_CSS = """
    MainMenuScreen .menu-panel {
        width: 100%;
        height: 1fr;
        padding: 1 2;
    }
    MainMenuScreen .session-card {
        border: round $primary;
        padding: 1 2;
        margin-bottom: 1;
        background: $surface;
    }
    MainMenuScreen .category-title {
        text-style: bold;
        color: $accent;
        margin-top: 1;
        margin-bottom: 0;
    }
    MainMenuScreen .modules-grid {
        grid-size: 2;
        grid-gutter: 1 2;
        height: auto;
        margin-bottom: 1;
    }
    MainMenuScreen .module-card {
        border: round $panel-lighten-2;
        padding: 1;
        height: auto;
        background: $surface;
    }
    MainMenuScreen .module-card Button {
        width: 100%;
    }
    MainMenuScreen .module-desc {
        color: $text-muted;
        margin-top: 1;
    }
    MainMenuScreen .footer-actions {
        height: auto;
        align: right middle;
        margin-top: 1;
        padding-top: 1;
        border-top: solid $panel-lighten-2;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="menu-panel"):
            yield Label("Menu Principal — Bibliothèque d'Objets", classes="title")
            yield Static(
                "Sélectionnez un module ou utilisez son raccourci clavier.",
                classes="subtitle",
            )

            yield Static("", id="session-info", classes="session-card")

            is_admin = self._is_admin()
            visible_modules = [
                m for m in self.MODULES if not m.admin_only or is_admin
            ]

            categories: list[str] = []
            for mod in visible_modules:
                if mod.category not in categories:
                    categories.append(mod.category)

            with VerticalScroll(classes="modules-scroll"):
                for category in categories:
                    yield Label(category, classes="category-title")
                    with Grid(classes="modules-grid"):
                        for mod in visible_modules:
                            if mod.category != category:
                                continue
                            with Vertical(classes="module-card"):
                                yield Button(
                                    mod.title,
                                    id=mod.id,
                                    variant=mod.variant,  # type: ignore[arg-type]
                                )
                                yield Static(mod.description, classes="module-desc")

            with Horizontal(classes="footer-actions"):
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

    def _is_admin(self) -> bool:
        session = self.app.current_session or {}
        session_user = session.get("user", {})
        return str(session_user.get("role", "")).strip().lower() == "administrateur"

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
        if not self._is_admin():
            self.query_one("#main-feedback", Static).update(
                "Accès réservé aux administrateurs."
            )
            return
        self.app.push_screen(ManageUsersScreen())

    def action_open_manage_membres(self) -> None:
        if getattr(self.app, "membre_service", None) is None:
            self.query_one("#main-feedback", Static).update(
                "Service Membres non initialisé sur l'application."
            )
            return
        self.app.push_screen(ManageMembresScreen())

    def action_open_manage_formules(self) -> None:
        if getattr(self.app, "formule_service", None) is None:
            self.query_one("#main-feedback", Static).update(
                "Service Formules d'abonnement non initialisé sur l'application."
            )
            return
        self.app.push_screen(ManageFormulesScreen())

    def action_open_manage_abonnements(self) -> None:
        if getattr(self.app, "abonnement_service", None) is None:
            self.query_one("#main-feedback", Static).update(
                "Service Abonnements non initialisé sur l'application."
            )
            return
        self.app.push_screen(ManageAbonnementsScreen())

    def action_logout(self) -> None:
        session_id = (self.app.current_session or {}).get("session_id")
        if session_id and hasattr(self.app.auth_service, "logout"):
            self.app.auth_service.logout(session_id)
        self.app.current_session = None
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-logout":
            self.action_logout()
            return

        handlers: dict[str, Callable[[], None]] = {
            "btn-manage-users": self.action_open_manage_users,
            "btn-manage-membres": self.action_open_manage_membres,
            "btn-manage-formules": self.action_open_manage_formules,
            "btn-manage-abonnements": self.action_open_manage_abonnements,
        }
        handler = handlers.get(btn_id or "")
        if handler:
            handler()