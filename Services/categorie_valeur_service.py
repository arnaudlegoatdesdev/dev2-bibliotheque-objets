from __future__ import annotations

from datetime import datetime
from typing import Any

from Exceptions.application_exceptions import *
from Models.Categorie_Valeur import Categorie_Valeur
from Repositories.categorie_valeur_repository import CategorieValeurRepository
from Services.auth_service import AuthService
from Services.id_generator import next_prefixed_id


class CategorieValeurService:
    """Service métier pour la gestion des catégories de valeur."""

    def __init__(
        self,
        categorie_repo: CategorieValeurRepository,
        auth_service: AuthService | None = None,
    ) -> None:
        """Signature : def __init__(self, categorie_repo: CategorieValeurRepository, auth_service: AuthService | None = None) -> None

        Résumé : Initialise le service de gestion des catégories de valeur avec son dépôt et le service d'authentification optionnel (F-04).

        PRE : Aucune contrainte préalable au-delà du contrôle de non-nullité de `categorie_repo`.

        POST : Affecte `self._categorie_repo` et `self._auth_service` ; ne modifie pas le dépôt.

        Exceptions :
        - ValidationException : si `categorie_repo` est `None`.
        """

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

        """Signature : def create_categorie(self, session_id: str, titre: str, description: str, montant_caution: int) -> dict[str, Any]

        Résumé : Valide les paramètres, vérifie l'unicité du titre, génère un identifiant `CATV` et persiste une nouvelle catégorie de valeur (F-04).

        PRE : `self._categorie_repo` est initialisé ; `self._auth_service` (si fourni) expose `get_current_user`.

        POST : Ajoute la catégorie dans `self._categorie_repo` avec `id_administrateur` normalisé en majuscules et retourne sa représentation dictionnaire. En cas d'échec, aucune catégorie n'est ajoutée.

        Exceptions :
        - ValidationException : si `session_id` est vide/invalide, `self._auth_service` est `None`, `titre`/`description`/`montant_caution` sont invalides, ou le matricule administrateur est introuvable.
        - AuthenticationException : si la session est invalide, expirée ou inactive.
        - CategorieAlreadyExistsException : si une catégorie existante porte déjà le même titre (insensible à la casse).
        - StorageException / JsonFormatException : selon l'implémentation du dépôt lors de la lecture ou de l'ajout.
        """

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

        """Signature : def update_categorie(self, id_categorie: Any, titre: str | None = None, description: str | None = None, montant_caution: int | None = None) -> dict[str, Any]

        Résumé : Met à jour les champs non `None` d'une catégorie existante, vérifie l'unicité du titre et actualise `update_at` (F-04).

        PRE : `self._categorie_repo` est initialisé et expose `get_by_id`, `list_all` et `update`.

        POST : Met à jour la catégorie dans `self._categorie_repo` avec `update_at` positionné à `datetime.today()` et retourne sa représentation dictionnaire.

        Exceptions :
        - ValidationException : si `titre`, `description` ou `montant_caution` (lorsque non `None`) est invalide ou négatif.
        - CategorieAlreadyExistsException : si une autre catégorie utilise déjà le nouveau titre.
        - NotFoundException / StorageException : selon l'implémentation du dépôt lors de la lecture ou de la mise à jour.
        """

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
        """Signature : def list_categories(self) -> list[dict[str, Any]]

        Résumé : Retourne toutes les catégories de valeur sous forme de liste de dictionnaires.

        PRE : `self._categorie_repo` est initialisé et expose `list_all()`.

        POST : Ne modifie rien ; retourne une liste (éventuellement vide) de dictionnaires.

        Exceptions :
        - StorageException / JsonFormatException : selon l'implémentation de `list_all()`.
        """
        return [self._to_dict(c) for c in self._categorie_repo.list_all()]

    def get_categorie(self, id_categorie: Any) -> dict[str, Any]:
        """Signature : def get_categorie(self, id_categorie: Any) -> dict[str, Any]

        Résumé : Récupère et sérialise une catégorie de valeur par son identifiant.

        PRE : `self._categorie_repo` est initialisé et expose `get_by_id(id_categorie)`.

        POST : Ne modifie rien ; retourne le dictionnaire de la catégorie trouvée.

        Exceptions :
        - NotFoundException / ValidationException : si l'identifiant est introuvable ou invalide selon le dépôt.
        """
        return self._to_dict(self._categorie_repo.get_by_id(id_categorie))