from textual.app import App


from UI.TUI.textual_app.screens.login_screen import LoginScreen

from typing import TYPE_CHECKING

from textual.app import App

if TYPE_CHECKING:
    from Services.abonnement_service import AbonnementService
    from Services.auth_service import AuthService
    from Services.formule_abonnement_service import FormuleAbonnementService
    from Services.membre_service import MembreService
    from Services.password_service import PasswordService
    from Services.user_service import UserService
    from Services.ObjetService import ObjetService
    from Services.categorie_valeur_service import CategorieValeurService
    from Services.reservation_service import ReservationService
    from Services.sauvegarde_service import SauvegardeService
    from Services.type_objet_service import TypeObjetService
    from Services.emprunt_service import EmpruntService


class BibliothequeTextualApp(App):
    """Application TUI Textual complète pour la gestion de la bibliothèque d'objets."""

    CSS = """
    Screen {
        align: center middle;
    }

    .manage-panel {
        width: 96%;
        height: 92%;
        padding: 1 2;
        border: round $accent;
    }
    .toolbar-row {
        height: auto;
        margin-bottom: 1;
    }
    .search-input {
        width: 2fr;
        margin-right: 1;
    }
    .filter-select {
        width: 1fr;
        margin-right: 1;
    }
    .manage-table {
        height: 1fr;
        min-height: 10;
        margin: 1 0;
    }
    .detail-box {
        height: auto;
        max-height: 7;
        padding: 0 1;
        margin-bottom: 1;
        border: solid $primary-lighten-2;
    }
    .action-row {
        height: auto;
        margin-top: 1;
    }
    .matricule-input {
        width: 32;
        margin-right: 1;
    }

    .auth-panel {
        width: 72;
        max-width: 92%;
        height: auto;
        align: center middle;
        padding: 2 3;
        border: round $accent;
    }
    .menu-panel {
        width: 88;
        max-width: 94%;
        height: auto;
        align: center middle;
        padding: 2 3;
        border: round $accent;
    }
    .subtitle {
        color: $text-muted;
        margin-bottom: 1;
    }
    .field-label {
        margin-top: 1;
        text-style: bold;
    }
    .session-card {
        padding: 1 2;
        margin: 1 0;
        border: solid $primary-lighten-2;
    }
    .button-row {
        height: auto;
        margin-top: 1;
    }

    /* Centrage uniforme de toutes les modales */
    UserActionModal,
    MembreActionModal,
    FormuleActionModal,
    AbonnementActionModal {
        align: center middle;
        background: rgba(0, 0, 0, 0.55);
    }

    .modal-panel {
        width: 72;
        max-width: 92%;
        height: auto;
        max-height: 88%;
        padding: 1 2;
        border: round $primary;
        background: $surface;
    }

    .modal-title {
        width: 100%;
        text-align: center;
        text-style: bold;
        margin-bottom: 1;
    }

    .modal-subtitle {
        width: 100%;
        text-align: center;
        color: $text-muted;
        margin-bottom: 1;
    }

    .modal-panel Input,
    .modal-panel Select {
        margin-bottom: 1;
    }

    .modal-feedback {
        width: 100%;
        min-height: 1;
        margin-top: 1;
        text-align: center;
    }

    .modal-actions {
        width: 100%;
        height: auto;
        align: center middle;
        margin-top: 1;
    }

    .modal-actions Button {
        margin: 0 1;
    }

    .screen-header {
        height: auto;
        padding: 1 2;
    }

    .screen-toolbar {
        height: auto;
        padding: 0 2 1 2;
    }

    .screen-toolbar Input {
        width: 1fr;
        margin-right: 1;
    }

    .screen-actions {
        height: auto;
        padding: 0 2 1 2;
    }

    .screen-actions Button {
        margin-right: 1;
    }

    .screen-feedback {
        height: auto;
        padding: 0 2 1 2;
    }
    """

    def __init__(
        self,
        user_service: UserService,
        auth_service: AuthService,
        password_service: PasswordService,
        membre_service: MembreService,
        formule_service: FormuleAbonnementService,
        abonnement_service: AbonnementService,
        type_objet_service: TypeObjetService,
        objet_service: ObjetService,
        emprunt_service: EmpruntService,
        reservation_service: ReservationService,
        sauvegarde_service: SauvegardeService,
        categorie_valeur_service: CategorieValeurService,

    ) -> None:
        super().__init__()
        self.user_service = user_service
        self.auth_service = auth_service
        self.password_service = password_service
        self.membre_service = membre_service
        self.formule_service = formule_service
        self.abonnement_service = abonnement_service
        self.categorie_valeur_service = categorie_valeur_service
        self.type_objet_service = type_objet_service
        self.objet_service = objet_service
        self.reservation_service = reservation_service
        self.sauvegarde_service = sauvegarde_service
        self.emprunt_service = emprunt_service
        self.current_session: dict | None = None

    def on_mount(self) -> None:
        self.push_screen(LoginScreen())