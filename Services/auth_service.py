from __future__ import annotations

import logging
import secrets
from typing import Any

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    AuthenticationException,
    AuthorizationException,
    InvalidPasswordException,
    JsonFormatException,
    StorageException,
    UserNotFoundException,
    ValidationException,
)
from Models.Administrateur import Administrateur
from Models.Benevole import Benevole
from Models.User import User
from Repositories.user_repository import UserRepository
from Services.password_hasher import PasswordHasher

logger = logging.getLogger(__name__)


class AuthService:
    """Gère l'authentification des utilisateurs, les sessions actives et la distinction des rôles."""

    def __init__(
        self,
        repository: UserRepository,
        password_hasher: PasswordHasher | None = None,
    ) -> None:
        """Signature : def __init__(self, repository: UserRepository, password_hasher: PasswordHasher | None = None) -> None

        Résumé : Initialise le service d'authentification et le registre vide des sessions actives.

        PRE : Le dépôt utilisateur et, si fourni, le service de hashage sont instanciés ; les écarts de type sont contrôlés.

        POST : Initialise `self._repository`, `self._password_hasher` et un dictionnaire vide `self._active_sessions`.

        Exceptions :
        - ValidationException : si `repository` n'est pas une instance de `UserRepository` ou si `password_hasher` (non `None`) n'est pas une instance de `PasswordHasher`.
        - StorageException : si `PasswordHasher()` échoue lors de son initialisation.

        """
        if not isinstance(repository, UserRepository):
            raise ValidationException("Le dépôt utilisateur (UserRepository) est invalide.")
        if password_hasher is not None and not isinstance(password_hasher, PasswordHasher):
            raise ValidationException("Le service de hashage (PasswordHasher) est invalide.")

        self._repository: UserRepository = repository
        self._password_hasher: PasswordHasher = (
            password_hasher if password_hasher is not None else PasswordHasher()
        )
        # Associe un identifiant de session à l'identifiant utilisateur authentifié
        self._active_sessions: dict[str, str] = {}

    @property
    def repository(self) -> UserRepository:
        """Retourne le dépôt utilisateur associé."""
        return self._repository

    @property
    def password_hasher(self) -> PasswordHasher:
        """Retourne le service de hashage associé."""
        return self._password_hasher

    def get_role(self, user: User) -> str:
        """Signature : def get_role(self, user: User) -> str

        Résumé : Détermine le rôle effectif d'un utilisateur selon sa classe ou son attribut `role`.

        PRE : Aucune contrainte préalable au-delà du contrôle du type de `user`.

        POST : Ne modifie rien ; retourne `"administrateur"`, `"bénévole"` ou `"utilisateur"`.

        Exceptions :
        - ValidationException : si `user` n'est pas une instance de `User`.
        """
        if not isinstance(user, User):
            raise ValidationException("L'objet utilisateur est invalide.")

        role_attr = getattr(user, "role", None)
        if isinstance(role_attr, RoleUser):
            return role_attr.value
        if isinstance(user, Administrateur):
            return RoleUser.ADMINISTRATEUR.value
        if isinstance(user, Benevole):
            return RoleUser.BENEVOLE.value
        return "utilisateur"

    def get_current_user(self, session_id: str) -> User:
        """Signature : def get_current_user(self, session_id: str) -> User

        Résumé : Résout et retourne l'entité `User` active associée à `session_id`.

        PRE : `self._repository` et `self._active_sessions` sont initialisés.

        POST : Ne modifie pas le dépôt ; si la session est valide et l'utilisateur `ACTIF`, retourne `User`. Si l'utilisateur est introuvable ou inactif, retire `session_id.strip()` de `self._active_sessions` avant de lever.

        Exceptions :
        - AuthenticationException : si `session_id` est vide/mauvais type, inexistant, expiré, ou si l'utilisateur est introuvable ou non actif.
        """
        if not isinstance(session_id, str) or not session_id.strip():
            raise AuthenticationException(
                "L'identifiant de session (session_id) est requis."
            )

        clean_session_id = session_id.strip()
        user_id = self._active_sessions.get(clean_session_id)
        if not user_id:
            raise AuthenticationException(
                "Session invalide, inexistante ou expirée."
            )

        try:
            user = self._repository.get_by_id(user_id)
        except UserNotFoundException as exc:
            self._active_sessions.pop(clean_session_id, None)
            raise AuthenticationException(
                "L'utilisateur lié à cette session est introuvable."
            ) from exc

        if user.statut != StatutUser.ACTIF:
            self._active_sessions.pop(clean_session_id, None)
            raise AuthenticationException("Ce compte utilisateur n'est pas actif.")

        return user

    def is_administrator(self, user: User) -> bool:
        """Signature : def is_administrator(self, user: User) -> bool

        Résumé : Indique si l'utilisateur possède le rôle administrateur.

        PRE : Aucune contrainte préalable au-delà du contrôle délégué à `get_role`.

        POST : Ne modifie rien ; retourne `True` si le rôle vaut `"administrateur"`, sinon `False`.

        Exceptions :
        - ValidationException : si `user` n'est pas une instance de `User`.
        """
        return self.get_role(user) == RoleUser.ADMINISTRATEUR.value

    def _build_authenticated_payload(self, user: User, session_id: str) -> dict[str, Any]:
        """Construit les données utilisateur authentifié sans exposer `password` ni son hash."""
        role_value = self.get_role(user)
        user_data: dict[str, Any] = {
            "id_user": user.id_user,
            "nom": user.nom,
            "prenom": user.prenom,
            "date_naissance": user.date_naissance,
            "email": user.email,
            "telephone": user.telephone,
            "image": user.image,
            "statut": user.statut,
            "role": role_value,
            "is_admin": role_value == RoleUser.ADMINISTRATEUR.value,
            "create_at": user.create_at,
            "update_at": user.update_at,
        }
        if isinstance(user, (Administrateur, Benevole)):
            user_data["matricule"] = user.matricule

        return {
            "authenticated": True,
            "session_id": session_id,
            "role": role_value,
            "is_admin": role_value == RoleUser.ADMINISTRATEUR.value,
            "user": user_data,
        }

    def login(self, email: str, password: str) -> dict[str, Any]:
        """Signature : def login(self, email: str, password: str) -> dict[str, Any]

        Résumé : Authentifie un utilisateur par e-mail et mot de passe, ouvre une session en mémoire et retourne ses données sans secret.

        PRE : `self._repository` et `self._password_hasher` sont initialisés ; le dépôt JSON est accessible.

        POST : Si les identifiants sont valides et le compte `ACTIF`, ajoute `session_id -> user.id_user` dans `self._active_sessions` et retourne le payload authentifié. En cas d'échec, `self._active_sessions` n'est pas modifiée.

        Exceptions :
        - AuthenticationException : si `email` ou `password` est vide/mauvais type, si l'utilisateur est introuvable, inactif, ou si la vérification du mot de passe/hash échoue.
        - StorageException : en cas d'erreur de lecture JSON ou de moteur de hashage.
        - JsonFormatException : si le fichier JSON est vide ou mal formaté.
        """
        if not isinstance(email, str) or not email.strip():
            raise AuthenticationException("Adresse e-mail ou mot de passe incorrect.")
        if not isinstance(password, str) or not password:
            raise AuthenticationException("Adresse e-mail ou mot de passe incorrect.")

        normalized_email = email.strip().lower()

        try:
            user = self._repository.get_by_email(normalized_email)
        except UserNotFoundException as exc:
            logger.warning("Tentative de connexion échouée pour un e-mail inconnu.")
            raise AuthenticationException("Adresse e-mail ou mot de passe incorrect.") from exc

        if user.statut != StatutUser.ACTIF:
            logger.warning(
                "Tentative de connexion refusée pour un compte non actif (id_user=%s).",
                user.id_user,
            )
            raise AuthenticationException("Ce compte utilisateur n'est pas actif.")

        try:
            is_valid_password = self._password_hasher.verify_password(password, user.password)
        except InvalidPasswordException as exc:
            logger.warning(
                "Mot de passe ou hash invalide lors de la connexion (id_user=%s).",
                user.id_user,
            )
            raise AuthenticationException("Adresse e-mail ou mot de passe incorrect.") from exc

        if not is_valid_password:
            logger.warning(
                "Échec de vérification du mot de passe (id_user=%s).",
                user.id_user,
            )
            raise AuthenticationException("Adresse e-mail ou mot de passe incorrect.")

        session_id = secrets.token_urlsafe(24)
        self._active_sessions[session_id] = user.id_user
        logger.info("Connexion réussie (id_user=%s, role=%s).", user.id_user, self.get_role(user))

        return self._build_authenticated_payload(user, session_id)

    def logout(self, session_id: str) -> None:
        """Signature : def logout(self, session_id: str) -> None

        Résumé : Ferme une session authentifiée existante en la retirant du registre actif.

        PRE : `self._active_sessions` est initialisé.

        POST : Supprime `session_id` de `self._active_sessions` s'il y figurait ; ne modifie pas le dépôt utilisateur.

        Exceptions :
        - ValidationException : si `session_id` n'est pas une chaîne non vide.
        """
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationException("L'identifiant de session est requis.")
        self._active_sessions.pop(session_id, None)

    def get_authenticated_user(self, session_id: str) -> User:
        """Signature : def get_authenticated_user(self, session_id: str) -> User

        Résumé : Récupère l'entité `User` fraîchement chargée depuis le dépôt pour une session authentifiée.

        PRE : `self._repository` et `self._active_sessions` sont initialisés.

        POST : Si `session_id` est présent dans `self._active_sessions` et l'utilisateur est `ACTIF`, retourne `User`. Si l'utilisateur n'est plus actif, supprime `session_id` de `self._active_sessions` avant de lever.

        Exceptions :
        - AuthenticationException : si `session_id` est vide/mauvais type, absent/expiré de `self._active_sessions`, ou si le compte n'est pas actif.
        - UserNotFoundException : si l'utilisateur lié n'existe plus dans le dépôt.
        - StorageException : en cas d'erreur de lecture JSON.
        - JsonFormatException : si le fichier JSON est mal formaté.
        """
        if not isinstance(session_id, str) or not session_id.strip():
            raise AuthenticationException("Session non authentifiée.")

        user_id = self._active_sessions.get(session_id)
        if not user_id:
            raise AuthenticationException("Session invalide ou expirée.")

        user = self._repository.get_by_id(user_id)
        if user.statut != StatutUser.ACTIF:
            self._active_sessions.pop(session_id, None)
            raise AuthenticationException("Ce compte utilisateur n'est pas actif.")

        return user

    def require_administrator(self, session_id: str) -> User:
        """Signature : def require_administrator(self, session_id: str) -> User

        Résumé : Vérifie qu'une session appartient à un administrateur actif et retourne son entité `User`.

        PRE : `self._repository` et `self._active_sessions` sont initialisés.

        POST : Ne modifie pas l'état des sessions (sauf purge d'un compte inactif via `get_authenticated_user`) ; retourne l'administrateur authentifié.

        Exceptions :
        - AuthenticationException : si la session est absente, invalide, expirée ou inactive.
        - AuthorizationException : si l'utilisateur authentifié n'a pas le rôle administrateur.
        - UserNotFoundException : si l'utilisateur lié n'existe plus dans le dépôt.
        - StorageException : en cas d'erreur de lecture JSON.
        - JsonFormatException : si le fichier JSON est mal formaté.
        """
        user = self.get_authenticated_user(session_id)
        if not self.is_administrator(user):
            logger.warning(
                "Accès administrateur refusé pour l'utilisateur authentifié (id_user=%s).",
                user.id_user,
            )
            raise AuthorizationException(
                "Accès refusé : les droits administrateur sont requis."
            )
        return user