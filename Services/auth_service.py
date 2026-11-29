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
        """Initialise le service d'authentification.

        PRE :
        - `repository` est une instance valide de `UserRepository`.
        - `password_hasher`, s'il est fourni, est une instance valide de `PasswordHasher`.

        POST :
        - Le service est initialisé avec un registre vide de sessions actives.

        RAISES :
        - ValidationException : si `repository` ou `password_hasher` est invalide.
        - StorageException : si `PasswordHasher` ne peut pas s'initialiser.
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
        """Détermine le rôle effectif d'un utilisateur selon sa classe ou son attribut `role`.

        PRE :
        - `user` est une instance de `User` (ou sous-classe).

        POST :
        - Retourne la valeur textuelle du rôle (`"administrateur"`, `"bénévole"` ou `"utilisateur"`).

        RAISES :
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
        """Retourne l'entité `User` associée à une session active via son `session_id`.

        PRE :
        - `session_id` est une chaîne non vide correspondant à une session active.

        POST :
        - Retourne l'utilisateur (`User`) lié à `session_id` depuis `self._repository`.

        RAISES :
        - AuthenticationException : si `session_id` est vide, inexistant ou si l'utilisateur
          n'existe plus / n'est plus actif.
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
        """Indique si l'utilisateur possède le rôle administrateur.

        PRE :
        - `user` est une instance de `User` (ou sous-classe).

        POST :
        - Retourne `True` uniquement si l'utilisateur a le rôle administrateur, sinon `False`.

        RAISES :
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
        """Authentifie un utilisateur avec son adresse e-mail et son mot de passe.

        PRE :
        - `email` et `password` sont fournis sous forme de chaînes non vides.
        - Le fichier JSON des utilisateurs est accessible et valide.

        POST :
        - Si les identifiants sont valides et le compte actif, une session est ouverte
          et les informations de l'utilisateur (sans `password` ni hash) sont retournées.
        - Aucune session n'est créée en cas d'échec.

        RAISES :
        - AuthenticationException : si l'e-mail est vide, le mot de passe est vide,
          l'utilisateur n'existe pas, le mot de passe est incorrect ou le compte est inactif.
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
        """Ferme une session authentifiée existante.

        PRE :
        - `session_id` est une chaîne non vide.

        POST :
        - La session associée à `session_id` est supprimée si elle existait.

        RAISES :
        - ValidationException : si `session_id` est vide.
        """
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValidationException("L'identifiant de session est requis.")
        self._active_sessions.pop(session_id, None)

    def get_authenticated_user(self, session_id: str) -> User:
        """Récupère l'objet `User` correspondant à une session authentifiée valide.

        PRE :
        - `session_id` correspond à une session active ouverte via `login(...)`.
        - L'utilisateur lié existe toujours et a le statut `StatutUser.ACTIF`.

        POST :
        - Retourne l'instance `User` fraîchement chargée depuis le dépôt.

        RAISES :
        - AuthenticationException : si la session est absente, invalide ou si le compte est inactif.
        - UserNotFoundException : si l'utilisateur lié n'existe plus dans le stockage.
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
        """Vérifie qu'une session est authentifiée et appartient à un administrateur.

        PRE :
        - `session_id` correspond à une session active authentifiée.
        - L'utilisateur authentifié possède le rôle administrateur (`RoleUser.ADMINISTRATEUR`).

        POST :
        - Retourne l'instance `User` (administrateur) authentifiée et vérifiée.

        RAISES :
        - AuthenticationException : si la session n'est pas authentifiée.
        - AuthorizationException : si l'utilisateur authentifié n'est pas administrateur.
        - UserNotFoundException : si l'utilisateur lié n'existe plus.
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