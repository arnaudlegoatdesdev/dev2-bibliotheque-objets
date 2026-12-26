from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, Horizontal
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Select, Static
from Enums.StatutAbonnement import StatutAbonnement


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


def _statut_value(statut: Any) -> str:
    val = getattr(statut, "value", statut)
    return str(val).strip()

class Abonnementactionmodal(ModalScreen[str | None]):
    """Modale interne pour renouveler (+1 an) ou modifier le statut d'un abonnement."""

    def __init__(
        self,
        action: str = "renew",
        target_abonnement: Any | None = None,
        formules: list[Any] | None = None,
        membre_label: str = "",
    ) -> None:
        super().__init__()
        self.action = action
        self.target_abonnement = target_abonnement
        self.formules = formules or []
        self.membre_label = membre_label

    def _formule_label(self, formule: Any) -> str:
        titre = _read_field(formule, "titre", "nom", "libelle")
        prix = _read_field(formule, "prix_abonnement", "prix")
        if titre and prix:
            return f"{titre} ({prix} €)"
        return titre or _read_field(formule, "id_type_abonnement", "id_formule_abonnement")

    def compose(self) -> ComposeResult:
        actif = _statut_value(StatutAbonnement.ACTIF)
        expire = _statut_value(StatutAbonnement.EXPIRE)
        suspendu = _statut_value(StatutAbonnement.SUSPENDU)

        current_statut = (
            _read_field(self.target_abonnement, "status_abonnement", "statut") or actif
        )
        id_ab = _read_field(self.target_abonnement, "id_abonnement")
        id_membre = _read_field(self.target_abonnement, "id_membre")
        membre_txt = self.membre_label or id_membre

        title = (
            "Renouveler l'abonnement (+1 an)"
            if self.action == "renew"
            else "Modifier le statut de l'abonnement"
        )
        subtitle = f"Abonnement {id_ab} — Membre : {membre_txt}"

        current_formule_id = _read_field(
            self.target_abonnement, "id_type_abonnement", "id_formule_abonnement"
        )

        formule_options: list[tuple[str, str]] = []
        seen_ids: set[str] = set()
        for f in self.formules:
            fid = _read_field(f, "id_type_abonnement", "id_formule_abonnement")
            if fid and fid not in seen_ids:
                seen_ids.add(fid)
                formule_options.append((self._formule_label(f), fid))

        if current_formule_id and current_formule_id not in seen_ids:
            formule_options.insert(0, (current_formule_id, current_formule_id))

        default_formule = (
            current_formule_id
            if current_formule_id in {val for _, val in formule_options}
            else (formule_options[0][1] if formule_options else "NONE")
        )

        valid_statuts = {actif, expire, suspendu}
        selected_statut = current_statut if current_statut in valid_statuts else actif

        with Container(classes="modal-panel"):
            yield Static(title, classes="modal-title")
            yield Static(subtitle, classes="modal-subtitle")

            if self.action == "renew":
                yield Label("Formule d'abonnement")
                yield Select(
                    options=formule_options or [("Aucune formule disponible", "NONE")],
                    value=default_formule if formule_options else "NONE",
                    id="a-formule-select",
                )
            else:
                yield Label("Nouveau statut")
                yield Select(
                    options=[
                        (actif, actif),
                        (expire, expire),
                        (suspendu, suspendu),
                    ],
                    value=selected_statut,
                    id="a-statut",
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
            session_id = _get_current_session_id(self.app)
            id_ab = _read_field(self.target_abonnement, "id_abonnement")
            if not id_ab:
                feedback.update("Erreur : identifiant d'abonnement introuvable.")
                return

            if self.action == "renew":
                selected_formule = self.query_one("#a-formule-select", Select).value
                id_formule = (
                    str(selected_formule).strip()
                    if selected_formule is not None
                    and selected_formule not in (Select.BLANK, "NONE", "")
                    else None
                )
                self.app.abonnement_service.renew_abonnement(  # type: ignore[attr-defined]
                    session_id=session_id,
                    id_abonnement=id_ab,
                    id_type_abonnement=id_formule,
                )
                self.dismiss("Succès : abonnement renouvelé pour 1 an.")
            else:
                suspendu = _statut_value(StatutAbonnement.SUSPENDU)
                statut_val = str(self.query_one("#a-statut", Select).value)
                if statut_val == suspendu:
                    self.app.abonnement_service.resilier_abonnement(  # type: ignore[attr-defined]
                        id_abonnement=id_ab,
                    )
                    self.dismiss("Succès : abonnement suspendu / résilié.")
                else:
                    self.app.abonnement_service.change_statut(  # type: ignore[attr-defined]
                        id_abonnement=id_ab,
                        nouveau_statut=statut_val,
                        session_id=session_id,
                    )
                    self.dismiss("Succès : statut de l'abonnement mis à jour.")
        except Exception as exc:
            feedback.update(f"Erreur : {exc}")