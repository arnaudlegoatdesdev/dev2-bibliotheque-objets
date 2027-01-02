from __future__ import annotations

from Enums.StatutAbonnement import StatutAbonnement
from Exceptions.application_exceptions import ValidationException

from datetime import date, datetime
from typing import Any


def _add_one_year(start_date: date) -> date:
    """Signature : def _add_one_year(start_date: date) -> date

    Résumé : Ajoute exactement un an à une date en ramenant le 29 février au 28 février.

    PRE : `start_date` est une instance de `date` valide.

    POST : Ne modifie rien ; retourne une `date` à `year + 1` (ou `28 février` si `start_date` est un `29 février`).

    Exceptions :
    - Aucune exception levée pour une `date` valide.
    """
    try:
        return start_date.replace(year=start_date.year + 1)
    except ValueError:
        return start_date.replace(month=2, day=28, year=start_date.year + 1)


def _resolve_benevole_matricule(auth_service: Any, session_id: str) -> str:
    """Signature : def _resolve_benevole_matricule(auth_service: Any, session_id: str) -> str

    Résumé : Résout et normalise le matricule du bénévole connecté à partir de `session_id`.

    PRE : `auth_service` (si non `None`) expose `get_current_user(session_id)`.

    POST : Ne modifie pas les dépôts ; retourne le matricule en majuscules sans espaces superflus.

    Exceptions :
    - ValidationException : si `session_id` est vide/mauvais type, `auth_service` est `None`, ou le matricule est absent/vide.
    - AuthenticationException : si la session est invalide, expirée ou inactive (propagée depuis `auth_service`).
    """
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
    """Service métier pour la gestion des abonnements """

    def __init__(
        self,
        abonnement_repo: Any,
        formule_repo: Any,
        membre_repo: Any,
        auth_service: Any | None = None,
    ) -> None:
        """Signature : def __init__(self, abonnement_repo: Any, formule_repo: Any, membre_repo: Any, auth_service: Any | None = None) -> None

        Résumé : Initialise le service d'abonnements avec ses dépôts et le service d'authentification optionnel.

        PRE : Aucune contrainte préalable au-delà du contrôle de non-nullité des dépôts requis.

        POST : Affecte `self._abonnement_repo`, `self._formule_repo`, `self._membre_repo` et `self._auth_service`.

        Exceptions :
        - ValidationException : si `abonnement_repo`, `formule_repo` ou `membre_repo` est `None`.
        """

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

        """Signature : def renew_abonnement(self, session_id: str, id_abonnement: str, id_type_abonnement: str | None = None) -> dict[str, Any]

        Résumé : Renouvelle un abonnement expiré ou suspendu pour 1 an à compter d'aujourd'hui et met à jour le dépôt.

        PRE : Les dépôts `self._abonnement_repo` et `self._formule_repo` sont initialisés ; `self._auth_service` est configuré pour la résolution du matricule.

        POST : Met à jour la formule (si fournie ou existante), `date_debut` (`date.today()`), `date_fin` (`_add_one_year(date_debut)`), `mat_benevole`, le statut (`ACTIF`) et `update_at` dans `self._abonnement_repo`, puis retourne le dictionnaire de l'abonnement mis à jour.

        Exceptions :
        - ValidationException : si `session_id` ou `auth_service` est invalide, matricule absent, abonnement introuvable, statut non renouvelable (ni expiré ni suspendu), ou formule vide/invalide.
        - AuthenticationException : si la session est invalide ou inactive.
        - StorageException / NotFoundException : selon l'implémentation des dépôts lors de `get_by_id` ou `update`.
        """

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
        """Signature : def resilier_abonnement(self, id_abonnement: str) -> dict[str, Any]

        Résumé : Résilie / suspend un abonnement existant en passant son statut à `StatutAbonnement.SUSPENDU` (EF-ABO-RESIL — à adapter).

        PRE : `self._abonnement_repo` est initialisé.

        POST : Met à jour le statut de l'abonnement à `StatutAbonnement.SUSPENDU` et `update_at` dans `self._abonnement_repo`, puis retourne le dictionnaire correspondant.

        Exceptions :
        - ValidationException : si `id_abonnement` est vide/mauvais type, abonnement introuvable, déjà suspendu, ou modèle sans attribut de statut modifiable.
        """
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
        """Signature : def list_abonnements(self) -> list[dict[str, Any]]

        Résumé : Retourne la liste de tous les abonnements sous forme de dictionnaires.

        PRE : `self._abonnement_repo` est initialisé et expose `list_all()`.

        POST : Ne modifie rien ; retourne une liste de dictionnaires représentant chaque abonnement.

        Exceptions :
        - StorageException / JsonFormatException : selon l'implémentation de `list_all()`.
        """
        return [self._to_dict(a) for a in self._abonnement_repo.list_all()]

    def get_abonnement(self, id_abonnement: str) -> dict[str, Any]:
        """Signature : def get_abonnement(self, id_abonnement: str) -> dict[str, Any]

        Résumé : Récupère et sérialise un abonnement par son identifiant (EF-ABO-GET — à adapter).

        PRE : `self._abonnement_repo` est initialisé et expose `get_by_id(id_abonnement)`.

        POST : Ne modifie rien ; retourne le dictionnaire de l'abonnement trouvé.

        Exceptions :
        - NotFoundException / ValidationException : si l'identifiant est introuvable ou invalide selon le dépôt.
        """
        return self._to_dict(self._abonnement_repo.get_by_id(id_abonnement))