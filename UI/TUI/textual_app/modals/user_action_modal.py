from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from Enums.RoleUser import RoleUser
from Exceptions.application_exceptions import ApplicationException


class UserActionModal(ModalScreen[str | None]):
    """Modale unifiée : création, modification utilisateur, changement et reset mot de passe."""

    def __init__(
        self, action: str, target_user: dict[str, Any] | None = None
    ) -> None:
        super().__init__()
        self.action = action
        self.target_user = target_user

    def _get_target_field(self, field: str, default: str = "") -> str:
        if isinstance(self.target_user, dict):
            value = self.target_user.get(field)
        else:
            value = getattr(self.target_user, field, None) if self.target_user else None
        return str(value) if value is not None else default

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-panel"):
            if self.action == "create":
                yield Label("Créer un utilisateur", classes="modal-title")
                yield Input(placeholder="Nom", id="f-nom")
                yield Input(placeholder="Prénom", id="f-prenom")
                yield Input(placeholder="Date de naissance (YYYY-MM-DD)", id="f-dob")
                yield Input(placeholder="E-mail", id="f-email")
                yield Input(placeholder="Téléphone", id="f-tel")
                yield Input(placeholder="Mot de passe", password=True, id="f-pass")
                yield Input(
                    placeholder="Image / avatar (optionnel)",
                    value="avatars/default.png",
                    id="f-image",
                )
                yield Select(
                    options=[
                        ("Bénévole", RoleUser.BENEVOLE.name),
                        ("Administrateur", RoleUser.ADMINISTRATEUR.name),
                    ],
                    value=RoleUser.BENEVOLE.name,
                    allow_blank=False,
                    id="f-role",
                )

            elif self.action == "profile":
                prenom = self._get_target_field("prenom")
                nom = self._get_target_field("nom")
                full_name = f"{prenom} {nom}".strip() or "—"
                matricule = self._get_target_field("matricule", "—") or "—"
                yield Label("Modifier téléphone et image", classes="modal-title")
                yield Static(
                    f"Utilisateur sélectionné : {full_name} ({matricule})",
                    classes="modal-subtitle",
                )
                yield Input(
                    value=self._get_target_field("telephone"),
                    placeholder="Téléphone",
                    id="f-tel",
                )
                yield Input(
                    value=self._get_target_field("image"),
                    placeholder="Image / avatar",
                    id="f-image",
                )

            elif self.action == "password":
                yield Label("Changer mon mot de passe", classes="modal-title")
                yield Input(
                    placeholder="Mot de passe actuel",
                    password=True,
                    id="f-old",
                )
                yield Input(
                    placeholder="Nouveau mot de passe",
                    password=True,
                    id="f-new",
                )
                yield Input(
                    placeholder="Confirmer le nouveau mot de passe",
                    password=True,
                    id="f-confirm",
                )

            elif self.action == "reset":
                prenom = self._get_target_field("prenom")
                nom = self._get_target_field("nom")
                full_name = f"{prenom} {nom}".strip() or "—"
                matricule = self._get_target_field("matricule", "—") or "—"
                yield Label("Réinitialiser le mot de passe (Admin)", classes="modal-title")
                yield Static(
                    f"Utilisateur sélectionné : {full_name} ({matricule})",
                    classes="modal-subtitle",
                )
                yield Input(
                    placeholder="Nouveau mot de passe",
                    password=True,
                    id="f-temp",
                )

            else:
                yield Label(f"Action : {self.action}", classes="modal-title")

            yield Static("", id="modal-feedback", classes="feedback")

            with Horizontal(classes="modal-actions"):
                yield Button("Valider", id="btn-submit", variant="primary")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            self._submit()

    def _submit(self) -> None:
        feedback = self.query_one("#modal-feedback", Static)
        session = getattr(self.app, "current_session", None) or {}
        session_id = session.get("session_id")

        try:
            if self.action == "create":
                role_value = self.query_one("#f-role", Select).value
                role = RoleUser[str(role_value)]
                self.app.user_service.create_user(  # type: ignore[attr-defined]
                    nom=self.query_one("#f-nom", Input).value.strip(),
                    prenom=self.query_one("#f-prenom", Input).value.strip(),
                    date_naissance=self.query_one("#f-dob", Input).value.strip(),
                    email=self.query_one("#f-email", Input).value.strip(),
                    telephone=self.query_one("#f-tel", Input).value.strip(),
                    password=self.query_one("#f-pass", Input).value,
                    role=role,
                    image=self.query_one("#f-image", Input).value.strip() or None,
                    session_id=session_id,
                    auth_service=self.app.auth_service,  # type: ignore[attr-defined]
                )
                self.dismiss("Succès : utilisateur créé.")


            elif self.action == "profile":
                target_id = self._get_target_field("id_user").strip()
                if not target_id:
                    feedback.update("Erreur : aucun utilisateur sélectionné dans la liste.")
                    return
                self.app.user_service.update_user_profile(  # type: ignore[attr-defined]
                    id_user=target_id,
                    telephone=self.query_one("#f-tel", Input).value.strip(),
                    image=self.query_one("#f-image", Input).value.strip(),
                    session_id=session_id,
                    auth_service=self.app.auth_service,  # type: ignore[attr-defined]
                )
                self.dismiss("Succès : téléphone et image mis à jour.")

            elif self.action == "password":
                old_pw = self.query_one("#f-old", Input).value
                new_pw = self.query_one("#f-new", Input).value
                confirm_pw = self.query_one("#f-confirm", Input).value
                self.app.password_service.change_password(  # type: ignore[attr-defined]
                    session_id=session_id,
                    current_password=old_pw,
                    new_password=new_pw,
                    confirm_password=confirm_pw,
                )
                self.dismiss("Succès : mot de passe modifié.")

            elif self.action == "reset":
                target_id = self._get_target_field("id_user").strip()
                if not target_id:
                    feedback.update("Erreur : aucun utilisateur sélectionné dans la liste.")
                    return

                temp_pw = self.query_one("#f-temp", Input).value
                self.app.password_service.admin_reset_password(  # type: ignore[attr-defined]
                    session_id=session_id,
                    target_user_id=target_id,
                    new_password=temp_pw,
                )
                self.dismiss("Succès : mot de passe réinitialisé.")

        except ApplicationException as exc:
            feedback.update(f"Erreur : {exc}")