from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from Exceptions.application_exceptions import *
from Models.Membre import Membre


class MembreRepository:
    """Dépôt JSON pour la persistance des instances `Membre`."""

    def __init__(self, file_path: str | Path = Path("data/membres.json")) -> None:
        """Initialise le dépôt JSON des membres.

        PRE :
- `file_path` est un chemin de fichier non vide (`str` ou `Path`).

        POST :
- Le chemin cible est normalisé et le fichier JSON existe (créé vide si absent).

        RAISES :
- ValidationException : si `file_path` est vide ou invalide.
- StorageException : si le dossier ou le fichier ne peut pas être créé ou lu.
        """
        if not file_path or not str(file_path).strip():
            raise ValidationException("Le chemin du fichier JSON des membres est invalide.")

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
                self._write_raw_membres([])
        except StorageException:
            raise
        except OSError as exc:
            raise StorageException(
                "Impossible d'initialiser le fichier de stockage des membres."
            ) from exc

    def _write_raw_membres(self, raw_membres: list[dict[str, Any]]) -> None:
        """Écrit la liste de membres de façon atomique dans le fichier JSON."""
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_membres, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".membres_",
                suffix=".tmp",
                dir=str(self._file_path.parent),
            )
            temp_path = Path(temp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(temp_path, self._file_path)
        except (OSError, TypeError, ValueError) as exc:
            if temp_path is not None and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise StorageException(
                "Erreur lors de l'écriture ou de la sérialisation des membres sur le disque."
            ) from exc

    def _read_raw_membres(self) -> list[dict[str, Any]]:
        """Lit et valide la structure brute de la liste de membres depuis le JSON."""
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON des membres."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON des membres est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON des membres est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON des membres est invalide."
            )

        return data

    def _serialize_membre(self, membre: Membre) -> dict[str, Any]:
        """Convertit une instance `Membre` en dictionnaire JSON."""
        if not isinstance(membre, Membre):
            raise ValidationException(
                "L'objet fourni n'est pas une instance valide de Membre."
            )

        create_at_str = (
            membre.create_at.isoformat()
            if isinstance(membre.create_at, datetime)
            else str(membre.create_at)
        )
        update_at_str = (
            membre.update_at.isoformat()
            if isinstance(membre.update_at, datetime)
            else str(membre.update_at)
        )

        return {
            "id_membre": membre.id_membre,
            "nom": membre.nom,
            "prenom": membre.prenom,
            "tel": membre.tel,
            "adresse": membre.adresse,
            "email": membre.email,
            "image": membre.image,
            "mat_benevole": membre.mat_benevole,
            "create_at": create_at_str,
            "update_at": update_at_str,
        }

    def _deserialize_membre(self, raw: dict[str, Any]) -> Membre:
        """Reconstruit une instance `Membre` depuis un dictionnaire JSON."""
        required_keys = {
            "id_membre",
            "nom",
            "prenom",
            "tel",
            "adresse",
            "email",
            "image",
            "mat_benevole",
        }
        if not required_keys.issubset(raw.keys()):
            raise JsonFormatException(
                "Un enregistrement membre est incomplet dans le JSON."
            )

        try:
            membre = Membre(
                raw["id_membre"],
                raw["nom"],
                raw["prenom"],
                raw["tel"],
                raw["adresse"],
                raw["email"],
                raw["image"],
                raw["mat_benevole"],
            )

            if raw.get("create_at") is not None:
                create_dt = (
                    datetime.fromisoformat(raw["create_at"])
                    if isinstance(raw["create_at"], str)
                    else raw["create_at"]
                )
                setattr(membre, "_Membre__create_at", create_dt)

            if raw.get("update_at") is not None:
                update_dt = (
                    datetime.fromisoformat(raw["update_at"])
                    if isinstance(raw["update_at"], str)
                    else raw["update_at"]
                )
                membre.update_at = update_dt

            return membre
        except (ValueError, TypeError) as exc:
            raise JsonFormatException(
                "Impossible de convertir un enregistrement membre depuis le JSON."
            ) from exc

    def list_membres(self) -> list[Membre]:
        """Retourne la liste de tous les membres enregistrés."""
        return [self._deserialize_membre(item) for item in self._read_raw_membres()]

    def get_by_id(self, id_membre: str) -> Membre:
        """Recherche un membre par son identifiant unique."""
        if not isinstance(id_membre, str) or not id_membre.strip():
            raise ValidationException("L'identifiant du membre est requis.")

        target_id = id_membre.strip()
        for membre in self.list_membres():
            if str(membre.id_membre).strip() == target_id:
                return membre

        raise MembreNotFoundException("Membre introuvable.")

    def get_by_email(self, email: str) -> Membre:
        """Recherche un membre par son adresse e-mail (insensible à la casse)."""
        if not isinstance(email, str) or not email.strip():
            raise ValidationException("L'adresse e-mail est requise.")

        normalized_email = email.strip().lower()
        for membre in self.list_membres():
            if isinstance(membre.email, str) and membre.email.strip().lower() == normalized_email:
                return membre

        raise MembreNotFoundException(
            "Aucun membre trouvé avec cette adresse e-mail."
        )

    def list_by_mat_benevole(self, mat_benevole: str) -> list[Membre]:
        """Retourne les membres rattachés au matricule d'un bénévole."""
        if not isinstance(mat_benevole, str) or not mat_benevole.strip():
            raise ValidationException("Le matricule du bénévole est requis.")

        target_mat = mat_benevole.strip().upper()
        return [
            membre
            for membre in self.list_membres()
            if str(membre.mat_benevole or "").strip().upper() == target_mat
        ]

    def add(self, membre: Membre) -> Membre:
        """Ajoute un nouveau membre et enregistre immédiatement le fichier JSON."""
        serialized_new = self._serialize_membre(membre)
        if not str(membre.id_membre).strip() or not str(membre.email).strip():
            raise ValidationException(
                "L'identifiant et l'adresse e-mail du membre sont obligatoires."
            )

        raw_membres = self._read_raw_membres()
        target_id = str(membre.id_membre).strip()
        target_email = str(membre.email).strip().lower()

        for existing in raw_membres:
            existing_id = str(existing.get("id_membre", "")).strip()
            existing_email = str(existing.get("email", "")).strip().lower()
            if existing_id == target_id or existing_email == target_email:
                raise MembreAlreadyExistsException(
                    "Un membre avec cet identifiant ou cette adresse e-mail existe déjà."
                )

        raw_membres.append(serialized_new)
        self._write_raw_membres(raw_membres)
        return membre

    def update(self, membre: Membre) -> Membre:
        """Met à jour un membre existant et sauvegarde immédiatement le JSON."""
        serialized_updated = self._serialize_membre(membre)
        raw_membres = self._read_raw_membres()
        target_id = str(membre.id_membre).strip()
        target_email = str(membre.email).strip().lower()

        found_index: int | None = None
        for index, existing in enumerate(raw_membres):
            existing_id = str(existing.get("id_membre", "")).strip()
            existing_email = str(existing.get("email", "")).strip().lower()
            if existing_id == target_id:
                found_index = index
            elif existing_email == target_email:
                raise MembreAlreadyExistsException(
                    "Cette adresse e-mail est déjà utilisée par un autre membre."
                )

        if found_index is None:
            raise MembreNotFoundException("Membre introuvable pour la mise à jour.")

        raw_membres[found_index] = serialized_updated
        self._write_raw_membres(raw_membres)
        return membre
