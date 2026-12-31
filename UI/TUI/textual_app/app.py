from textual.app import App

from Services.facture_emprunt_service import FactureEmpruntService
from Services.notification_service import NotificationService
from Services.statistiques_service import StatistiquesService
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
            /* === Mise en page globale === */
            Screen {
                align: center middle;
                width: 100%;
                height: 100%;
            }

            ModalScreen {
                align: center middle;
                background: rgba(0, 0, 0, 0.55);
            }

            .title {
                text-style: bold;
            }

            .subtitle {
                color: $text-muted;
                margin-bottom: 1;
            }

            .section-title {
                margin-top: 1;
                text-style: bold;
                color: $accent;
            }

            .field-label {
                margin-top: 1;
                text-style: bold;
            }

            .feedback,
            .screen-feedback {
                height: auto;
                padding: 0 1;
            }

            /* === Authentification (inchangé) === */
            .auth-panel {
                width: 72;
                max-width: 92%;
                height: auto;
                align: center middle;
                padding: 2 3;
                border: round $accent;
            }

            /* === Menu principal (encadré, non plein écran) === */
            MainMenuScreen {
                align: center middle;
            }

            MainMenuScreen .menu-panel,
            .menu-panel {
                width: 88;
                max-width: 94%;
                height: 90%;
                align: center middle;
                padding: 2 3;
                border: round $accent;
            }

            /* === Conteneurs de modules (plein écran) === */
            .manage-panel,
            .module-panel {
                width: 100%;
                max-width: 100%;
                height: 1fr;
                padding: 1 2;
                border: round $accent;
            }

            .session-card {
                padding: 1 2;
                margin: 1 0;
                border: solid $primary-lighten-2;
                background: $surface;
            }

            /* === Statistiques (KPI, bénévole MVP, scroll) === */
            .highlight-box {
                height: auto;
                padding: 0 2;
                margin-bottom: 1;
                border: round $accent;
                background: $surface;
                text-style: bold;
            }

            .kpi-row {
                height: auto;
                margin-bottom: 1;
            }

            .kpi-card {
                width: 1fr;
                height: auto;
                margin-right: 1;
                padding: 0 1;
                border: solid $primary-lighten-2;
                background: $surface;
            }

            .stats-scroll {
                height: 1fr;
            }

            /* === Barres d'outils, tableaux & détails === */
            .toolbar-row,
            .screen-toolbar,
            .screen-header {
                height: auto;
                margin-bottom: 1;
            }

            .search-input,
            .screen-toolbar Input {
                width: 2fr;
                margin-right: 1;
            }

            .filter-select {
                width: 1fr;
                margin-right: 1;
            }

            .matricule-input {
                width: 32;
                margin-right: 1;
            }

            .manage-table,
            DataTable {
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

            /* === Lignes d'actions & boutons === */
            .button-row,
            .action-row,
            .screen-actions {
                height: auto;
                margin-top: 1;
            }

            .button-row Button,
            .action-row Button,
            .screen-actions Button {
                margin-right: 1;
                color: #ffffff;
                text-style: bold;
            }

            .action-row Button:focus,
            .screen-actions Button:focus,
            .button-row Button:focus {
                text-style: bold underline;
            }

            .action-row Button:disabled,
            .screen-actions Button:disabled,
            .button-row Button:disabled {
                opacity: 60%;
            }

            /* === Modales === */
            UserActionModal,
            MembreActionModal,
            FormuleActionModal,
            AbonnementActionModal,
            ConfirmLogoutScreen,
            _CreerSauvegardeModal,
            _ConfirmerReexecutionModal,
            _ConfirmerRestaurationModal,
            _FacturePreviewModal {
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

            /* === Palette commune des boutons d'action (tous modules) === */
            Screen #btn-create,
            Screen .btn-create {
                background: #1b7f4b !important;
                border: tall #2ea063 !important;
            }
            Screen #btn-create:hover,
            Screen .btn-create:hover {
                background: #23995b !important;
            }

            Screen #btn-print-invoice,
            Screen #btn-export {
                background: #0f766e !important;
                border: tall #14b8a6 !important;
            }
            Screen #btn-print-invoice:hover,
            Screen #btn-export:hover {
                background: #0d9488 !important;
            }

            Screen #btn-rerun,
            Screen .btn-rerun {
                background: #1f5fa8 !important;
                border: tall #3b82f6 !important;
            }
            Screen #btn-rerun:hover,
            Screen .btn-rerun:hover {
                background: #2563eb !important;
            }

            Screen #btn-restore,
            Screen #btn-delete,
            Screen .btn-restore,
            Screen .btn-danger {
                background: #a61b29 !important;
                border: tall #ef4444 !important;
            }
            Screen #btn-restore:hover,
            Screen #btn-delete:hover,
            Screen .btn-restore:hover,
            Screen .btn-danger:hover {
                background: #dc2626 !important;
            }

            Screen #btn-inspect,
            Screen .btn-inspect {
                background: #6d28d9 !important;
                border: tall #8b5cf6 !important;
            }
            Screen #btn-inspect:hover,
            Screen .btn-inspect:hover {
                background: #7c3aed !important;
            }

            Screen #btn-refresh,
            Screen .btn-refresh {
                background: #334155 !important;
                border: tall #64748b !important;
            }
            Screen #btn-refresh:hover,
            Screen .btn-refresh:hover {
                background: #475569 !important;
            }

            Screen #btn-back,
            Screen .btn-back {
                background: #475569 !important;
                border: tall #94a3b8 !important;
            }
            Screen #btn-back:hover,
            Screen .btn-back:hover {
                background: #64748b !important;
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
        facture_service: FactureEmpruntService,
        statistiques_service: StatistiquesService | None = None,
        notification_service: NotificationService | None = None,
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
        self.facture_service = facture_service
        self.statistiques_service = statistiques_service
        self.notification_service = notification_service
        self.current_session: dict | None = None

    def on_mount(self) -> None:
        self.push_screen(LoginScreen())