from __future__ import annotations

from datetime import datetime
from typing import Any

from Exceptions.application_exceptions import *
from Models.Categorie_Valeur import Categorie_Valeur
from Repositories.categorie_valeur_repository import CategorieValeurRepository
from Services.auth_service import AuthService
from Services.id_generator import next_prefixed_id


class CategorieValeurService:
    """Service métier pour la gestion des catégories de valeur / types d'objets (F-04)."""

    def __init__(
        self,
        categorie_repo: CategorieValeurRepository,
        auth_service: AuthService | None = None,
    ) -> None:
        if categorie_repo is None:
            raise ValidationException("Le dépôt des catégories de valeur est requis.")
        self._categorie_repo = categorie_repo
        self._auth_service = auth_service

    def _validate_titre(self, titre: Any) -> str:
        if not isinstance(titre, str) or not titre.strip():
            raise ValidationException("Le titre de la catégorie est obligatoire.")
        return titre.strip()

    def _validate_description(self, description: Any) -> str:
        if description is None:
            return ""
        if not isinstance(description, str):
            raise ValidationException("La description de la catégorie doit être une chaîne.")
        return description.strip()

    def _validate_montant_caution(self, montant: Any) -> int:
        if isinstance(montant, bool) or not isinstance(montant, (int, float)):
            raise ValidationException("Le montant de caution doit être un nombre entier.")
        if isinstance(montant, float) and not montant.is_integer():
            raise ValidationException("Le montant de caution doit être un entier.")
        montant_int = int(montant)
        if montant_int < 0:
            raise ValidationException("Le montant de caution ne peut pas être négatif.")
        return montant_int

    def _to_dict(self, categorie: Categorie_Valeur) -> dict[str, Any]:
        return {
            "id_categorie": categorie.id_categorie,
            "titre": categorie.titre,
            "description": categorie.description,
            "montant_caution": categorie.montant_caution,
            "id_administrateur": categorie.id_administrateur,
            "create_at": categorie.create_at.isoformat()
            if isinstance(categorie.create_at, datetime)
            else str(categorie.create_at),
            "update_at": categorie.update_at.isoformat()
            if isinstance(categorie.update_at, datetime)
            else str(categorie.update_at),
        }

    def create_categorie(
        self,
        session_id: str,
        titre: str,
        description: str,
        montant_caution: int,
    ) -> dict[str, Any]:
        """Crée et persiste une nouvelle catégorie de valeur avec ID généré."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationException("L'identifiant de session est requis.")
        if self._auth_service is None:
            raise ValidationException("Le service d'authentification est requis.")

        clean_session_id = session_id.strip()
        clean_titre = self._validate_titre(titre)
        clean_description = self._validate_description(description)
        clean_caution = self._validate_montant_caution(montant_caution)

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

        existing_categories = self._categorie_repo.list_all()
        for existing in existing_categories:
            if existing.titre.strip().lower() == clean_titre.lower():
                raise CategorieAlreadyExistsException(
                    f"Une catégorie intitulée '{clean_titre}' existe déjà."
                )

        existing_ids = [str(c.id_categorie) for c in existing_categories]
        clean_id = next_prefixed_id("CATV", existing_ids)

        categorie = Categorie_Valeur(
            id_categorie=clean_id,
            titre=clean_titre,
            description=clean_description,
            montant_caution=clean_caution,
            id_administrateur=clean_admin,
        )
        saved = self._categorie_repo.add(categorie)
        return self._to_dict(saved)

    def update_categorie(
        self,
        id_categorie: Any,
        titre: str | None = None,
        description: str | None = None,
        montant_caution: int | None = None,
    ) -> dict[str, Any]:
        """Met à jour les paramètres d'une catégorie de valeur existante."""
        categorie = self._categorie_repo.get_by_id(id_categorie)

        if titre is not None:
            clean_titre = self._validate_titre(titre)
            for existing in self._categorie_repo.list_all():
                if (
                    str(existing.id_categorie) != str(categorie.id_categorie)
                    and existing.titre.strip().lower() == clean_titre.lower()
                ):
                    raise CategorieAlreadyExistsException(
                        f"Une autre catégorie utilise déjà le titre '{clean_titre}'."
                    )
            categorie.titre = clean_titre

        if description is not None:
            categorie.description = self._validate_description(description)

        if montant_caution is not None:
            categorie.montant_caution = self._validate_montant_caution(montant_caution)

        categorie.update_at = datetime.today()
        updated = self._categorie_repo.update(categorie)
        return self._to_dict(updated)

    def list_categories(self) -> list[dict[str, Any]]:
        """Retourne la liste de toutes les catégories de valeur."""
        return [self._to_dict(c) for c in self._categorie_repo.list_all()]

    def get_categorie(self, id_categorie: Any) -> dict[str, Any]:
        """Récupère une catégorie par son identifiant."""
        return self._to_dict(self._categorie_repo.get_by_id(id_categorie))