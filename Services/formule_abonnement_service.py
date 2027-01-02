from __future__ import annotations

from Repositories.formule_abonnement_repository import *
from Services.id_generator import next_prefixed_id
from Services.auth_service import AuthService


class FormuleAbonnementService:
    """Service métier pour la gestion des formules d'abonnement (F-05)."""

    def __init__(
        self,
        formule_repo: FormuleAbonnementRepository,
        auth_service: AuthService | None = None,
    ) -> None:

        """Signature : def __init__(self, formule_repo: FormuleAbonnementRepository, auth_service: AuthService | None = None) -> None

        Résumé : Initialise le service de gestion des formules d'abonnement avec son dépôt et le service d'authentification optionnel.

        PRE : Aucune contrainte préalable au-delà du contrôle de non-nullité de `formule_repo`.

        POST : Affecte `self._formule_repo` et `self._auth_service` ; ne modifie pas le dépôt.

        Exceptions :
        - ValidationException : si `formule_repo` est `None`.
        """

        if formule_repo is None:
            raise ValidationException("Le dépôt des formules d'abonnement est requis.")
        self._formule_repo = formule_repo
        self._auth_service = auth_service

    def _validate_titre(self, titre: Any) -> str:
        if not isinstance(titre, str) or not titre.strip():
            raise ValidationException("Le titre de la formule d'abonnement est obligatoire.")
        return titre.strip()

    def _validate_prix(self, prix: Any) -> float:
        if isinstance(prix, bool) or not isinstance(prix, (int, float)):
            raise ValidationException("Le prix de l'abonnement doit être un nombre.")
        prix_float = float(prix)
        if prix_float < 0:
            raise ValidationException("Le prix de l'abonnement ne peut pas être négatif.")
        return prix_float

    def _validate_nbr_emprunts(self, nbr: Any) -> int:
        if isinstance(nbr, bool) or not isinstance(nbr, int):
            raise ValidationException(
                "Le nombre d'emprunts possibles doit être un entier."
            )
        if nbr <= 0:
            raise ValidationException(
                "Le nombre d'emprunts possibles doit être supérieur à 0."
            )
        return nbr

    def _to_dict(self, formule: Formules_Abonnement) -> dict[str, Any]:
        return {
            "id_type_abonnement": formule.id_type_abonnement,
            "titre": formule.titre,
            "prix_abonnement": formule.prix_abonnement,
            "nbr_emprunts_possible": formule.nbr_emprunts_possible,
            "matricule_admin": formule.matricule_admin,
            "create_at": formule.create_at.isoformat()
            if isinstance(formule.create_at, datetime)
            else str(formule.create_at),
            "update_at": formule.update_at.isoformat()
            if isinstance(formule.update_at, datetime)
            else str(formule.update_at),
        }

    def create_formule(
        self,
        session_id: str,
        titre: str,
        prix_abonnement: float,
        nbr_emprunts_possible: int,
    ) -> dict[str, Any]:

        """Signature : def create_formule(self, session_id: str, titre: str, prix_abonnement: float, nbr_emprunts_possible: int) -> dict[str, Any]

        Résumé : Valide les paramètres, vérifie l'unicité du titre, génère un identifiant `FRM` et persiste une nouvelle formule d'abonnement.

        PRE : `self._formule_repo` est initialisé ; `self._auth_service` (si fourni) expose `get_current_user`.

        POST : Ajoute la formule dans `self._formule_repo` avec `matricule_admin` normalisé en majuscules et retourne sa représentation dictionnaire. En cas d'échec, aucune formule n'est ajoutée.

        Exceptions :
        - ValidationException : si `session_id` est vide/invalide, `self._auth_service` est `None`, `titre`/`prix_abonnement`/`nbr_emprunts_possible` sont invalides, ou le matricule administrateur est introuvable.
        - AuthenticationException : si la session est invalide, expirée ou inactive.
        - AbonnementAlreadyExistsException : si une formule existante porte déjà le même titre (insensible à la casse).
        - StorageException / JsonFormatException : selon l'implémentation du dépôt lors de la lecture ou de l'ajout.
        """

        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationException("L'identifiant de session est requis.")
        if self._auth_service is None:
            raise ValidationException("Le service d'authentification est requis.")

        clean_session_id = session_id.strip()
        clean_titre = self._validate_titre(titre)
        clean_prix = self._validate_prix(prix_abonnement)
        clean_nbr = self._validate_nbr_emprunts(nbr_emprunts_possible)

        admin = self._auth_service.get_current_user(clean_session_id)
        raw_matricule = getattr(admin, "matricule", None) or getattr(
            admin, "matricule_admin", None
        )
        if not isinstance(raw_matricule, str) or not raw_matricule.strip():
            raise ValidationException(
                "Le matricule de l'administrateur connecté est introuvable."
            )
        clean_admin = raw_matricule.strip().upper()

        existing_formules = self._formule_repo.list_all()
        for existing in existing_formules:
            if existing.titre.strip().lower() == clean_titre.lower():
                raise AbonnementAlreadyExistsException(
                    f"Une formule d'abonnement intitulée '{clean_titre}' existe déjà."
                )

        existing_ids = [
            str(f.id_type_abonnement) for f in existing_formules
        ]
        clean_id = next_prefixed_id("FRM", existing_ids)

        formule = Formules_Abonnement(
            id_type_abonnement=clean_id,
            titre=clean_titre,
            prix_abonnement=clean_prix,
            nbr_emprunts_possible=clean_nbr,
            matricule_admin=clean_admin,
        )
        saved = self._formule_repo.add(formule)
        return self._to_dict(saved)

    def update_formule(
        self,
        id_type_abonnement: Any,
        titre: str | None = None,
        prix_abonnement: float | None = None,
        nbr_emprunts_possible: int | None = None,
    ) -> dict[str, Any]:

        """Signature : def update_formule(self, id_type_abonnement: Any, titre: str | None = None, prix_abonnement: float | None = None, nbr_emprunts_possible: int | None = None) -> dict[str, Any]

        Résumé : Met à jour les champs non `None` d'une formule d'abonnement existante, vérifie l'unicité du titre et actualise `update_at`.

        PRE : `self._formule_repo` est initialisé et expose `get_by_id`, `list_all` et `update`.

        POST : Met à jour la formule dans `self._formule_repo` avec `update_at` positionné à `datetime.today()` et retourne sa représentation dictionnaire.

        Exceptions :
        - ValidationException : si `titre`, `prix_abonnement` ou `nbr_emprunts_possible` (lorsque non `None`) est invalide, négatif ou nul.
        - AbonnementAlreadyExistsException : si une autre formule utilise déjà le nouveau titre.
        - NotFoundException / StorageException : selon l'implémentation du dépôt lors de la lecture ou de la mise à jour.
        """

        formule = self._formule_repo.get_by_id(id_type_abonnement)

        if titre is not None:
            clean_titre = self._validate_titre(titre)
            for existing in self._formule_repo.list_all():
                if (
                    str(existing.id_type_abonnement) != str(formule.id_type_abonnement)
                    and existing.titre.strip().lower() == clean_titre.lower()
                ):
                    raise AbonnementAlreadyExistsException(
                        f"Une autre formule utilise déjà le titre '{clean_titre}'."
                    )
            formule.titre = clean_titre

        if prix_abonnement is not None:
            formule.prix_abonnement = self._validate_prix(prix_abonnement)

        if nbr_emprunts_possible is not None:
            formule.nbr_emprunts_possible = self._validate_nbr_emprunts(nbr_emprunts_possible)

        formule.update_at = datetime.today()
        updated = self._formule_repo.update(formule)
        return self._to_dict(updated)

    def list_formules(self) -> list[dict[str, Any]]:

        """Signature : def list_formules(self) -> list[dict[str, Any]]

        Résumé : Retourne toutes les formules d'abonnement sous forme de liste de dictionnaires.

        PRE : `self._formule_repo` est initialisé et expose `list_all()`.

        POST : Ne modifie rien ; retourne une liste (éventuellement vide) de dictionnaires.

        Exceptions :
        - StorageException / JsonFormatException : selon l'implémentation de `list_all()`.
        """

        return [self._to_dict(f) for f in self._formule_repo.list_all()]

    def get_formule(self, id_type_abonnement: Any) -> dict[str, Any]:

        """Signature : def get_formule(self, id_type_abonnement: Any) -> dict[str, Any]

        Résumé : Récupère et sérialise une formule d'abonnement par son identifiant.

        PRE : `self._formule_repo` est initialisé et expose `get_by_id(id_type_abonnement)`.

        POST : Ne modifie rien ; retourne le dictionnaire de la formule trouvée.

        Exceptions :
        - NotFoundException / ValidationException : si l'identifiant est introuvable ou invalide selon le dépôt.
        """
        return self._to_dict(self._formule_repo.get_by_id(id_type_abonnement))