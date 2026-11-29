from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from Enums.RoleUser import RoleUser
from Enums.StatutUser import StatutUser
from Exceptions.application_exceptions import (
    JsonFormatException,
    StorageException,
    UserAlreadyExistsException,
    UserNotFoundException,
    ValidationException,
)
from Models.Administrateur import Administrateur
from Models.Benevole import Benevole
from Models.User import User


class UserRepository:

    def __init__(self, file_path: str | Path = Path("data/users.json")) -> None:
        """Initialise le dépôt JSON des utilisateurs.

        PRE :
        - `file_path` est un chemin de fichier non vide (`str` ou `Path`).

        POST :
        - Le chemin cible est normalisé et le fichier JSON existe (créé vide si absent).

        RAISES :
        - ValidationException : si `file_path` est vide ou invalide.
        - StorageException : si le dossier ou le fichier ne peut pas être créé ou lu.
        """
        if not file_path or not str(file_path).strip():
            raise ValidationException("Le chemin du fichier JSON des utilisateurs est invalide.")

        self._file_path: Path = Path(file_path)
        self._ensure_storage_exists()

    @property
    def file_path(self) -> Path:
        return self._file_path

    def _ensure_storage_exists(self) -> None:
        """Crée le répertoire parent et le fichier JSON initial si absent."""
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            if not self._file_path.exists():
                self._write_raw_users([])
        except StorageException:
            raise
        except OSError as exc:
            raise StorageException(
                "Impossible d'initialiser le fichier de stockage des utilisateurs."
            ) from exc

    def _write_raw_users(self, raw_users: list[dict[str, Any]]) -> None:
        """Écrit la liste d'utilisateurs de façon atomique dans le fichier JSON."""
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_users, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".users_",
                suffix=".tmp",
                dir=str(self._file_path.parent),
            )
            temp_path = Path(temp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(temp_path, self._file_path)
        except OSError as exc:
            if temp_path is not None and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise StorageException(
                "Erreur lors de l'écriture des données utilisateurs sur le disque."
            ) from exc
        except (TypeError, ValueError) as exc:
            if temp_path is not None and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise StorageException(
                "Erreur lors de la sérialisation JSON des données utilisateurs."
            ) from exc

    def _read_raw_users(self) -> list[dict[str, Any]]:
        """Lit et valide la structure brute de la liste d'utilisateurs depuis le JSON."""
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON des utilisateurs."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON des utilisateurs est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON des utilisateurs est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON des utilisateurs est invalide."
            )

        return data

    def _serialize_user(self, user: User) -> dict[str, Any]:
        """Convertit une instance `User` (ou sous-classe) en dictionnaire JSON."""
        if not isinstance(user, User):
            raise ValidationException("L'objet fourni n'est pas une instance valide de User.")

        date_naissance_str = (
            user.date_naissance.isoformat()
            if isinstance(user.date_naissance, (date, datetime))
            else str(user.date_naissance)
        )
        create_at_str = (
            user.create_at.isoformat()
            if isinstance(user.create_at, datetime)
            else str(user.create_at)
        )
        update_at_str = (
            user.update_at.isoformat()
            if isinstance(user.update_at, datetime)
            else str(user.update_at)
        )
        statut_value = (
            user.statut.value
            if isinstance(user.statut, StatutUser)
            else str(user.statut)
        )

        role_value: str | None = None
        matricule_value: Any = None
        if isinstance(user, Administrateur):
            role_value = RoleUser.ADMINISTRATEUR.value
            matricule_value = user.matricule
        elif isinstance(user, Benevole):
            role_value = RoleUser.BENEVOLE.value
            matricule_value = user.matricule

        payload: dict[str, Any] = {
            "id_user": user.id_user,
            "nom": user.nom,
            "prenom": user.prenom,
            "date_naissance": date_naissance_str,
            "email": user.email,
            "password": user.password,
            "telephone": user.telephone,
            "image": user.image,
            "statut": statut_value,
            "create_at": create_at_str,
            "update_at": update_at_str,
            "role": role_value,
        }
        if matricule_value is not None:
            payload["matricule"] = matricule_value

        return payload

    def _deserialize_user(self, raw: dict[str, Any]) -> User:
        """Reconstruit une instance `User` depuis un dict."""
        required_keys = {
            "id_user",
            "nom",
            "prenom",
            "date_naissance",
            "email",
            "password",
            "telephone",
            "image",
        }
        if not required_keys.issubset(raw.keys()):
            raise JsonFormatException("Un enregistrement utilisateur est incomplet dans le JSON.")

        try:
            raw_dob = raw["date_naissance"]
            date_naissance = (
                date.fromisoformat(raw_dob)
                if isinstance(raw_dob, str)
                else raw_dob
            )

            role_raw = raw.get("role")
            if role_raw == RoleUser.ADMINISTRATEUR.value:
                user: User = Administrateur(
                    raw.get("matricule"),
                    raw["id_user"],
                    raw["nom"],
                    raw["prenom"],
                    date_naissance,
                    raw["email"],
                    raw["password"],
                    raw["telephone"],
                    raw["image"],
                )
            elif role_raw == RoleUser.BENEVOLE.value:
                user = Benevole(
                    raw.get("matricule"),
                    raw["id_user"],
                    raw["nom"],
                    raw["prenom"],
                    date_naissance,
                    raw["email"],
                    raw["password"],
                    raw["telephone"],
                    raw["image"],
                )
            else:
                user = User(
                    raw["id_user"],
                    raw["nom"],
                    raw["prenom"],
                    date_naissance,
                    raw["email"],
                    raw["password"],
                    raw["telephone"],
                    raw["image"],
                )

            if "statut" in raw and raw["statut"] is not None:
                user.statut = StatutUser(raw["statut"])

            if "create_at" in raw and raw["create_at"] is not None:
                create_dt = (
                    datetime.fromisoformat(raw["create_at"])
                    if isinstance(raw["create_at"], str)
                    else raw["create_at"]
                )
                user._User__create_at = create_dt

            if "update_at" in raw and raw["update_at"] is not None:
                update_dt = (
                    datetime.fromisoformat(raw["update_at"])
                    if isinstance(raw["update_at"], str)
                    else raw["update_at"]
                )
                user.update_at = update_dt

            return user
        except (ValueError, TypeError) as exc:
            raise JsonFormatException(
                "Impossible de convertir un enregistrement utilisateur depuis le JSON."
            ) from exc









    def list_users(self) -> list[User]:
        """Retourne la liste de tous les utilisateurs enregistrés.

        PRE :
        - Le dépôt est initialisé et le fichier JSON est accessible et valide.

        POST :
        - Retourne une liste d'instances `User` (ou sous-classes) à jour avec le JSON.

        RAISES :
        - StorageException : en cas d'erreur d'accès ou de lecture.
        - JsonFormatException : si le fichier JSON est vide ou mal formaté.
        """
        raw_users = self._read_raw_users()
        return [self._deserialize_user(item) for item in raw_users]

    def get_by_id(self, id_user: str) -> User:
        """Recherche un utilisateur par son identifiant unique.

        PRE :
        - `id_user` est une chaîne non vide.
        - Le fichier JSON est accessible et valide.

        POST :
        - Retourne l'utilisateur correspondant à `id_user`.

        RAISES :
        - ValidationException : si `id_user` est vide.
        - UserNotFoundException : si aucun utilisateur ne possède cet identifiant.
        - StorageException : en cas d'erreur de lecture.
        - JsonFormatException : si le fichier JSON est vide ou mal formaté.
        """
        if not id_user or not id_user.strip():
            raise ValidationException("L'identifiant utilisateur est requis.")

        for user in self.list_users():
            if user.id_user == id_user:
                return user

        raise UserNotFoundException("Utilisateur introuvable.")

    def get_by_matricule(self, matricule: str) -> User:
        """Recherche un utilisateur par son matricule unique.

        PRE :
        - `matricule` est une chaîne non vide.
        - Le fichier JSON est accessible et valide.

        POST :
        - Retourne l'utilisateur correspondant à `matricule`.

        RAISES :
        - ValidationException : si `matricule` est vide ou n'est pas une chaîne.
        - UserNotFoundException : si aucun utilisateur ne possède ce matricule.
        - StorageException : en cas d'erreur de lecture.
        - JsonFormatException : si le fichier JSON est vide ou mal formaté.
        """
        if not isinstance(matricule, str) or not matricule.strip():
            raise ValidationException("Le matricule de l'utilisateur est requis.")

        target_matricule = matricule.strip().upper()

        for user in self.list_users():
            user_matricule = str(getattr(user, "matricule", "") or "").strip().upper()
            if user_matricule and user_matricule == target_matricule:
                return user

        raise UserNotFoundException(
            f"Aucun utilisateur trouvé avec le matricule : {matricule.strip()}."
        )

    def get_by_email(self, email: str) -> User:
        """Recherche un utilisateur par son adresse e-mail (insensible à la casse).

        PRE :
        - `email` est une chaîne non vide.
        - Le fichier JSON est accessible et valide.

        POST :
        - Retourne l'utilisateur correspondant à l'adresse e-mail.

        RAISES :
        - ValidationException : si `email` est vide.
        - UserNotFoundException : si aucun utilisateur ne possède cette adresse e-mail.
        - StorageException : en cas d'erreur de lecture.
        - JsonFormatException : si le fichier JSON est vide ou mal formaté.
        """
        if not email or not email.strip():
            raise ValidationException("L'adresse e-mail est requise.")

        normalized_email = email.strip().lower()
        for user in self.list_users():
            if isinstance(user.email, str) and user.email.strip().lower() == normalized_email:
                return user

        raise UserNotFoundException("Aucun utilisateur trouvé avec cette adresse e-mail.")

    def add(self, user: User) -> User:
        """Ajoute un nouvel utilisateur et enregistre immédiatement le fichier JSON.

        PRE :
        - `user` est une instance de `User` avec `id_user` et `email` renseignés.
        - Aucun utilisateur existant ne partage le même `id_user` ou le même `email`.

        POST :
        - L'utilisateur est ajouté et persisté immédiatement dans le fichier JSON.
        - Retourne l'utilisateur ajouté.

        RAISES :
        - ValidationException : si `user` ou ses champs clés sont invalides.
        - UserAlreadyExistsException : si `id_user` ou `email` existe déjà.
        - StorageException : en cas d'erreur d'écriture.
        - JsonFormatException : si le fichier JSON existant est mal formaté.
        """
        serialized_new = self._serialize_user(user)
        if not str(user.id_user).strip() or not str(user.email).strip():
            raise ValidationException("L'identifiant et l'adresse e-mail sont obligatoires.")

        raw_users = self._read_raw_users()
        target_email = str(user.email).strip().lower()

        for existing in raw_users:
            existing_id = existing.get("id_user")
            existing_email = str(existing.get("email", "")).strip().lower()
            if existing_id == user.id_user or existing_email == target_email:
                raise UserAlreadyExistsException(
                    "Un utilisateur avec cet identifiant ou cette adresse e-mail existe déjà."
                )

        raw_users.append(serialized_new)
        self._write_raw_users(raw_users)
        return user

    def update(self, user: User) -> User:
        """Met à jour un utilisateur existant et sauvegarde immédiatement le JSON.

        PRE :
        - `user` est une instance de `User` avec un `id_user` existant.
        - L'adresse e-mail mise à jour n'est pas déjà utilisée par un autre utilisateur.

        POST :
        - L'enregistrement correspondant à `user.id_user` est mis à jour dans le JSON.
        - Retourne l'utilisateur mis à jour.

        RAISES :
        - ValidationException : si `user` est invalide.
        - UserNotFoundException : si `user.id_user` n'existe pas dans le stockage.
        - UserAlreadyExistsException : si l'adresse e-mail appartient déjà à un autre utilisateur.
        - StorageException : en cas d'erreur d'écriture.
        - JsonFormatException : si le fichier JSON existant est mal formaté.
        """
        serialized_updated = self._serialize_user(user)
        raw_users = self._read_raw_users()
        target_email = str(user.email).strip().lower()

        found_index: int | None = None
        for index, existing in enumerate(raw_users):
            if existing.get("id_user") == user.id_user:
                found_index = index
            elif str(existing.get("email", "")).strip().lower() == target_email:
                raise UserAlreadyExistsException(
                    "Cette adresse e-mail est déjà utilisée par un autre compte."
                )

        if found_index is None:
            raise UserNotFoundException("Utilisateur introuvable pour la mise à jour.")

        raw_users[found_index] = serialized_updated
        self._write_raw_users(raw_users)
        return user

    def update_password(self, id_user: str, new_password_hash: str, updated_at: datetime) -> User:
        """Met à jour le hash du mot de passe et la date de modification d'un utilisateur.

        PRE :
        - `id_user` correspond à un utilisateur existant.
        - `new_password_hash` est une chaîne non vide représentant le nouveau hash.
        - `updated_at` est une instance de `datetime`.

        POST :
        - Le mot de passe (hash) et `update_at` sont mis à jour et sauvegardés dans le JSON.
        - Retourne l'utilisateur mis à jour.

        RAISES :
        - ValidationException : si `id_user`, `new_password_hash` ou `updated_at` est invalide.
        - UserNotFoundException : si aucun utilisateur ne correspond à `id_user`.
        - StorageException : en cas d'erreur d'écriture.
        - JsonFormatException : si le fichier JSON existant est mal formaté.
        """
        if not new_password_hash or not new_password_hash.strip():
            raise ValidationException("Le hash du mot de passe ne peut pas être vide.")
        if not isinstance(updated_at, datetime):
            raise ValidationException("La date de mise à jour doit être un objet datetime.")

        user = self.get_by_id(id_user)
        user.password = new_password_hash
        user.update_at = updated_at
        return self.update(user)

