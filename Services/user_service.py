from __future__ import annotations

import logging
import re
import uuid
from datetime import date, datetime
from typing import Any

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    UserAlreadyExistsException,
    ValidationException, UserNotFoundException, AuthenticationException, AdministratorRequiredException,
)
from Models.Administrateur import Administrateur
from Models.Benevole import Benevole
from Models.User import User
from Repositories.user_repository import UserRepository
from Services.password_hasher import PasswordHasher

logger = logging.getLogger(__name__)

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _serialize_user_detail(user: Any) -> dict[str, Any]:
    """Construit une vue détaillée et sûre (sans mot de passe ni hash) d'un utilisateur."""
    role_value = (
        user.role.value
        if isinstance(user.role, RoleUser)
        else str(user.role)
    )
    statut_value = (
        user.statut.value
        if isinstance(user.statut, StatutUser)
        else user.statut
    )
    date_naissance_str = (
        user.date_naissance.isoformat()
        if hasattr(user.date_naissance, "isoformat")
        else str(user.date_naissance)
    )
    create_at_str = (
        user.create_at.isoformat()
        if hasattr(user.create_at, "isoformat")
        else str(user.create_at)
    )
    update_at_str = (
        user.update_at.isoformat()
        if hasattr(user.update_at, "isoformat")
        else str(user.update_at)
    )

    detail: dict[str, Any] = {
        "id_user": user.id_user,
        "matricule": getattr(user, "matricule", None),
        "nom": user.nom,
        "prenom": user.prenom,
        "date_naissance": date_naissance_str,
        "email": user.email,
        "telephone": user.telephone,
        "image": user.image,
        "role": role_value,
        "statut": statut_value,
        "create_at": create_at_str,
        "update_at": update_at_str,
    }
    return detail
class UserService:

    def __init__(
        self,
        repository: UserRepository,
        password_hasher: PasswordHasher | None = None,
    ) -> None:
        """Signature : def __init__(self, repository: UserRepository, password_hasher: PasswordHasher | None = None) -> None
        Résumé : Initialise le service utilisateur avec son dépôt et son service de hashage (EF-USR-INIT — à adapter).
        PRE : Aucune contrainte préalable au-delà des contrôles de type effectués sur `repository` et `password_hasher`.
        POST : Affecte `self._repository` et `self._password_hasher` (instancié si `None`) ; ne modifie aucun stockage.
        Exceptions :
        - ValidationException : si `repository` n'est pas un `UserRepository` ou si `password_hasher` (lorsque non `None`) n'est pas un `PasswordHasher`.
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

    @property
    def repository(self) -> UserRepository:
        """Retourne le dépôt utilisateur associé."""
        return self._repository

    @property
    def password_hasher(self) -> PasswordHasher:
        """Retourne le service de hashage associé."""
        return self._password_hasher

    def _validate_non_empty_text(self, value: Any, field_label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValidationException(f"Le champ '{field_label}' est obligatoire.")
        return value.strip()

    def _validate_email(self, email: Any) -> str:
        cleaned = self._validate_non_empty_text(email, "email").lower()
        if not _EMAIL_PATTERN.match(cleaned):
            raise ValidationException("L'adresse e-mail fournie n'est pas valide.")
        return cleaned

    def _validate_date_naissance(self, date_naissance: Any) -> date:
        if isinstance(date_naissance, datetime):
            return date_naissance.date()
        if isinstance(date_naissance, date):
            return date_naissance
        if isinstance(date_naissance, str) and date_naissance.strip():
            try:
                return date.fromisoformat(date_naissance.strip())
            except ValueError as exc:
                raise ValidationException(
                    "La date de naissance doit être une date valide (format AAAA-MM-JJ)."
                ) from exc
        raise ValidationException("La date de naissance est obligatoire et doit être valide.")

    import re
    from typing import Any

    import re
    from typing import Any

    def _validate_telephone(self, telephone: Any) -> str:
        if isinstance(telephone, bool):
            raise ValidationException("Le numéro de téléphone est invalide.")
        if isinstance(telephone, int):
            telephone = str(telephone)
        if not isinstance(telephone, str) or not telephone.strip():
            raise ValidationException("Le numéro de téléphone est obligatoire.")
        # Suppression des espaces et séparateurs
        cleaned = re.sub(r"[\s\-\.\(\)]", "", telephone.strip())
        # Normalisation de l'indicatif belge
        if cleaned.startswith("+32"):
            cleaned = "0" + cleaned[3:]
        elif cleaned.startswith("0032"):
            cleaned = "0" + cleaned[4:]
        # Validation du numéro belge
        pattern = r"^0(?:[1-9]\d{7,8})$"
        if not re.fullmatch(pattern, cleaned):
            raise ValidationException(
                "Le numéro de téléphone doit respecter le format belge."
            )
        return cleaned

    def _validate_image(self, image: Any) -> str:
        return self._validate_non_empty_text(image, "image")

    def _generate_unique_id(self) -> str:
        existing_ids = {user.id_user for user in self._repository.list_users()}
        while True:
            candidate = str(uuid.uuid4())
            if candidate not in existing_ids:
                return candidate

    def _build_user_instance(
        self,
        id_user: str,
        nom: str,
        prenom: str,
        date_naissance: date,
        email: str,
        password_hash: str,
        telephone: Any,
        image: str,
        role: RoleUser | None = None,
        matricule: Any = None,
    ) -> User:

        if role is None:
            return User(
                id_user,
                nom,
                prenom,
                date_naissance,
                email,
                password_hash,
                telephone,
                image,
            )

        if not isinstance(role, RoleUser):
            raise ValidationException("Le rôle utilisateur fourni n'est pas valide.")

        if matricule is None or (isinstance(matricule, str) and not matricule.strip()):
            raise ValidationException(
                "Le matricule est obligatoire pour un administrateur ou un bénévole."
            )

        if role == RoleUser.ADMINISTRATEUR:
            generated_matricule = (
                matricule.strip()
                if isinstance(matricule, str) and matricule.strip()
                else self._generate_matricule(RoleUser.ADMINISTRATEUR)
            )
            return Administrateur(
                generated_matricule,
                id_user,
                nom,
                prenom,
                date_naissance,
                email,
                password_hash,
                telephone,
                image,
            )

        if role == RoleUser.BENEVOLE:
            generated_matricule = (
                matricule.strip()
                if isinstance(matricule, str) and matricule.strip()
                else self._generate_matricule(RoleUser.BENEVOLE)
            )
            return Benevole(
                generated_matricule,
                id_user,
                nom,
                prenom,
                date_naissance,
                email,
                password_hash,
                telephone,
                image,
            )

        raise ValidationException("Le rôle utilisateur fourni n'est pas pris en charge.")

    def _to_public_profile(self, user: User) -> dict[str, Any]:
        """Construit une représentation utilisateur sans exposer `password` ni son hash."""
        profile: dict[str, Any] = {
            "id_user": user.id_user,
            "nom": user.nom,
            "prenom": user.prenom,
            "date_naissance": user.date_naissance,
            "email": user.email,
            "telephone": user.telephone,
            "image": user.image,
            "statut": user.statut,
            "create_at": user.create_at,
            "update_at": user.update_at,
        }
        if isinstance(user, (Administrateur, Benevole)):
            profile["role"] = user.role
            profile["matricule"] = user.matricule
        return profile

    def list_users_detailed(self) -> list[dict[str, Any]]:
        """Signature : def list_users_detailed(self) -> list[dict[str, Any]]
        Résumé : Retourne la liste détaillée de tous les utilisateurs enregistrés sans exposer mot de passe ni hash .
        PRE : `self._repository` est initialisé et expose `list_users()`.
        POST : Ne modifie rien ; retourne une liste de dictionnaires sérialisés.
        Exceptions :
        - JsonFormatException / StorageException : en cas d'erreur de lecture ou de format JSON.
        """
        users = self._repository.list_users()
        return [_serialize_user_detail(user) for user in users]

    def search_users(
        self,
        nom: str | None = None,
        matricule: str | None = None,
    ) -> list[dict[str, Any]]:
        """Signature : def search_users(self, nom: str | None = None, matricule: str | None = None) -> list[dict[str, Any]]
        Résumé : Recherche des utilisateurs par sous-chaîne de nom et/ou matricule (insensible à la casse).
        PRE : `self._repository` est initialisé ; au moins `nom` ou `matricule` est non vide après `.strip()`.
        POST : Ne modifie rien ; retourne une liste de dictionnaires détaillés correspondants sans mot de passe ni hash.
        Exceptions :
        - ValidationException : si ni `nom` ni `matricule` n'est renseigné.
        - JsonFormatException / StorageException : en cas d'erreur d'accès ou de lecture du dépôt.
        """
        normalized_nom = nom.strip().lower() if nom else ""
        normalized_matricule = matricule.strip().lower() if matricule else ""

        if not normalized_nom and not normalized_matricule:
            raise ValidationException(
                "Veuillez renseigner au moins un nom ou un matricule pour la recherche."
            )

        users = self._repository.list_users()
        matches: list[dict[str, Any]] = []

        for user in users:
            user_nom = str(getattr(user, "nom", "")).strip().lower()
            user_matricule = str(getattr(user, "matricule", "") or "").strip().lower()

            nom_ok = not normalized_nom or (normalized_nom in user_nom)
            matricule_ok = not normalized_matricule or (
                normalized_matricule == user_matricule or normalized_matricule in user_matricule
            )

            if nom_ok and matricule_ok:
                matches.append(_serialize_user_detail(user))

        return matches

    def create_user(
        self,
        nom: str,
        prenom: str,
        date_naissance: date | str,
        email: str,
        password: str,
        telephone: int | str,
        image: str | None = None,
        role: RoleUser | None = None,
    ) -> dict[str, Any]:
        """Signature : def create_user(self, nom: str, prenom: str, date_naissance: date | str, email: str, password: str, telephone: int | str, image: str | None = None, role: RoleUser | None = None) -> dict[str, Any]
        Résumé : Valide les champs, hache le mot de passe, vérifie l'unicité de l'e-mail, crée l'utilisateur et le persiste.
        PRE : `self._repository` et `self._password_hasher` sont initialisés.
        POST : Ajoute le nouvel utilisateur dans `self._repository` avec mot de passe haché et retourne `{"success": True, "message": ..., "user": ...}` sans secret.
        Exceptions :
        - ValidationException : si un champ obligatoire, la date, l'e-mail, le téléphone, l'image ou le rôle est invalide.
        - InvalidPasswordException : si `password` ne respecte pas la politique de sécurité.
        - UserAlreadyExistsException : si un compte utilise déjà `email`.
        - UserNotFoundException / StorageException / JsonFormatException : selon l'accès au dépôt.
        """
        validated_nom = self._validate_non_empty_text(nom, "nom")
        validated_prenom = self._validate_non_empty_text(prenom, "prenom")
        validated_dob = self._validate_date_naissance(date_naissance)
        validated_email = self._validate_email(email)
        validated_telephone = self._validate_telephone(telephone)

        validated_image = (
            self._validate_image(image) if image and image.strip() else None
        )

        password_hash = self._password_hasher.hash_password(password)

        try:
            self._repository.get_by_email(validated_email)
        except UserNotFoundException:
            pass
        else:
            raise UserAlreadyExistsException(
                "Un compte utilisant cette adresse e-mail existe déjà."
            )

        unique_id = self._generate_unique_id()

        user = self._build_user_instance(
            id_user=unique_id,
            nom=validated_nom,
            prenom=validated_prenom,
            date_naissance=validated_dob,
            email=validated_email,
            password_hash=password_hash,
            telephone=validated_telephone,
            image=validated_image,
            role=role,
            matricule=self._generate_matricule(role)
            if role in (RoleUser.ADMINISTRATEUR, RoleUser.BENEVOLE)
            else None,
        )

        self._repository.add(user)

        logger.info(
            "Utilisateur créé avec succès (id_user=%s).",
            user.id_user
        )

        return {
            "success": True,
            "message": "Utilisateur créé avec succès.",
            "user": self._to_public_profile(user),
        }

    def _generate_matricule(self, role: RoleUser) -> str:
        """Signature : def _generate_matricule(self, role: RoleUser) -> str
        Résumé : Génère un matricule unique de la forme `ADM-AAAA-NNNN` ou `BEN-AAAA-NNNN`.
        PRE : `self._repository` est initialisé et expose `list_users()`.
        POST : Ne modifie pas le dépôt ; retourne un matricule non encore attribué.
        Exceptions :
        - ValidationException : si `role` n'est ni `ADMINISTRATEUR` ni `BENEVOLE`.
        - StorageException / JsonFormatException : en cas d'erreur de lecture du dépôt.
        """
        prefix_map: dict[RoleUser, str] = {
            RoleUser.ADMINISTRATEUR: "ADM",
            RoleUser.BENEVOLE: "BEN",
        }
        prefix = prefix_map.get(role)
        if prefix is None:
            raise ValidationException(
                "Impossible de générer un matricule pour ce rôle utilisateur."
            )

        year = datetime.now().year
        existing_matricules: set[str] = set()
        for existing_user in self._repository.list_users():
            if isinstance(existing_user, (Administrateur, Benevole)) and existing_user.matricule:
                existing_matricules.add(str(existing_user.matricule).strip().upper())

        sequence = 1
        while True:
            candidate = f"{prefix}-{year}-{sequence:04d}"
            if candidate not in existing_matricules:
                return candidate
            sequence += 1

    _EDITABLE_FIELDS = frozenset({"telephone", "image"})
    _PROTECTED_FIELDS = frozenset(
        {
            "id_user",
            "nom",
            "prenom",
            "date_naissance",
            "email",
            "role",
            "matricule",
            "password",
            "statut",
            "create_at",
            "update_at",
            "updated_at",
        }
    )

    def _validate_update_payload(self, updates: dict[str, Any]) -> dict[str, Any]:
        """Signature : def _validate_update_payload(self, updates: dict[str, Any]) -> dict[str, Any]
        Résumé : Valide et filtre un dictionnaire de modification afin de n'autoriser que `telephone` et `image`.
        PRE : Aucune contrainte préalable au-delà du contrôle de `updates`.
        POST : Ne modifie rien ; retourne un dictionnaire contenant uniquement les champs validés.
        Exceptions :
        - ValidationException : si `updates` n'est pas un dictionnaire non vide, contient un champ interdit ou une valeur invalide.
        """
        if not isinstance(updates, dict) or not updates:
            raise ValidationException(
                "Aucune donnée de modification valide n'a été fournie."
            )

        forbidden_or_unknown = [
            key for key in updates if key not in self._EDITABLE_FIELDS
        ]
        if forbidden_or_unknown:
            raise ValidationException(
                "Modification refusée : seuls le numéro de téléphone et l'image sont modifiables."
            )

        validated: dict[str, Any] = {}
        if "telephone" in updates:
            validated["telephone"] = self._validate_telephone(updates["telephone"])
        if "image" in updates:
            validated["image"] = self._validate_image(updates["image"])

        return validated

    def set_user_status_by_matricule(
        self,
        matricule: str,
        statut: StatutUser | str,
        admin_id: str | None = None,
        session_id: str | None = None,
        auth_service: Any | None = None,
    ) -> dict[str, Any]:
        """Signature : def set_user_status_by_matricule(self, matricule: str, statut: StatutUser | str, admin_id: str | None = None, session_id: str | None = None, auth_service: Any | None = None) -> dict[str, Any]
        Résumé : Résout l'utilisateur par matricule puis délègue la mise à jour de son statut (`ACTIF` ou `INACTIF`) à `set_user_status`.
        PRE : `self._repository` est initialisé et expose `list_users()`.
        POST : Met à jour et persiste le statut de l'utilisateur ciblé (et révoque ses sessions si `INACTIF` et `auth_service` le supporte).
        Exceptions :
        - ValidationException : si `matricule`, l'identifiant interne ou `statut` est vide/invalide.
        - UserNotFoundException : si aucun utilisateur ne correspond à `matricule`.
        - AuthenticationException / AdministratorRequiredException : si les contrôles de session/rôle via `auth_service` échouent.
        - ApplicationException : en cas d'erreur d'accès ou d'écriture du dépôt.
        """
        clean_matricule = str(matricule or "").strip()
        if not clean_matricule:
            raise ValidationException("Le matricule de l'utilisateur est obligatoire.")

        target_matricule_lower = clean_matricule.lower()
        users = self._repository.list_users()
        matched_user = next(
            (
                user
                for user in users
                if str(getattr(user, "matricule", "") or "").strip().lower()
                == target_matricule_lower
            ),
            None,
        )

        if matched_user is None:
            raise UserNotFoundException(
                f"Aucun utilisateur trouvé avec le matricule : {clean_matricule}."
            )

        target_id = getattr(matched_user, "id_user", None)
        if not target_id:
            raise ValidationException("L'identifiant interne de l'utilisateur est introuvable.")

        return self.set_user_status(
            id_user=str(target_id),
            statut=statut,
            admin_id=admin_id,
            session_id=session_id,
            auth_service=auth_service,
        )

    def set_user_status(
        self,
        id_user: str,
        statut: StatutUser | str,
        admin_id: str | None = None,
        session_id: str | None = None,
        auth_service: Any | None = None,
    ) -> dict[str, Any]:
        """Signature : def set_user_status(self, id_user: str, statut: StatutUser | str, admin_id: str | None = None, session_id: str | None = None, auth_service: Any | None = None) -> dict[str, Any]
        Résumé : Active ou désactive un utilisateur (`ACTIF` ou `INACTIF`), vérifie éventuellement les droits administrateur et révoque ses sessions si désactivé.
        PRE : `self._repository` est initialisé ; si `auth_service` est fourni, il expose les méthodes de vérification de session utilisées.
        POST : Met à jour `statut` et `update_at` dans `self._repository`, révoque les sessions actives si `INACTIF`, et retourne `{"success": True, "message": ..., "user": ...}`.
        Exceptions :
        - ValidationException : si `id_user` ou `statut` est vide/invalide.
        - AuthenticationException : si `auth_service` est fourni et la session/administrateur est invalide ou inactive.
        - AdministratorRequiredException : si l'acteur n'a pas le rôle `RoleUser.ADMINISTRATEUR`.
        - UserNotFoundException / ApplicationException : si l'utilisateur cible ou l'administrateur est introuvable ou en cas d'erreur de stockage.
        """
        clean_id = str(id_user or "").strip()
        if not clean_id:
            raise ValidationException("L'identifiant utilisateur (id_user) est obligatoire.")

        if isinstance(statut, StatutUser):
            target_status = statut
        else:
            raw_status = str(statut or "").strip().upper()
            try:
                target_status = StatutUser[raw_status]
            except KeyError:
                try:
                    target_status = StatutUser(raw_status)
                except ValueError as exc:
                    raise ValidationException(
                        "Statut invalide : utilisez ACTIF ou INACTIF."
                    ) from exc

        if auth_service is not None:
            clean_admin_id = str(admin_id or "").strip()
            if not clean_admin_id or not session_id:
                raise AuthenticationException(
                    "Une session administrateur active est requise pour modifier le statut."
                )
            if hasattr(auth_service, "is_session_active") and not auth_service.is_session_active(session_id):
                raise AuthenticationException(
                    "Session invalide ou expirée pour modifier le statut."
                )
            if hasattr(auth_service, "get_session"):
                session_info = auth_service.get_session(session_id)
                if session_info and session_info.get("id_user") != clean_admin_id:
                    raise AuthenticationException(
                        "La session active ne correspond pas à l'administrateur indiqué."
                    )
            admin_user = self._repository.get_by_id(clean_admin_id)
            if getattr(admin_user, "role", None) != RoleUser.ADMINISTRATEUR:
                raise AdministratorRequiredException(
                    "Seul un administrateur peut activer ou désactiver un utilisateur."
                )

        user = self._repository.get_by_id(clean_id)
        user.statut = target_status
        self._set_updated_timestamp(user, datetime.now())
        self._repository.update(user)

        if (
            target_status == StatutUser.INACTIF
            and auth_service is not None
            and hasattr(auth_service, "revoke_user_sessions")
        ):
            auth_service.revoke_user_sessions(clean_id)

        action_label = "activé" if target_status == StatutUser.ACTIF else "désactivé"
        return {
            "success": True,
            "message": f"Utilisateur {action_label} avec succès.",
            "user": _serialize_user_detail(user),
        }

    def update_user_profile(
        self,
        id_user: str,
        telephone: str | None = None,
        image: str | None = None,
        session_id: str | None = None,
        auth_service: Any | None = None,
    ) -> dict[str, Any]:
        """Signature : def update_user_profile(self, id_user: str, telephone: str | None = None, image: str | None = None, session_id: str | None = None, auth_service: Any | None = None) -> dict[str, Any]
        Résumé : Met à jour le téléphone et/ou l'image d'un utilisateur après contrôle d'autorisation optionnel et persiste en dépôt.
        PRE : `self._repository` est initialisé ; si `auth_service` est fourni, il expose `get_current_user(session_id)`.
        POST : Met à jour `telephone` (si non `None` et non vide), `image` (si non `None`, `None` si vide) et `update_at` dans `self._repository`, puis retourne `{"success": True, ...}`.
        Exceptions :
        - ValidationException : si `id_user` est vide/invalide ou si `telephone` fourni est vide après `.strip()`.
        - AuthenticationException : si l'acteur est inactif ou n'a pas les droits pour modifier un autre utilisateur.
        - UserNotFoundException / StorageException : si l'acteur ou l'utilisateur cible est introuvable ou en cas d'erreur de stockage.
        """
        if not isinstance(id_user, str) or not id_user.strip():
            raise ValidationException("L'identifiant utilisateur est requis.")

        if auth_service is not None:
            current_user = auth_service.get_current_user(session_id)
            actor_id = (
                current_user.get("id_user")
                if isinstance(current_user, dict)
                else getattr(current_user, "id_user", None)
            )
            actor = self._repository.get_by_id(str(actor_id).strip())
            raw_role = getattr(actor, "role", None)
            if raw_role is None and isinstance(current_user, dict):
                raw_role = current_user.get("role")
            elif raw_role is None and current_user is not None:
                raw_role = getattr(current_user, "role", None)

            actor_role = (
                raw_role.value if hasattr(raw_role, "value") else str(raw_role or "")
            ).lower()
            if actor.statut != StatutUser.ACTIF:
                raise AuthenticationException("Ce compte utilisateur n'est pas actif.")
            if actor.id_user != id_user.strip() and actor_role != "administrateur":
                raise AuthenticationException(
                    "Droits administrateur requis pour modifier un autre utilisateur."
                )

        user = self._repository.get_by_id(id_user.strip())

        if telephone is not None:
            clean_tel = telephone.strip()
            if not clean_tel:
                raise ValidationException("Le numéro de téléphone ne peut pas être vide.")

            user.telephone = self._validate_telephone( clean_tel)

        if image is not None:
            user.image = image.strip() or None

        now = datetime.now()
        if hasattr(user, "update_at"):
            user.update_at = (
                now.isoformat() if isinstance(getattr(user, "update_at"), str) else now
            )

        self._repository.update(user)
        return {
            "success": True,
            "message": "Téléphone et image mis à jour avec succès.",
            "id_user": user.id_user,
        }

    def _set_updated_timestamp(self, user: Any, timestamp: datetime) -> None:
        """Met à jour `update_at` sur l'entité utilisateur selon le type attendu."""
        current_value = getattr(user, "update_at", None)
        if isinstance(current_value, str):
            user.update_at = timestamp.isoformat()
        else:
            user.update_at = timestamp


def _generate_admin_matricule(repository: UserRepository) -> str:
    """Signature : def _generate_admin_matricule(repository: UserRepository) -> str
    Résumé : Génère un matricule administrateur unique de la forme `ADM-AAAA-NNNN`.
    PRE : `repository` est initialisé et expose `list_users()`.
    POST : Ne modifie pas le dépôt ; retourne un matricule administrateur non encore attribué.
    Exceptions :
    - StorageException / JsonFormatException : en cas d'erreur de lecture du dépôt.
    """
    year = date.today().year
    prefix = f"ADM-{year}-"
    existing_users = repository.list_users()
    existing_matricules = {
        getattr(user, "matricule", None)
        for user in existing_users
        if getattr(user, "matricule", None)
    }

    sequence = 1
    while True:
        candidate = f"{prefix}{sequence:04d}"
        if candidate not in existing_matricules:
            return candidate
        sequence += 1


def ensure_default_admin(
    user_service: UserService,
    repository: UserRepository,
    email: str = "admin@gmail.com",
    password: str = "1234",
) -> None:
    """Signature : def ensure_default_admin(user_service: UserService, repository: UserRepository, email: str = "admin@gmail.com", password: str = "1234") -> None
    Résumé : Garantit l'existence d'un compte administrateur par défaut dans le dépôt.
    PRE : `user_service` et `repository` sont initialisés ; `email` et `password` sont non vides.
    POST : Si aucun compte ne correspond à `email`, crée l'administrateur par défaut avec mot de passe haché ; retourne sans erreur si déjà présent ou en cas de collision (`UserAlreadyExistsException`).
    Exceptions :
    - ValidationException / InvalidPasswordException / StorageException / JsonFormatException : si la création ou l'accès au dépôt échoue.
    """
    normalized_email = email.strip().lower()
    try:
        repository.get_by_email(normalized_email)
        return
    except UserNotFoundException:
        pass

    try:
        user_service.create_user(
            nom="Admin",
            prenom="Système",
            date_naissance=date(2000, 1, 1),
            email=normalized_email,
            password=password,
            telephone="0000000000",
            image="avatars/admin.png",
            role=RoleUser.ADMINISTRATEUR,
        )
    except UserAlreadyExistsException:
        return