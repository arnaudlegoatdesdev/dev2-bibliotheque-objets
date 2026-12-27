from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.events import Resize
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Header, Label, Static

from UI.TUI.textual_app.screens.ManageCategoriesValeurScreen import ManageCategoriesValeurScreen
from UI.TUI.textual_app.screens.ManageObjetsScreen import ManageObjetsScreen
from UI.TUI.textual_app.screens.ManageSauvegardesScreen import ManageSauvegardesScreen
from UI.TUI.textual_app.screens.ManageTypesObjetScreen import ManageTypesObjetScreen
from UI.TUI.textual_app.screens.manage_emprunts_screen import ManageEmpruntsScreen
from UI.TUI.textual_app.screens.manage_formules_screen import ManageFormulesScreen
from UI.TUI.textual_app.screens.manage_membres_screen import ManageMembresScreen
from UI.TUI.textual_app.screens.manage_reservations_screen import ManageReservationsScreen
from UI.TUI.textual_app.screens.manage_users_screen import ManageUsersScreen
from UI.TUI.textual_app.screens.statistiques_screen import StatistiquesScreen


@dataclass(frozen=True)
class MenuModule:
    id: str
    title: str
    shortcut: str
    description: str
    category: str
    service_attrs: tuple[str, ...]
    screen_factory: Callable[[], Screen[Any]]
    admin_only: bool = False
    variant: str = "primary"

    @property
    def label(self) -> str:
        """Texte du bouton : le raccourci est ajouté automatiquement."""
        return f"{self.title} ({self.shortcut.upper()})"


MODULES: tuple[MenuModule, ...] = (
    # --- Domaine : Prêts & Réservations ---
    MenuModule(
        id="btn-manage-emprunts",
        title="Emprunts",
        shortcut="e",
        description="Prêts actifs, retours, cautions restituées et prolongations",
        category="Prêts & Réservations",
        service_attrs=("emprunt_service",),
        screen_factory=ManageEmpruntsScreen,
    ),
    MenuModule(
        id="btn-manage-reservations",
        title="Réservations",
        shortcut="r",
        description="Permanences, retraits, expirations et annulations",
        category="Prêts & Réservations",
        service_attrs=("reservation_service",),
        screen_factory=ManageReservationsScreen,
    ),
    # --- Domaine : Membres & Abonnements ---
    MenuModule(
        id="btn-manage-membres",
        title="Membres",
        shortcut="m",
        description="Inscrire, rechercher et gérer les adhérents et abonnements",
        category="Adhérents & Abonnements",
        service_attrs=("membre_service",),
        screen_factory=ManageMembresScreen,
    ),
    MenuModule(
        id="btn-manage-formules",
        title="Formules",
        shortcut="f",
        description="Tarifs, quotas d'emprunts et offres",
        category="Adhérents & Abonnements",
        service_attrs=("formule_service",),
        screen_factory=ManageFormulesScreen,
        admin_only=True,
    ),
    # --- Domaine : Catalogue & Objets ---
    MenuModule(
        id="btn-manage-categories-valeur",
        title="Catégories valeur",
        shortcut="c",
        description="Cautions, niveaux de valeur et descriptions",
        category="Catalogue & Objets",
        service_attrs=("categorie_valeur_service",),
        screen_factory=ManageCategoriesValeurScreen,
        admin_only=True,
    ),
    MenuModule(
        id="btn-manage-types-objet",
        title="Types d'objets",
        shortcut="t",
        description="Familles d'objets, durées d'emprunt et catégories",
        category="Catalogue & Objets",
        service_attrs=("type_objet_service",),
        screen_factory=ManageTypesObjetScreen,
        admin_only=True,
    ),
    MenuModule(
        id="btn-manage-objets",
        title="Objets",
        shortcut="o",
        description="Inventaire, états, disponibilité et fiches objets",
        category="Catalogue & Objets",
        service_attrs=("objet_service",),
        screen_factory=ManageObjetsScreen,
    ),
    # --- Domaine : Administration ---
    MenuModule(
        id="btn-manage-users",
        title="Utilisateurs",
        shortcut="u",
        description="Comptes bénévoles, administrateurs et rôles",
        category="Administration",
        service_attrs=("user_service", "auth_service"),
        screen_factory=ManageUsersScreen,
        admin_only=True,
    ),
    MenuModule(
        id="btn-manage-sauvegardes",
        title="Sauvegardes",
        shortcut="s",
        description="Archives JSON, vérification d'intégrité et restauration",
        category="Administration",
        service_attrs=(
            "sauvegarde_service",
            "backup_service",
            "sauvegardes_service",
            "export_service",
        ),
        screen_factory=ManageSauvegardesScreen,
        admin_only=True,
        variant="warning",
    ),
    MenuModule(
        id="btn-manage-statistiques",
        title="Statistiques",
        shortcut="g",
        description="Indicateurs consolidés, retards, cautions et top objets",
        category="Administration",
        service_attrs=(
            "statistiques_service",
            "emprunt_service",
            "reservation_service",
            "objet_service",
            "membre_service",
        ),
        screen_factory=StatistiquesScreen,
        admin_only=True,
        variant="default",
        ),
)


class ConfirmLogoutScreen(ModalScreen[bool]):
    """Fenêtre de confirmation avant la déconnexion."""

    BINDINGS = [("escape", "cancel", "Annuler")]

    DEFAULT_CSS = """
    ConfirmLogoutScreen {
        align: center middle;
    }
    ConfirmLogoutScreen #confirm-box {
        width: 50;
        height: auto;
        padding: 1 2;
        border: round $error;
        background: $surface;
    }
    ConfirmLogoutScreen Horizontal {
        height: auto;
        margin-top: 1;
        align: right middle;
    }
    ConfirmLogoutScreen Button {
        margin-left: 2;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-box"):
            yield Label("Voulez-vous vraiment vous déconnecter ?")
            with Horizontal():
                yield Button("Annuler", id="btn-cancel")
                yield Button("Se déconnecter", id="btn-confirm", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "btn-confirm")

    def action_cancel(self) -> None:
        self.dismiss(False)


class MainMenuScreen(Screen[None]):
    """Menu principal modulaire après authentification."""

    MODULES = MODULES

    BINDINGS = [
        *(
            Binding(m.shortcut, f"open_module('{m.id}')", m.title)
            for m in MODULES
        ),
        Binding("l", "logout", "Déconnexion"),
    ]

    DEFAULT_CSS = """
    MainMenuScreen .menu-panel {
        width: 100%;
        height: 1fr;
        padding: 1 2;
    }
    MainMenuScreen .menu-header {
        height: auto;
        margin-bottom: 1;
    }
    MainMenuScreen .session-card {
        border: round $primary;
        padding: 0 2;
        margin-bottom: 1;
        height: auto;
        background: $surface;
    }
    MainMenuScreen .modules-scroll {
        width: 100%;
        height: 1fr;
    }
    MainMenuScreen .category-header {
        margin-top: 1;
        margin-bottom: 0;
        color: $accent;
        text-style: bold;
    }
    MainMenuScreen .modules-grid {
        grid-size: 2;
        grid-gutter: 1 2;
        height: auto;
        margin-bottom: 1;
    }
    MainMenuScreen .module-card {
        border: round $panel-lighten-2;
        padding: 1 1;
        height: auto;
        min-height: 7;
        background: $surface;
    }
    MainMenuScreen .module-card:focus-within {
        border: round $accent;
    }
    MainMenuScreen .module-card Button {
        width: 100%;
        height: auto;
        min-height: 3;
        padding: 0 1;
        text-align: center;
    }
    MainMenuScreen .module-desc {
        color: $text-muted;
        margin-top: 1;
    }
    MainMenuScreen .module-badge {
        color: $warning;
        text-style: italic;
    }
    MainMenuScreen .footer-actions {
        height: auto;
        align: right middle;
        margin-top: 1;
        padding-top: 1;
        border-top: solid $panel-lighten-2;
    }
    MainMenuScreen .feedback {
        margin-left: 2;
        width: 1fr;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="menu-panel"):
            with Vertical(classes="menu-header"):
                yield Label("Menu Principal — Bibliothèque d'Objets", classes="title")
                yield Static(
                    "Sélectionnez un module ou utilisez son raccourci clavier.",
                    classes="subtitle",
                )

            yield Static("", id="session-info", classes="session-card", markup=False)

            is_admin = self._is_admin()
            visible_modules = [m for m in self.MODULES if not m.admin_only or is_admin]

            categories: list[str] = []
            for mod in visible_modules:
                if mod.category not in categories:
                    categories.append(mod.category)

            with VerticalScroll(classes="modules-scroll"):
                for category in categories:
                    cat_modules = [m for m in visible_modules if m.category == category]
                    yield Label(
                        f"{category} ({len(cat_modules)})",
                        classes="category-header",
                    )
                    with Grid(classes="modules-grid"):
                        for mod in cat_modules:
                            service_ok = self._has_service(mod)
                            with Vertical(classes="module-card"):
                                yield Button(
                                    mod.label,
                                    id=mod.id,
                                    variant=mod.variant,  # type: ignore[arg-type]
                                    disabled=not service_ok,
                                )
                                yield Static(mod.description, classes="module-desc")
                                if not service_ok:
                                    yield Static(
                                        "Service non initialisé",
                                        classes="module-badge",
                                    )

            with Horizontal(classes="footer-actions"):
                yield Static("", id="main-feedback", classes="feedback")
                yield Button(
                    "Se déconnecter (L)",
                    id="btn-logout",
                    variant="error",
                )
        yield Footer()

    def on_mount(self) -> None:
        self._apply_grid_columns(self.size.width)
        self._refresh_session_card()

    def on_resize(self, event: Resize) -> None:
        self._apply_grid_columns(event.size.width)

    def _apply_grid_columns(self, width: int) -> None:
        if width < 90:
            cols = 1
        elif width >= 180:
            cols = 3
        else:
            cols = 2
        for grid in self.query(".modules-grid"):
            grid.styles.grid_size_columns = cols

    def on_screen_resume(self) -> None:
        self._refresh_session_card()
        self.query_one("#main-feedback", Static).update("")
        self.refresh_bindings()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Masque dans le pied de page les modules réservés aux administrateurs."""
        if action == "open_module" and parameters:
            mod = self._find_module(str(parameters[0]))
            if mod is not None and mod.admin_only and not self._is_admin():
                return False
        return True

    def _find_module(self, module_id: str) -> MenuModule | None:
        return next((m for m in self.MODULES if m.id == module_id), None)

    def _session_dict(self) -> dict[str, Any]:
        session = getattr(self.app, "current_session", None)
        return session if isinstance(session, dict) else {}

    def _is_admin(self) -> bool:
        user = self._session_dict().get("user") or {}
        if not isinstance(user, dict):
            return False
        return str(user.get("role", "")).strip().lower() == "administrateur"

    def _has_service(self, mod: MenuModule) -> bool:
        return any(getattr(self.app, attr, None) is not None for attr in mod.service_attrs)

    def _refresh_session_card(self) -> None:
        session = self._session_dict()
        user = session.get("user") if isinstance(session.get("user"), dict) else {}
        nom_complet = (
            f"{user.get('prenom', '')} {user.get('nom', '')}".strip()
            or user.get("email", "Utilisateur")
        )
        email = user.get("email", "—")
        matricule = user.get("matricule") or "—"
        role = user.get("role", "—")
        statut = user.get("statut", "—")
        # L'identifiant complet permettrait d'usurper la session : on le tronque.
        session_id = str(session.get("session_id") or "—")
        if len(session_id) > 8:
            session_id = f"{session_id[:8]}…"

        self.query_one("#session-info", Static).update(
            f"Utilisateur : {nom_complet} ({email}) | Matricule : {matricule} | "
            f"Rôle : {role} | Statut : {statut} | Session : {session_id}"
        )

    def _open_module(self, mod: MenuModule) -> None:
        if mod.admin_only and not self._is_admin():
            self.query_one("#main-feedback", Static).update(
                "Accès réservé aux administrateurs."
            )
            return
        if not self._has_service(mod):
            self.query_one("#main-feedback", Static).update(
                f"Service requis non initialisé pour {mod.label}."
            )
            return
        self.query_one("#main-feedback", Static).update("")
        self.app.push_screen(mod.screen_factory())

    def action_open_module(self, module_id: str) -> None:
        mod = self._find_module(module_id)
        if mod is not None:
            self._open_module(mod)

    def action_logout(self) -> None:
        self.app.push_screen(ConfirmLogoutScreen(), self._on_logout_confirmed)

    def _on_logout_confirmed(self, confirmed: bool | None) -> None:
        if not confirmed:
            return
        session_id = self._session_dict().get("session_id")
        auth_service = getattr(self.app, "auth_service", None)
        try:
            if session_id and hasattr(auth_service, "logout"):
                auth_service.logout(session_id)
        finally:
            # La session locale est fermée même si le service échoue.
            self.app.current_session = None
            self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "btn-logout":
            self.action_logout()
        else:
            self.action_open_module(btn_id)