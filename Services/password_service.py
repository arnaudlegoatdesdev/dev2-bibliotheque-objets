from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    AuthenticationException,
    InvalidPasswordException,
    JsonFormatException,
    StorageException,
    UserNotFoundException,
    ValidationException,
    AdministratorRequiredException,
)
from Repositories.user_repository import UserRepository
from Services.auth_service import AuthService
from Services.password_hasher import PasswordHasher

logger = logging.getLogger(__name__)


class PasswordService:
    """Gère la modification du mot de passe d'un utilisateur authentifié."""

    def __init__(
        self,
        repository: UserRepository,
        password_hasher: PasswordHasher | None = None,
        auth_service: AuthService | None = None,
    ) -> None:
        """Signature : def __init__(self, repository: UserRepository, password_hasher: PasswordHasher | None = None, auth_service: AuthService | None = None) -> None

        Résumé : Initialise le service de modification des mots de passe avec son dépôt, son hasher et son service d'authentification optionnel.

        PRE : Aucune contrainte préalable au-delà des contrôles de type effectués sur les paramètres.

        POST : Affecte `self._repository`, `self._password_hasher` (instancié si `None`) et `self._auth_service` ; ne modifie aucun stockage.

        Exceptions :
        - ValidationException : si `repository` n'est pas un `UserRepository`, ou si `password_hasher` / `auth_service` (lorsque non `None`) n'est pas du type attendu.
        - StorageException : si `PasswordHasher()` échoue lors de son initialisation.
        """
        if not isinstance(repository, UserRepository):
            raise ValidationException("Le dépôt utilisateur (UserRepository) est invalide.")
        if password_hasher is not None and not isinstance(password_hasher, PasswordHasher):
            raise ValidationException("Le service de hashage (PasswordHasher) est invalide.")
        if auth_service is not None and not isinstance(auth_service, AuthService):
            raise ValidationException("Le service d'authentification (AuthService) est invalide.")

        self._repository: UserRepository = repository
        self._password_hasher: PasswordHasher = (
            password_hasher if password_hasher is not None else PasswordHasher()
        )
        self._auth_service: AuthService | None = auth_service

    @property
    def repository(self) -> UserRepository:
        """Retourne le dépôt utilisateur associé."""
        return self._repository

    @property
    def password_hasher(self) -> PasswordHasher:
        """Retourne le service de hashage associé."""
        return self._password_hasher

    @property
    def auth_service(self) -> AuthService | None:
        """Retourne le service d'authentification associé s'il est configuré."""
        return self._auth_service

    def _set_updated_timestamp(self, user: Any, timestamp: datetime) -> None:
        """Met à jour `update_at` (et `updated_at` si l'attribut existe sur l'instance)."""
        user.update_at = timestamp
        if hasattr(user, "updated_at"):
            try:
                setattr(user, "updated_at", timestamp)
            except AttributeError:
                pass

    def change_password(
        self,
        session_id: str,
        current_password: str,
        new_password: str,
        confirm_password: str,
    ) -> dict[str, Any]:
        """Signature : def change_password(self, session_id: str, current_password: str, new_password: str, confirm_password: str) -> dict[str, Any]

        Résumé : Vérifie la session et le mot de passe actuel, valide la politique du nouveau mot de passe et persiste son hash salé.

        PRE : `self._repository` et `self._password_hasher` sont initialisés ; `self._auth_service` est configuré pour résoudre la session.

        POST : Remplace `user.password` par le nouveau hash, met à jour `update_at` (et `updated_at` si présent) dans `self._repository`, et retourne `{"success": True, ...}` sans exposer de secret. En cas d'échec, le dépôt n'est pas modifié.

        Exceptions :
        - AuthenticationException : si `self._auth_service` est `None`, si la session est invalide/expirée/inactive, ou si l'identifiant utilisateur est introuvable.
        - InvalidPasswordException : si `current_password` est vide/incorrect, `new_password`/`confirm_password` sont invalides ou non identiques, ou si la politique de mot de passe échoue.
        - UserNotFoundException : si l'utilisateur de la session n'existe plus dans le dépôt.
        - StorageException / JsonFormatException : en cas d'erreur de lecture, d'écriture ou de format JSON.
        """
        if self._auth_service is None:
            raise AuthenticationException(
                "Aucun service d'authentification n'est configuré pour vérifier la session."
            )

        current_user = self._auth_service.get_current_user(session_id)
        target_id = (
            current_user.get("id_user")
            if isinstance(current_user, dict)
            else getattr(current_user, "id_user", None)
        )
        if not isinstance(target_id, str) or not target_id.strip():
            raise AuthenticationException(
                "Impossible de déterminer l'identifiant de l'utilisateur connecté."
            )

        if not isinstance(current_password, str) or not current_password:
            raise InvalidPasswordException("Le mot de passe actuel est requis.")

        if not isinstance(new_password, str) or not isinstance(confirm_password, str):
            raise InvalidPasswordException(
                "Le nouveau mot de passe et sa confirmation sont requis."
            )

        if new_password != confirm_password:
            raise InvalidPasswordException(
                "La confirmation du mot de passe ne correspond pas au nouveau mot de passe."
            )

        self._password_hasher.validate_password_policy(new_password)

        user = self._repository.get_by_id(target_id.strip())

        if not self._password_hasher.verify_password(current_password, user.password):
            logger.warning(
                "Échec de modification du mot de passe : mot de passe actuel incorrect (id_user=%s).",
                user.id_user,
            )
            raise InvalidPasswordException("Le mot de passe actuel est incorrect.")

        new_hash = self._password_hasher.hash_password(new_password)
        now = datetime.now()
        user.password = new_hash
        self._set_updated_timestamp(user, now)
        self._repository.update(user)

        logger.info("Mot de passe modifié avec succès (id_user=%s).", user.id_user)

        formatted_update_at = (
            user.update_at.isoformat()
            if isinstance(user.update_at, datetime)
            else user.update_at
        )

        return {
            "success": True,
            "message": "Mot de passe modifié avec succès.",
            "id_user": user.id_user,
            "update_at": formatted_update_at,
        }

    def _record_audit_event(
            self,
            action: str,
            actor_id: str,
            target_user_id: str,
            status: str,
    ) -> None:
        """Enregistre une trace d'audit sans jamais inclure de mot de passe ni de hash."""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "action": action,
            "actor_id": actor_id,
            "target_user_id": target_user_id,
            "status": status,
        }
        if not hasattr(self, "_audit_log"):
            self._audit_log: list[dict[str, str]] = []
        self._audit_log.append(entry)
        logger.info(
            "Audit [%s] actor=%s target=%s status=%s",
            action,
            actor_id,
            target_user_id,
            status,
        )

    def get_audit_log(self) -> list[dict[str, str]]:
        """Retourne une copie de l'historique d'audit enregistré en mémoire.

        PRE :
        - Le service a été initialisé.

        POST :
        - Retourne la liste des événements d'audit sans données sensibles.

        RAISES :
        - Aucune exception levée.
        """
        if not hasattr(self, "_audit_log"):
            self._audit_log: list[dict[str, str]] = []
        return list(self._audit_log)

    def admin_reset_password(
        self,
        session_id: str,
        target_user_id: str,
        new_password: str,
    ) -> dict[str, Any]:

        """Signature : def admin_reset_password(self, session_id: str, target_user_id: str, new_password: str) -> dict[str, Any]

        Résumé : Vérifie les droits administrateur de la session, valide la politique et réinitialise le mot de passe d'un utilisateur cible.

        PRE : `self._repository` et `self._password_hasher` sont initialisés ; `self._auth_service` est configuré pour vérifier la session.

        POST : Remplace `target_user.password` par le nouveau hash, met à jour `update_at` (et `updated_at` si présent) dans `self._repository`, et retourne `{"success": True, ...}` sans exposer de secret.

        Exceptions :
        - AuthenticationException : si `self._auth_service` est `None`, session invalide/inactive, acteur introuvable, compte acteur inactif, ou rôle non administrateur.
        - ValidationException : si `target_user_id` est vide ou d'un mauvais type.
        - InvalidPasswordException : si `new_password` ne respecte pas la politique de mot de passe.
        - UserNotFoundException : si l'acteur ou l'utilisateur cible n'existe plus dans le dépôt.
        - StorageException / JsonFormatException : en cas d'erreur de lecture, d'écriture ou de format JSON.
        """

        if self._auth_service is None:
            raise AuthenticationException(
                "Aucun service d'authentification n'est configuré pour vérifier la session."
            )

        current_user = self._auth_service.get_current_user(session_id)
        actor_id = (
            current_user.get("id_user")
            if isinstance(current_user, dict)
            else getattr(current_user, "id_user", None)
        )
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise AuthenticationException(
                "Impossible de déterminer l'utilisateur connecté à partir de la session."
            )

        admin_user = self._repository.get_by_id(actor_id.strip())
        if admin_user.statut != StatutUser.ACTIF:
            raise AuthenticationException("Ce compte administrateur n'est pas actif.")

        admin_role = (
            admin_user.role.value
            if hasattr(admin_user.role, "value")
            else str(admin_user.role)
        ).lower()
        if admin_role != "administrateur":
            raise AuthenticationException(
                "Accès refusé : seuls les administrateurs peuvent réinitialiser un mot de passe."
            )

        if not isinstance(target_user_id, str) or not target_user_id.strip():
            raise ValidationException("Aucun utilisateur sélectionné.")

        self._password_hasher.validate_password_policy(new_password)

        target_user = self._repository.get_by_id(target_user_id.strip())
        target_user.password = self._password_hasher.hash_password(new_password)
        self._set_updated_timestamp(target_user, datetime.now())
        self._repository.update(target_user)

        logger.info(
            "Mot de passe réinitialisé (admin=%s, cible=%s).",
            admin_user.id_user,
            target_user.id_user,
        )

        formatted_update_at = (
            target_user.update_at.isoformat()
            if isinstance(target_user.update_at, datetime)
            else target_user.update_at
        )

        return {
            "success": True,
            "message": "Mot de passe réinitialisé avec succès.",
            "id_user": target_user.id_user,
            "update_at": formatted_update_at,
        }