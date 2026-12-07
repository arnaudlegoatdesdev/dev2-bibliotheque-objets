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


class AbonnementActionModal(ModalScreen[str | None]):
    """Modale centrée pour changer le statut ou renouveler un abonnement."""

    def __init__(
        self,
        action: str = "status",
        target_abonnement: dict[str, Any] | None = None,
        formules: list[dict[str, Any]] | None = None,
        membre_label: str = "",
    ) -> None:
        super().__init__()
        self.action = action
        self.target_abonnement = target_abonnement or {}
        self.formules = formules or []
        self.membre_label = membre_label

    def _get_val(self, item: Any, *keys: str) -> str:
        target = item.get("_obj", item) if isinstance(item, dict) and "_obj" in item else item
        for key in keys:
            if isinstance(target, dict):
                val = target.get(key)
            else:
                val = getattr(target, key, None)
            if val is not None:
                if hasattr(val, "value") and not isinstance(val, (str, bytes, dict, list)):
                    val = val.value
                text = str(val).strip()
                if text:
                    return text
        return ""

    def _formule_label(self, formule: dict[str, Any]) -> str:
        titre = self._get_val(formule, "titre", "nom", "libelle")
        prix = self._get_val(formule, "prix_abonnement", "prix")
        if titre and prix:
            return f"{titre} ({prix} €)"
        return titre or self._get_val(formule, "id_type_abonnement", "id_formule_abonnement")

    def compose(self) -> ComposeResult:
        current_statut = str(
            self.target_abonnement.get("status_abonnement")
            or self.target_abonnement.get("statut")
            or StatutAbonnement.ACTIF
        )
        id_ab = str(self.target_abonnement.get("id_abonnement", "")).strip()
        id_membre = str(self.target_abonnement.get("id_membre", "")).strip()
        membre_txt = self.membre_label or id_membre

        title = (
            "Renouveler l'abonnement (+1 an)"
            if self.action == "renew"
            else "Modifier le statut de l'abonnement"
        )
        subtitle = f"Abonnement {id_ab} — Membre : {membre_txt}"

        current_formule_id = self._get_val(
            self.target_abonnement, "id_type_abonnement", "id_formule_abonnement"
        )

        formule_options: list[tuple[str, str]] = []
        seen_ids: set[str] = set()
        for f in self.formules:
            fid = self._get_val(f, "id_type_abonnement", "id_formule_abonnement")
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
                        (str(StatutAbonnement.ACTIF), str(StatutAbonnement.ACTIF)),
                        (str(StatutAbonnement.EXPIRE), str(StatutAbonnement.EXPIRE)),
                        (str(StatutAbonnement.SUSPENDU), str(StatutAbonnement.SUSPENDU)),
                    ],
                    value=current_statut,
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
            id_ab = str(self.target_abonnement.get("id_abonnement", "")).strip()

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
                statut_val = str(self.query_one("#a-statut", Select).value)
                if statut_val == str(StatutAbonnement.SUSPENDU):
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