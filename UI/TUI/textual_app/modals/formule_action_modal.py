from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static


class FormuleActionModal(ModalScreen[str | None]):
    """Modale centrée pour créer ou modifier une formule d'abonnement."""

    def __init__(
        self,
        action: str = "create",
        target_formule: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        self.action = action
        self.target_formule = target_formule or {}

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        title = (
            "Modifier une formule d'abonnement"
            if is_edit
            else "Créer une formule d'abonnement"
        )
        subtitle = (
            f"Formule : {self.target_formule.get('titre', '')}"
            if is_edit
            else "ID généré automatiquement — rattachée à la session active"
        )

        with Container(classes="modal-panel"):
            yield Static(title, classes="modal-title")
            yield Static(subtitle, classes="modal-subtitle")

            yield Label("Titre de la formule")
            yield Input(
                value=str(self.target_formule.get("titre", "")),
                placeholder="Ex. Formule Standard",
                id="f-titre",
            )

            yield Label("Prix (€)")
            yield Input(
                value=str(self.target_formule.get("prix_abonnement", "")),
                placeholder="Ex. 15.0",
                id="f-prix",
            )

            yield Label("Nombre d'emprunts possibles")
            yield Input(
                value=str(self.target_formule.get("nbr_emprunts_possible", "")),
                placeholder="Ex. 3",
                id="f-nbr",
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
            titre = self.query_one("#f-titre", Input).value.strip()
            prix_raw = self.query_one("#f-prix", Input).value.strip().replace(",", ".")
            nbr_raw = self.query_one("#f-nbr", Input).value.strip()

            prix = float(prix_raw)
            nbr_emprunts = int(nbr_raw)

            if self.action == "edit":
                id_formule = self.target_formule.get("id_type_abonnement")
                self.app.formule_service.update_formule(  # type: ignore[attr-defined]
                    id_type_abonnement=id_formule,
                    titre=titre,
                    prix_abonnement=prix,
                    nbr_emprunts_possible=nbr_emprunts,
                )
                self.dismiss("Succès : formule d'abonnement modifiée.")
            else:
                session = getattr(self.app, "current_session", None) or {}
                session_id = str(session.get("session_id", "")).strip()
                self.app.formule_service.create_formule(  # type: ignore[attr-defined]
                    session_id=session_id,
                    titre=titre,
                    prix_abonnement=prix,
                    nbr_emprunts_possible=nbr_emprunts,
                )
                self.dismiss("Succès : formule d'abonnement créée.")
        except ValueError:
            feedback.update("Erreur : le prix doit être un nombre et le quota un entier.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")