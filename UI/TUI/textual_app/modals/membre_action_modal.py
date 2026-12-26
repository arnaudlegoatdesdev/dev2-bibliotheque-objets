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


def _read_field(item: Any, *keys: str) -> str:
    if item is None:
        return ""
    target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
    for key in keys:
        val = target.get(key) if isinstance(target, dict) else getattr(target, key, None)
        if val is not None:
            if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                val = val.value
            if hasattr(val, "isoformat"):
                return val.isoformat()[:10]
            text = str(val).strip()
            if text:
                return text
    return ""


class Membreactionmodal(ModalScreen[str | None]):
    """Modale interne pour créer un membre (avec abonnement initial) ou le modifier."""

    def __init__(
        self,
        action: str = "create",
        target_membre: Any | None = None,
        formules: list[Any] | None = None,
    ) -> None:
        super().__init__()
        self.action = action
        self.target_membre = target_membre
        self._formules = formules or []

    def _formule_options(self) -> list[tuple[str, str]]:
        options: list[tuple[str, str]] = []
        for f in self._formules:
            fid = _read_field(f, "id_type_abonnement", "id_formule_abonnement")
            titre = _read_field(f, "titre", "nom", "libelle") or fid
            prix = _read_field(f, "prix_abonnement", "prix")
            quota = _read_field(f, "nbr_emprunts_possible", "quota")
            if fid:
                suffix = f" — {prix}€ / {quota} emprunts" if (prix or quota) else ""
                options.append((f"{titre} ({fid}){suffix}", fid))
        return options

    def compose(self) -> ComposeResult:
        is_edit = self.action == "edit"
        formule_opts = self._formule_options()
        default_formule = formule_opts[0][1] if formule_opts else Select.BLANK

        nom_init = _read_field(self.target_membre, "nom")
        prenom_init = _read_field(self.target_membre, "prenom")
        id_init = _read_field(self.target_membre, "id_membre")
        tel_init = _read_field(self.target_membre, "tel", "telephone")
        adresse_init = _read_field(self.target_membre, "adresse")
        email_init = _read_field(self.target_membre, "email")
        image_init = _read_field(self.target_membre, "image")

        title = "Modifier un membre" if is_edit else "Créer un membre + abonnement"
        subtitle = (
            f"Membre sélectionné : {prenom_init} {nom_init} ({id_init})"
            if is_edit
            else "IDs générés auto — bénévole lié à la session active — validité 1 an"
        )

        with Container(classes="modal-panel"):
            yield Static(title, classes="modal-title")
            yield Static(subtitle, classes="modal-subtitle")

            yield Label("Nom")
            yield Input(value=nom_init, placeholder="Nom", id="m-nom")

            yield Label("Prénom")
            yield Input(value=prenom_init, placeholder="Prénom", id="m-prenom")

            yield Label("Téléphone")
            yield Input(value=tel_init, placeholder="Ex. 0470123456", id="m-tel")

            yield Label("Adresse")
            yield Input(
                value=adresse_init,
                placeholder="Rue, numéro, code postal, ville",
                id="m-adresse",
            )

            yield Label("E-mail")
            yield Input(value=email_init, placeholder="membre@exemple.be", id="m-email")

            yield Label("Image / Avatar (optionnel)")
            yield Input(
                value=image_init,
                placeholder="Ex. avatars/membre1.png",
                id="m-image",
            )

            if not is_edit:
                yield Label("Formule d'abonnement initiale (1 an)")
                yield Select(
                    options=formule_opts
                    if formule_opts
                    else [("Aucune formule disponible", "")],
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
                id_membre = _read_field(self.target_membre, "id_membre")
                if not id_membre:
                    feedback.update("Erreur : identifiant membre introuvable.")
                    return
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
                if not id_formule_abonnement:
                    feedback.update(
                        "Erreur : veuillez sélectionner une formule d'abonnement."
                    )
                    return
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