from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal
from textual.screen import ModalScreen
from textual.widgets import Button,Input, Label, Select, Static



def _get_current_session_id(app: Any) -> str:
    session = getattr(app, "current_session", None)
    if isinstance(session, dict):
        return str(session.get("session_id", "")).strip()
    if isinstance(session, str):
        return session.strip()
    return ""

class MembreActionModal(ModalScreen[str | None]):
    """Modale centrée pour créer un membre (avec son abonnement initial) ou le modifier."""

    def __init__(
        self,
        action: str = "create",
        target_membre: dict[str, Any] | None = None,
        formules: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__()
        self.action = action
        self.target_membre = target_membre or {}
        self._formules = formules or []

    def _formule_options(self) -> list[tuple[str, str]]:
        options: list[tuple[str, str]] = []
        for f in self._formules:
            fid = str(f.get("id_type_abonnement", "")).strip()
            titre = str(f.get("titre", fid)).strip()
            prix = f.get("prix_abonnement", "")
            quota = f.get("nbr_emprunts_possible", "")
            if fid:
                options.append((f"{titre} ({fid}) — {prix}€ / {quota} emprunts", fid))
        return options

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        formule_opts = self._formule_options()
        default_formule = formule_opts[0][1] if formule_opts else Select.BLANK

        title = "Modifier un membre" if is_edit else "Créer un membre + abonnement"
        subtitle = (
            f"Membre sélectionné : {self.target_membre.get('prenom', '')} "
            f"{self.target_membre.get('nom', '')} ({self.target_membre.get('id_membre', '')})"
            if is_edit
            else "IDs générés auto — bénévole lié à la session active — validité 1 an"
        )

        with Container(classes="modal-panel"):
            yield Static(title, classes="modal-title")
            yield Static(subtitle, classes="modal-subtitle")

            yield Label("Nom")
            yield Input(
                value=str(self.target_membre.get("nom", "")),
                placeholder="Nom",
                id="m-nom",
            )

            yield Label("Prénom")
            yield Input(
                value=str(self.target_membre.get("prenom", "")),
                placeholder="Prénom",
                id="m-prenom",
            )

            yield Label("Téléphone")
            yield Input(
                value=str(self.target_membre.get("tel", "") or self.target_membre.get("telephone", "") or ""),
                placeholder="Ex. 0470123456",
                id="m-tel",
            )

            yield Label("Adresse")
            yield Input(
                value=str(self.target_membre.get("adresse", "")),
                placeholder="Rue, numéro, code postal, ville",
                id="m-adresse",
            )

            yield Label("E-mail")
            yield Input(
                value=str(self.target_membre.get("email", "")),
                placeholder="membre@exemple.be",
                id="m-email",
            )

            yield Label("Image / Avatar (optionnel)")
            yield Input(
                value=str(self.target_membre.get("image", "") or ""),
                placeholder="Ex. avatars/membre1.png",
                id="m-image",
            )

            if not is_edit:
                yield Label("Formule d'abonnement initiale (1 an)")
                yield Select(
                    options=formule_opts if formule_opts else [("Aucune formule disponible", "")],
                    value=default_formule if formule_opts else "",
                    id="m-formule",
                )

            yield Static("", id="modal-feedback", classes="modal-feedback")

            with Horizontal(classes="modal-actions"):
                yield Button("Valider", variant="primary", id="btn-submit")
                yield Button("Annuler", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-cancel":
            self.dismiss(None)
            return
        if event.button.id == "btn-submit":
            self._submit()

    def _submit(self) -> None:
        feedback = self.query_one("#modal-feedback", Static)
        try:
            nom = self.query_one("#m-nom", Input).value.strip()
            prenom = self.query_one("#m-prenom", Input).value.strip()
            tel = self.query_one("#m-tel", Input).value.strip()
            adresse = self.query_one("#m-adresse", Input).value.strip()
            email = self.query_one("#m-email", Input).value.strip()
            image = self.query_one("#m-image", Input).value.strip() or None

            if self.action == "edit":
                id_membre = str(self.target_membre.get("id_membre", ""))
                self.app.membre_service.update_membre(  # type: ignore[attr-defined]
                    id_membre=id_membre,
                    nom=nom,
                    prenom=prenom,
                    tel=tel,
                    adresse=adresse,
                    email=email,
                    image=image,
                )
                self.dismiss("Succès : membre modifié.")
            else:
                formule_val = self.query_one("#m-formule", Select).value
                id_formule_abonnement = str(formule_val or "").strip()
                session_id = _get_current_session_id(self.app)
                self.app.membre_service.create_membre_with_abonnement(  # type: ignore[attr-defined]
                    session_id=session_id,
                    nom=nom,
                    prenom=prenom,
                    id_formule_abonnement=id_formule_abonnement,
                    telephone=tel,
                    adresse=adresse,
                    email=email,
                    image=image,
                )
                self.dismiss("Succès : membre et abonnement créés.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")