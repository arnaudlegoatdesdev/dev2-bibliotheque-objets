from __future__ import annotations

from Enums.StatutAbonnement import StatutAbonnement
from Exceptions.application_exceptions import ValidationException

from datetime import date, datetime
from typing import Any


def _add_one_year(start_date: date) -> date:
    """Ajoute exactement 1 an en gérant le 29 février des années bissextiles."""
    try:
        return start_date.replace(year=start_date.year + 1)
    except ValueError:
        return start_date.replace(month=2, day=28, year=start_date.year + 1)


def _resolve_benevole_matricule(auth_service: Any, session_id: str) -> str:
    """Récupère et valide le matricule de l'utilisateur connecté via `session_id`."""
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValidationException("L'identifiant de session (session_id) est requis.")
    if auth_service is None:
        raise ValidationException("Le service d'authentification est requis.")

    user = auth_service.get_current_user(session_id.strip())
    raw_matricule = getattr(user, "matricule", None) or getattr(
        user, "mat_benevole", None
    )
    if not isinstance(raw_matricule, str) or not raw_matricule.strip():
        raise ValidationException(
            "Le matricule de l'utilisateur connecté (mat_benevole) est introuvable."
        )
    return raw_matricule.strip().upper()


class AbonnementService:
    """Service métier pour la gestion des abonnements (validité 1 an et `mat_benevole`)."""

    def __init__(
        self,
        abonnement_repo: Any,
        formule_repo: Any,
        membre_repo: Any,
        auth_service: Any | None = None,
    ) -> None:
        if abonnement_repo is None:
            raise ValidationException("Le dépôt des abonnements est requis.")
        if formule_repo is None:
            raise ValidationException("Le dépôt des formules d'abonnement est requis.")
        if membre_repo is None:
            raise ValidationException("Le dépôt des membres est requis.")
        self._abonnement_repo = abonnement_repo
        self._formule_repo = formule_repo
        self._membre_repo = membre_repo
        self._auth_service = auth_service

    def _validate_non_empty_str(self, value: Any, field_label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValidationException(f"{field_label} est obligatoire.")
        return value.strip()

    def _validate_date_debut(self, date_debut: date | str | None) -> date:
        if date_debut is None:
            return date.today()
        if isinstance(date_debut, datetime):
            return date_debut.date()
        if isinstance(date_debut, date):
            return date_debut
        if isinstance(date_debut, str) and date_debut.strip():
            try:
                return date.fromisoformat(date_debut.strip())
            except ValueError as exc:
                raise ValidationException(
                    "La date de début doit être au format AAAA-MM-JJ."
                ) from exc
        raise ValidationException("La date de début fournie est invalide.")

    def _to_dict(self, abonnement: Any) -> dict[str, Any]:
        d_debut = abonnement.date_debut
        d_fin = abonnement.date_fin
        raw_statut = (
            getattr(abonnement, "status_abonnement", None)
            or getattr(abonnement, "statut", None)
            or getattr(abonnement, "status", None)
        )
        if hasattr(raw_statut, "value") and not isinstance(raw_statut, (str, bytes, dict, list)):
            statut_val = str(raw_statut.value)
        elif raw_statut is not None:
            statut_val = str(raw_statut)
        else:
            statut_val = ""

        return {
            "id_abonnement": abonnement.id_abonnement,
            "id_membre": abonnement.id_membre,
            "id_type_abonnement": abonnement.id_type_abonnement,
            "status_abonnement": statut_val,
            "statut": statut_val,
            "date_debut": d_debut.isoformat() if isinstance(d_debut, date) else str(d_debut),
            "date_fin": d_fin.isoformat() if isinstance(d_fin, date) else str(d_fin),
            "mat_benevole": abonnement.mat_benevole,
            "create_at": abonnement.create_at.isoformat()
            if isinstance(getattr(abonnement, "create_at", None), datetime)
            else str(getattr(abonnement, "create_at", "")),
            "update_at": abonnement.update_at.isoformat()
            if isinstance(getattr(abonnement, "update_at", None), datetime)
            else str(getattr(abonnement, "update_at", "")),
        }


    def renew_abonnement(
        self,
        session_id: str,
        id_abonnement: str,
        id_type_abonnement: str | None = None,
    ) -> dict[str, Any]:

        """Renouvelle un abonnement expiré ou suspendu pour 1 an à partir de la date actuelle."""

        mat_benevole = _resolve_benevole_matricule(self._auth_service, session_id)
        current = self._abonnement_repo.get_by_id(id_abonnement)
        if current is None:
            raise ValidationException("L'abonnement spécifié est introuvable.")

        raw_statut = getattr(current, "status_abonnement", None)
        if raw_statut is None:
            raw_statut = getattr(current, "statut", "")
        statut_val = str(getattr(raw_statut, "value", raw_statut) or "").strip().lower()

        statuts_renouvelables = {
            str(getattr(StatutAbonnement.EXPIRE, "value", StatutAbonnement.EXPIRE)).strip().lower(),
            str(getattr(StatutAbonnement.SUSPENDU, "value", StatutAbonnement.SUSPENDU)).strip().lower(),
        }
        if statut_val not in statuts_renouvelables:
            raise ValidationException(
                "Seul un abonnement expiré ou suspendu peut être renouvelé."
            )

        current_formule = (
            getattr(current, "id_type_abonnement", None)
            or getattr(current, "id_formule_abonnement", None)
            or ""
        )

        if id_type_abonnement is not None and str(id_type_abonnement).strip():
            clean_formule_id = self._validate_non_empty_str(
                id_type_abonnement, "La formule d'abonnement"
            )
        else:
            clean_formule_id = self._validate_non_empty_str(
                current_formule, "La formule d'abonnement"
            )

        self._formule_repo.get_by_id(clean_formule_id)

        date_debut = date.today()
        date_fin = _add_one_year(date_debut)

        if hasattr(current, "id_type_abonnement"):
            current.id_type_abonnement = clean_formule_id
        if hasattr(current, "id_formule_abonnement"):
            current.id_formule_abonnement = clean_formule_id

        current.date_debut = date_debut
        current.date_fin = date_fin
        current.mat_benevole = mat_benevole

        if hasattr(current, "status_abonnement"):
            current.status_abonnement = StatutAbonnement.ACTIF
        elif hasattr(current, "statut"):
            current.statut = StatutAbonnement.ACTIF

        if hasattr(current, "update_at"):
            current.update_at = datetime.today()

        updated = self._abonnement_repo.update(current)
        result = self._to_dict(updated)
        result["id_type_abonnement"] = clean_formule_id
        return result

    def resilier_abonnement(self, id_abonnement: str) -> dict[str, Any]:
        """Résilie / suspend l'abonnement d'un membre en passant son statut à `StatutAbonnement.SUSPENDRE`."""
        clean_id = self._validate_non_empty_str(
            id_abonnement, "L'identifiant de l'abonnement"
        )

        abonnement = self._abonnement_repo.get_by_id(clean_id)
        if abonnement is None:
            raise ValidationException("L'abonnement spécifié est introuvable.")

        if hasattr(abonnement, "status_abonnement"):
            current_statut = getattr(abonnement, "status_abonnement")
            if str(current_statut).strip().lower() == str(StatutAbonnement.SUSPENDU).lower():
                raise ValidationException("Cet abonnement est déjà résilié / suspendu.")
            abonnement.status_abonnement = StatutAbonnement.SUSPENDU
        elif hasattr(abonnement, "statut"):
            current_statut = getattr(abonnement, "statut")
            if str(current_statut).strip().lower() == str(StatutAbonnement.SUSPENDU).lower():
                raise ValidationException("Cet abonnement est déjà résilié / suspendu.")
            abonnement.statut = StatutAbonnement.SUSPENDU
        else:
            raise ValidationException(
                "Le modèle Abonnement ne possède aucun attribut de statut modifiable."
            )

        if hasattr(abonnement, "update_at"):
            abonnement.update_at = datetime.today()

        updated = self._abonnement_repo.update(abonnement)
        return self._to_dict(updated)

    def list_abonnements(self) -> list[dict[str, Any]]:
        """Retourne la liste de tous les abonnements."""
        return [self._to_dict(a) for a in self._abonnement_repo.list_all()]

    def get_abonnement(self, id_abonnement: str) -> dict[str, Any]:
        """Récupère un abonnement par son identifiant."""
        return self._to_dict(self._abonnement_repo.get_by_id(id_abonnement))