from __future__ import annotations

from datetime import datetime
from typing import Any

from Exceptions.application_exceptions import ValidationException, TypeObjetAlreadyExistsException
from Models.Type_Objet import Type_Objet
from Repositories.type_objet_repository import TypeObjetRepository
from Services.auth_service import AuthService
from Services.id_generator import next_prefixed_id


class TypeObjetService:
    """Service métier pour la gestion des types d'objets."""

    def __init__(
        self,
        type_objet_repo: TypeObjetRepository,
        auth_service: AuthService | None = None,
    ) -> None:
        """Signature : def __init__(self, type_objet_repo: TypeObjetRepository, auth_service: AuthService | None = None) -> None
        Résumé : Initialise le service de gestion des types d'objets avec son dépôt et le service d'authentification optionnel .
        PRE : Aucune contrainte préalable au-delà du contrôle de non-nullité de `type_objet_repo`.
        POST : Affecte `self._type_objet_repo` et `self._auth_service` ; ne modifie pas le dépôt.
        Exceptions :
        - ValidationException : si `type_objet_repo` est `None`.
        """
        if type_objet_repo is None:
            raise ValidationException("Le dépôt des types d'objets est requis.")
        self._type_objet_repo = type_objet_repo
        self._auth_service = auth_service

    def _validate_titre(self, titre: Any) -> str:
        if not isinstance(titre, str) or not titre.strip():
            raise ValidationException("Le titre du type d'objet est obligatoire.")
        return titre.strip()

    def _validate_description(self, description: Any) -> str:
        if description is None:
            return ""
        if not isinstance(description, str):
            raise ValidationException(
                "La description du type d'objet doit être une chaîne."
            )
        return description.strip()

    def _validate_piece_manquante_possible(self, value: Any) -> bool:
        if not isinstance(value, bool):
            raise ValidationException(
                "Le champ piece_manquante_possible doit être un booléen."
            )
        return value

    def _to_dict(self, type_objet: Type_Objet) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id_type_objet": type_objet.id_type_objet,
            "titre": type_objet.titre,
            "description": type_objet.description,
            "piece_manquante_possible": bool(type_objet.piece_manquante_possible),
            "id_administrateur": type_objet.id_administrateur,
        }
        if hasattr(type_objet, "create_at"):
            create_at = type_objet.create_at
            payload["create_at"] = (
                create_at.isoformat()
                if isinstance(create_at, datetime)
                else str(create_at)
            )
        if hasattr(type_objet, "update_at"):
            update_at = type_objet.update_at
            payload["update_at"] = (
                update_at.isoformat()
                if isinstance(update_at, datetime)
                else str(update_at)
            )
        return payload

    def _next_numeric_id(self, existing_items: list[Type_Objet]) -> int:
        existing_ids = [str(item.id_type_objet) for item in existing_items]
        generated = next_prefixed_id("TOBJ", existing_ids)
        digits = "".join(ch for ch in str(generated) if ch.isdigit())
        if digits:
            candidate = int(digits)
            numeric_existing = [
                int(item.id_type_objet)
                for item in existing_items
                if str(item.id_type_objet).isdigit()
            ]
            if numeric_existing and candidate <= max(numeric_existing):
                return max(numeric_existing) + 1
            return candidate if candidate > 0 else 1
        numeric_existing = [
            int(item.id_type_objet)
            for item in existing_items
            if str(item.id_type_objet).isdigit()
        ]
        return (max(numeric_existing) + 1) if numeric_existing else 1

    def create_type_objet(
        self,
        session_id: str,
        titre: str,
        description: str,
        piece_manquante_possible: bool,
    ) -> dict[str, Any]:
        """Signature : def create_type_objet(self, session_id: str, titre: str, description: str, piece_manquante_possible: bool) -> dict[str, Any]
        Résumé : Valide les paramètres, vérifie l'unicité du titre, génère un identifiant `TP-OBJ` et persiste un nouveau type d'objet.
        PRE : `self._type_objet_repo` est initialisé ; `self._auth_service` est fourni et expose `get_current_user`.
        POST : Ajoute le `Type_Objet` dans `self._type_objet_repo` avec l'identifiant administrateur normalisé en majuscules et retourne sa représentation dictionnaire.
        Exceptions :
        - ValidationException : si `session_id` est vide/invalide, `self._auth_service` est `None`, `titre`/`description`/`piece_manquante_possible` sont invalides, ou l'identifiant administrateur est introuvable.
        - AuthenticationException : si la session est invalide, expirée ou inactive.
        - TypeObjetAlreadyExistsException : si un type d'objet porte déjà le même titre (insensible à la casse).
        - StorageException / JsonFormatException : selon l'implémentation du dépôt.
        """
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationException("L'identifiant de session est requis.")
        if self._auth_service is None:
            raise ValidationException("Le service d'authentification est requis.")

        clean_session_id = session_id.strip()
        clean_titre = self._validate_titre(titre)
        clean_description = self._validate_description(description)
        clean_piece = self._validate_piece_manquante_possible(piece_manquante_possible)

        admin = self._auth_service.get_current_user(clean_session_id)
        raw_matricule = (
            getattr(admin, "matricule", None)
            or getattr(admin, "matricule_admin", None)
            or getattr(admin, "id_administrateur", None)
        )
        if not isinstance(raw_matricule, str) or not raw_matricule.strip():
            raise ValidationException(
                "Le matricule de l'administrateur connecté est introuvable."
            )
        clean_admin = raw_matricule.strip().upper()

        existing_items = self._type_objet_repo.list_all()
        for existing in existing_items:
            if existing.titre.strip().lower() == clean_titre.lower():
                raise TypeObjetAlreadyExistsException(
                    f"Un type d'objet intitulé '{clean_titre}' existe déjà."
                )

        existing_type = [s.id_type_objet for s in existing_items]
        clean_id = str(next_prefixed_id("TP-OBJ", existing_type))

        type_objet = Type_Objet(
            clean_id,
            clean_titre,
            clean_description,
            clean_piece,
            clean_admin,
        )
        saved = self._type_objet_repo.add(type_objet)
        return self._to_dict(saved)

    def update_type_objet(
        self,
        id_type_objet: Any,
        titre: str | None = None,
        description: str | None = None,
        piece_manquante_possible: bool | None = None,
    ) -> dict[str, Any]:
        """Signature : def update_type_objet(self, id_type_objet: Any, titre: str | None = None, description: str | None = None, piece_manquante_possible: bool | None = None) -> dict[str, Any]
        Résumé : Met à jour les champs non `None` d'un type d'objet existant, vérifie l'unicité du titre et actualise `update_at` si présent.
        PRE : `self._type_objet_repo` est initialisé et expose `get_by_id`, `list_all` et `update`.
        POST : Met à jour le `Type_Objet` dans `self._type_objet_repo` et retourne sa représentation dictionnaire.
        Exceptions :
        - ValidationException : si `titre`, `description` ou `piece_manquante_possible` (lorsque non `None`) est invalide.
        - TypeObjetAlreadyExistsException : si un autre type d'objet utilise déjà le nouveau titre.
        - NotFoundException / StorageException : selon l'implémentation du dépôt.
        """
        type_objet = self._type_objet_repo.get_by_id(id_type_objet)

        if titre is not None:
            clean_titre = self._validate_titre(titre)
            current_id = str(type_objet.id_type_objet).strip()
            for existing in self._type_objet_repo.list_all():
                if (
                    str(existing.id_type_objet).strip() != current_id
                    and existing.titre.strip().lower() == clean_titre.lower()
                ):
                    raise TypeObjetAlreadyExistsException(
                        f"Un autre type d'objet utilise déjà le titre '{clean_titre}'."
                    )
            type_objet.titre = clean_titre

        if description is not None:
            type_objet.description = self._validate_description(description)

        if piece_manquante_possible is not None:
            clean_piece = self._validate_piece_manquante_possible(
                piece_manquante_possible
            )
            type_objet.piece_manquante_possible = clean_piece

        if hasattr(type_objet, "update_at"):
            type_objet.update_at = datetime.today()

        updated = self._type_objet_repo.update(type_objet)
        return self._to_dict(updated)

    def list_types_objets(self) -> list[dict[str, Any]]:
        """Signature : def list_types_objets(self) -> list[dict[str, Any]]
        Résumé : Retourne tous les types d'objets sous forme de liste de dictionnaires.
        PRE : `self._type_objet_repo` est initialisé et expose `list_all()`.
        POST : Ne modifie rien ; retourne une liste (éventuellement vide) de dictionnaires.
        Exceptions :
        - StorageException / JsonFormatException : selon l'implémentation de `list_all()`.
        """
        return [self._to_dict(item) for item in self._type_objet_repo.list_all()]

    def get_type_objet(self, id_type_objet: Any) -> dict[str, Any]:
        """Signature : def get_type_objet(self, id_type_objet: Any) -> dict[str, Any]
        Résumé : Récupère et sérialise un type d'objet par son identifiant.
        PRE : `self._type_objet_repo` est initialisé et expose `get_by_id(id_type_objet)`.
        POST : Ne modifie rien ; retourne le dictionnaire du type d'objet trouvé.
        Exceptions :
        - NotFoundException / ValidationException : si l'identifiant est introuvable ou invalide selon le dépôt.
        """
        return self._to_dict(self._type_objet_repo.get_by_id(id_type_objet))