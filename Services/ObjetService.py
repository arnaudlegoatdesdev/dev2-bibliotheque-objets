
from datetime import datetime
from typing import Any

from Enums.EtatObjet import EtatObjet
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import ValidationException, ObjetAlreadyExistsException
from Models.Objet import  Objet
from Services.auth_service import AuthService
from Repositories.objetRepository import ObjetRepository
from Services.id_generator import next_prefixed_id

class ObjetService:
    """Service métier pour la gestion du catalogue d'objets (F-03)."""

    def __init__(
        self,
        objet_repo: ObjetRepository,
        auth_service: AuthService | None = None,
        type_objet_repo: Any | None = None,
        categorie_repo: Any | None = None,
        retired_repo: ObjetRepository | None = None,
    ) -> None:
        if objet_repo is None:
            raise ValidationException("Le dépôt du catalogue d'objets est requis.")
        self._objet_repo = objet_repo
        self._auth_service = auth_service
        self._type_objet_repo = type_objet_repo
        self._categorie_repo = categorie_repo
        self._retired_repo = retired_repo
        self._retired_cache: list[Objet] = []

    @staticmethod
    def _validate_id(value: Any, label: str = "L'identifiant de l'objet") -> str:
        if value is None or isinstance(value, bool):
            raise ValidationException(f"{label} est invalide.")
        parsed = str(value).strip()
        if not parsed:
            raise ValidationException(f"{label} est obligatoire.")
        return parsed

    @staticmethod
    def _validate_positive_int(value: Any, label: str) -> int:
        if isinstance(value, bool):
            raise ValidationException(f"{label} est invalide.")
        try:
            parsed = int(value)
        except (ValueError, TypeError) as exc:
            raise ValidationException(f"{label} est invalide.") from exc
        if parsed <= 0:
            raise ValidationException(f"{label} doit être supérieur à 0.")
        return parsed

    @staticmethod
    def _validate_nom(nom: Any) -> str:
        if not isinstance(nom, str) or not nom.strip():
            raise ValidationException("Le nom de l'objet est obligatoire.")
        return nom.strip()

    @staticmethod
    def _validate_description(description: Any) -> str:
        if description is None:
            return ""
        if not isinstance(description, str):
            raise ValidationException("La description de l'objet doit être une chaîne.")
        return description.strip()

    @staticmethod
    def _validate_matricule(mat_benevole: Any) -> str:
        if not isinstance(mat_benevole, str) or not mat_benevole.strip():
            raise ValidationException("Le matricule du bénévole est obligatoire.")
        return mat_benevole.strip().upper()

    @staticmethod
    def _parse_etat(etat: Any) -> EtatObjet:
        if isinstance(etat, EtatObjet):
            return etat
        if isinstance(etat, str):
            normalized = etat.strip().upper()
            for member in EtatObjet:
                if member.value.upper() == normalized or member.name.upper() == normalized:
                    return member
        raise ValidationException("État d'objet invalide.")

    def _resolve_benevole_matricule(
        self,
        session_id: str | None,
        mat_benevole: str | None = None,
    ) -> str:
        if session_id is not None:
            if not isinstance(session_id, str) or not session_id.strip():
                raise ValidationException("L'identifiant de session est requis.")
            if self._auth_service is not None:
                user = self._auth_service.get_current_user(session_id.strip())
                raw_mat = (
                    getattr(user, "matricule", None)
                    or getattr(user, "mat_benevole", None)
                    or getattr(user, "matricule_admin", None)
                )
                if isinstance(raw_mat, str) and raw_mat.strip():
                    return raw_mat.strip().upper()
        if mat_benevole is not None:
            return self._validate_matricule(mat_benevole)
        raise ValidationException("Le matricule du bénévole est introuvable.")

    def _ensure_references_exist(
        self,
        id_type_objet: Any,
        id_categorie_valeur: Any,
    ) -> None:
        if self._type_objet_repo is not None and callable(
            getattr(self._type_objet_repo, "get_by_id", None)
        ):
            self._type_objet_repo.get_by_id(id_type_objet)
        if self._categorie_repo is not None and callable(
            getattr(self._categorie_repo, "get_by_id", None)
        ):
            self._categorie_repo.get_by_id(id_categorie_valeur)

    def _to_dict(self, objet: Objet) -> dict[str, Any]:
        statut_val = (
            objet.statut.value if hasattr(objet.statut, "value") else str(objet.statut)
        )
        etat_val = objet.etat.value if hasattr(objet.etat, "value") else str(objet.etat)
        return {
            "id_objet": str(objet.id_objet),
            "nom": objet.nom,
            "description": objet.description,
            "mat_benevole": objet.mat_benevole,
            "id_type_objet": objet.id_type_objet,
            "id_categorie_valeur": objet.id_categorie_valeur,
            "etat": etat_val,
            "statut": statut_val,
            "create_at": objet.create_at.isoformat()
            if isinstance(objet.create_at, datetime)
            else str(objet.create_at),
            "update_at": objet.update_at.isoformat()
            if isinstance(objet.update_at, datetime)
            else str(objet.update_at),
        }

    def create_objet(
        self,
        nom: str,
        description: str,
        id_type_objet: str,
        id_categorie_valeur: str,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """Crée et persiste un nouvel objet dans le catalogue."""
        clean_nom = self._validate_nom(nom)
        clean_description = self._validate_description(description)
        clean_type_id = self._validate_id(
            id_type_objet, "L'identifiant du type d'objet"
        )
        clean_cat_id = self._validate_id(
            id_categorie_valeur, "L'identifiant de la catégorie de valeur"
        )
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationException("L'identifiant de session est requis.")

        if self._auth_service is None:
            raise ValidationException("Le service d'authentification est requis.")

        admin = self._auth_service.get_current_user(session_id.strip())
        raw_matricule = getattr(admin, "matricule", None) or getattr(
            admin, "matricule_admin", None
        )
        clean_matricule = self._validate_matricule(raw_matricule)

        self._ensure_references_exist(clean_type_id, clean_cat_id)

        existing_ids = [str(item.id_objet) for item in self._objet_repo.list_all()]
        clean_id = self._validate_id(next_prefixed_id("OBJ", existing_ids))

        objet = Objet(
            id_objet=clean_id,
            nom=clean_nom,
            description=clean_description,
            mat_benevole=clean_matricule,
            id_type_objet=clean_type_id,
            id_categorie_valeur=clean_cat_id,
        )
        saved = self._objet_repo.add(objet)
        return self._to_dict(saved)

    def update_objet(
        self,
        id_objet: Any,
        nom: str | None = None,
        description: str | None = None,
        etat: EtatObjet | None = None,
        statut: StatutObjet | None = None,
    ) -> dict[str, Any]:
        """Met à jour les champs modifiables d'un objet existant."""
        clean_id = self._validate_id(id_objet)
        objet = self._objet_repo.get_by_id(clean_id)

        if nom is not None:
            objet.nom = self._validate_nom(nom)
        if description is not None:
            objet.description = self._validate_description(description)
        if etat is not None:
            objet.etat = self._parse_etat(etat)
        if statut is not None:
            objet.statut = statut

        objet.update_at = datetime.today()
        updated = self._objet_repo.update(objet)
        return self._to_dict(updated)

    def changer_etat_objet(
        self,
        id_objet: Any,
        etat: EtatObjet | str,
    ) -> dict[str, Any]:
        """Modifie l'état (`EtatObjet`) d'un objet et adapte automatiquement son `StatutObjet`."""
        clean_id = self._validate_id(id_objet)
        objet = self._objet_repo.get_by_id(clean_id)

        if isinstance(etat, EtatObjet):
            target_etat = etat
        elif isinstance(etat, str):
            target_etat = EtatObjet(etat)
        else:
            raise ValidationException("État d'objet invalide.")

        objet.etat = target_etat

        if objet.statut == StatutObjet.EMPRUNTE:
            raise ValidationException(
                "Impossible de modifier l'état d'un objet actuellement emprunté."
            )

        if target_etat in (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE):
            objet.statut = StatutObjet.DISPONIBLE
        else:
            objet.statut = StatutObjet.INDISPONIBLE

        objet.update_at = datetime.today()

        updated = self._objet_repo.update(objet)
        return self._to_dict(updated)

    def list_objets(self) -> list[dict[str, Any]]:
        """Retourne la liste des objets actifs du catalogue."""
        return [self._to_dict(item) for item in self._objet_repo.list_all()]

    def get_objet(self, id_objet: Any) -> dict[str, Any]:
        """Récupère un objet par son identifiant."""
        clean_id = self._validate_id(id_objet)
        return self._to_dict(self._objet_repo.get_by_id(clean_id))

    def list_objets_retires(self) -> list[dict[str, Any]]:
        """Retourne la liste des objets archivés / retirés."""
        if self._retired_repo is not None:
            return [self._to_dict(item) for item in self._retired_repo.list_all()]
        return [self._to_dict(item) for item in self._retired_cache]
