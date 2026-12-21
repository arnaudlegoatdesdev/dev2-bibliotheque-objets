from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from Exceptions.application_exceptions import *
from Models.Categorie_Valeur import Categorie_Valeur



def _serialize_date_or_datetime(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


class CategorieValeurRepository:
    """Dépôt JSON pour les catégories de valeur (`Categorie_Valeur`)."""

    def __init__(self, file_path: str | Path = Path("data/categories_valeur.json")) -> None:
        if not file_path or not str(file_path).strip():
            raise ValidationException(
                "Le chemin du fichier JSON des catégories de valeur est invalide."
            )
        self._file_path: Path = Path(file_path)
        self._ensure_storage_exists()

    @property
    def file_path(self) -> Path:
        return self._file_path

    def _ensure_storage_exists(self) -> None:
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            if not self._file_path.exists():
                self._write_raw([])
        except StorageException:
            raise
        except OSError as exc:
            raise StorageException(
                "Impossible d'initialiser le fichier des catégories de valeur."
            ) from exc

    def _write_raw(self, raw_items: list[dict[str, Any]]) -> None:
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_items, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".categories_",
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
                "Erreur lors de l'écriture des catégories de valeur sur le disque."
            ) from exc

    def _read_raw(self) -> list[dict[str, Any]]:
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON des catégories de valeur."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON des catégories de valeur est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON des catégories de valeur est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON des catégories de valeur est invalide."
            )

        return data

    def _serialize(self, categorie: Categorie_Valeur) -> dict[str, Any]:
        if not isinstance(categorie, Categorie_Valeur):
            raise ValidationException(
                "L'objet fourni n'est pas une instance valide de Categorie_Valeur."
            )
        return {
            "id_categorie": categorie.id_categorie,
            "titre": categorie.titre,
            "description": categorie.description,
            "montant_caution": categorie.montant_caution,
            "id_administrateur": categorie.id_administrateur,
            "create_at": _serialize_date_or_datetime(categorie.create_at),
            "update_at": _serialize_date_or_datetime(categorie.update_at),
        }

    def _deserialize(self, raw: dict[str, Any]) -> Categorie_Valeur:
        required_keys = {
            "id_categorie",
            "titre",
            "description",
            "montant_caution",
            "id_administrateur",
        }
        if not required_keys.issubset(raw.keys()):
            raise JsonFormatException(
                "Une catégorie de valeur est incomplète dans le JSON."
            )

        try:
            categorie = Categorie_Valeur(
                raw["id_categorie"],
                raw["titre"],
                raw["description"],
                raw["montant_caution"],
                raw["id_administrateur"],
            )
            if raw.get("create_at") is not None:
                dt = (
                    datetime.fromisoformat(raw["create_at"])
                    if isinstance(raw["create_at"], str)
                    else raw["create_at"]
                )
                setattr(categorie, "_Categorie_Valeur__create_at", dt)
            if raw.get("update_at") is not None:
                dt = (
                    datetime.fromisoformat(raw["update_at"])
                    if isinstance(raw["update_at"], str)
                    else raw["update_at"]
                )
                categorie.update_at = dt
            return categorie
        except (ValueError, TypeError) as exc:
            raise JsonFormatException(
                "Impossible de désérialiser une catégorie de valeur."
            ) from exc

    def list_all(self) -> list[Categorie_Valeur]:
        return [self._deserialize(item) for item in self._read_raw()]

    def get_by_id(self, id_cathegorie: Any) -> Categorie_Valeur:
        if id_cathegorie is None or not str(id_cathegorie).strip():
            raise ValidationException("L'identifiant de la catégorie de valeur est requis.")
        target = str(id_cathegorie).strip()
        for categorie in self.list_all():
            if str(categorie.id_categorie).strip() == target:
                return categorie
        raise CategorieValeurNotFoundException("Catégorie de valeur introuvable.")

    def add(self, categorie: Categorie_Valeur) -> Categorie_Valeur:
        serialized = self._serialize(categorie)
        if not str(categorie.id_categorie).strip() or not str(categorie.titre).strip():
            raise ValidationException(
                "L'identifiant et le titre de la catégorie sont obligatoires."
            )
        raw_items = self._read_raw()
        target_id = str(categorie.id_categorie).strip()
        target_titre = str(categorie.titre).strip().lower()

        for existing in raw_items:
            if (
                str(existing.get("id_categorie", "")).strip() == target_id
                or str(existing.get("titre", "")).strip().lower() == target_titre
            ):
                raise CategorieAlreadyExistsException(
                    "Une catégorie avec cet identifiant ou ce titre existe déjà."
                )

        raw_items.append(serialized)
        self._write_raw(raw_items)
        return categorie

    def update(self, categorie: Categorie_Valeur) -> Categorie_Valeur:
        serialized = self._serialize(categorie)
        raw_items = self._read_raw()
        target_id = str(categorie.id_categorie).strip()
        target_titre = str(categorie.titre).strip().lower()

        found_index: int | None = None
        for idx, existing in enumerate(raw_items):
            existing_id = str(existing.get("id_categorie", "")).strip()
            existing_titre = str(existing.get("titre", "")).strip().lower()
            if existing_id == target_id:
                found_index = idx
            elif existing_titre == target_titre:
                raise CategorieAlreadyExistsException(
                    "Ce titre de catégorie est déjà utilisé par une autre catégorie."
                )

        if found_index is None:
            raise CategorieValeurNotFoundException(
                "Catégorie de valeur introuvable pour la mise à jour."
            )

        raw_items[found_index] = serialized
        self._write_raw(raw_items)
        return categorie