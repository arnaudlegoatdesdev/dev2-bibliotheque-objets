from textual.app import App

from Services.auth_service import AuthService
from Services.password_service import PasswordService
from Services.user_service import UserService
from UI.TUI.textual_app.screens.login_screen import LoginScreen


class BibliothequeTextualApp(App):
    """Application TUI Textual complète pour la gestion de la bibliothèque d'objets."""

    CSS = """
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
    
    
    
    Screen {
        align: center middle;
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
    
    
    UserActionModal {
        align: center middle;
        background: rgba(0, 0, 0, 0.55);
    }

    UserActionModal > .modal-panel {
        width: 68;
        max-width: 90%;
        height: auto;
        max-height: 88%;
        padding: 1 2;
        border: round $primary;
        background: $surface;
    }

    UserActionModal .modal-title {
        width: 100%;
        text-align: center;
        text-style: bold;
        margin-bottom: 1;
    }

    UserActionModal .modal-subtitle {
        width: 100%;
        text-align: center;
        margin-bottom: 1;
    }

    UserActionModal Input,
    UserActionModal Select {
        margin-bottom: 1;
    }

    UserActionModal .modal-actions {
        width: 100%;
        height: auto;
        align: center middle;
        margin-top: 1;
    }

    UserActionModal .modal-actions Button {
        margin: 0 1;
    }
    """

    def __init__(
        self,
        user_service: UserService,
        auth_service: AuthService,
        password_service: PasswordService,
    ) -> None:
        super().__init__()
        self.user_service = user_service
        self.auth_service = auth_service
        self.password_service = password_service
        self.current_session: dict | None = None

    def on_mount(self) -> None:
        self.push_screen(LoginScreen())