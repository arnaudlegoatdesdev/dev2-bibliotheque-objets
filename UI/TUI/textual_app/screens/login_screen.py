from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Label, Static

from Exceptions.application_exceptions import ApplicationException
from UI.TUI.textual_app.screens.main_menu_screen import MainMenuScreen


class LoginScreen(Screen):
    """Écran de connexion obligatoire avant l'accès au menu principal."""

    BINDINGS = [
        ("ctrl+q", "app.exit", "Quitter"),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(classes="auth-panel"):
            yield Label("Connexion — Bibliothèque d'Objets", classes="title")
            yield Static(
                "Authentifiez-vous pour accéder à la gestion de la bibliothèque.",
                classes="subtitle",
            )

            yield Label("Adresse e-mail", classes="field-label")
            yield Input(
                placeholder="ex. admin@gmail.com",
                id="login-email",
            )

            yield Label("Mot de passe", classes="field-label")
            yield Input(
                placeholder="Mot de passe",
                password=True,
                id="login-password",
            )

            with Horizontal(classes="button-row"):
                yield Button("Se connecter", id="btn-login", variant="primary")
                yield Button("Quitter", id="btn-quit", variant="error")

            yield Static("", id="login-feedback", classes="feedback")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#login-email", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-quit":
            self.app.exit()
            return

        if event.button.id == "btn-login":
            self._submit_login()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "login-email":
            self.query_one("#login-password", Input).focus()
        elif event.input.id == "login-password":
            self._submit_login()

    def _submit_login(self) -> None:
        email_input = self.query_one("#login-email", Input)
        password_input = self.query_one("#login-password", Input)
        feedback = self.query_one("#login-feedback", Static)

        email = email_input.value.strip()
        password = password_input.value

        try:
            session = self.app.auth_service.login(email, password)
            self.app.current_session = session
            password_input.value = ""
            feedback.update("")
            self.app.push_screen(MainMenuScreen())
        except ApplicationException as exc:
            password_input.value = ""
            feedback.update(f"Erreur de connexion : {exc}")