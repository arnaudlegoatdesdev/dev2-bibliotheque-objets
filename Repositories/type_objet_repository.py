import json
from pathlib import Path
from Exceptions.application_exceptions import *
from Models.Type_Objet import Type_Objet
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any



def _serialize_date_or_datetime(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


class TypeObjetRepository:
    """Dépôt JSON pour les types d'objets (`Type_Objet`)."""

    REQUIRED_KEYS = {
        "id_type_objet",
        "titre",
        "description",
        "piece_manquante_possible",
        "id_administrateur",
    }

    def __init__(self, file_path: str | Path = Path("data/type_objet.json")) -> None:
        if not file_path or not str(file_path).strip():
            raise ValidationException(
                "Le chemin du fichier JSON des types d'objets est invalide."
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
                "Impossible d'initialiser le fichier des types d'objets."
            ) from exc

    def _write_raw(self, raw_items: list[dict[str, Any]]) -> None:
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_items, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".type_objet_",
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
                "Erreur lors de l'écriture des types d'objets sur le disque."
            ) from exc

    def _read_raw(self) -> list[dict[str, Any]]:
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON des types d'objets."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON des types d'objets est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON des types d'objets est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON des types d'objets est invalide."
            )

        return data

    def _serialize(self, type_objet: Type_Objet) -> dict[str, Any]:
        if not isinstance(type_objet, Type_Objet):
            raise ValidationException(
                "L'objet fourni n'est pas une instance valide de Type_Objet."
            )
        payload: dict[str, Any] = {
            "id_type_objet": type_objet.id_type_objet,
            "titre": type_objet.titre,
            "description": type_objet.description,
            "piece_manquante_possible": bool(type_objet.piece_manquante_possible),
            "id_administrateur": type_objet.id_administrateur,
        }
        if hasattr(type_objet, "create_at"):
            payload["create_at"] = _serialize_date_or_datetime(type_objet.create_at)
        if hasattr(type_objet, "update_at"):
            payload["update_at"] = _serialize_date_or_datetime(type_objet.update_at)
        return payload

    def _deserialize(self, raw: dict[str, Any]) -> Type_Objet:
        if not self.REQUIRED_KEYS.issubset(raw.keys()):
            raise JsonFormatException(
                "Un type d'objet est incomplet dans le JSON."
            )

        try:
            type_objet = Type_Objet(
                int(raw["id_type_objet"]),
                str(raw["titre"]),
                str(raw["description"]),
                bool(raw["piece_manquante_possible"]),
                str(raw["id_administrateur"]),
            )
            if raw.get("create_at") is not None and hasattr(type_objet, "_Type_Objet__create_at"):
                dt = (
                    datetime.fromisoformat(raw["create_at"])
                    if isinstance(raw["create_at"], str)
                    else raw["create_at"]
                )
                setattr(type_objet, "_Type_Objet__create_at", dt)
            if raw.get("update_at") is not None and hasattr(type_objet, "update_at"):
                dt = (
                    datetime.fromisoformat(raw["update_at"])
                    if isinstance(raw["update_at"], str)
                    else raw["update_at"]
                )
                type_objet.update_at = dt
            return type_objet
        except (ValueError, TypeError) as exc:
            raise JsonFormatException(
                "Impossible de désérialiser un type d'objet."
            ) from exc

    @staticmethod
    def _parse_id(id_type_objet: Any) -> int:
        if isinstance(id_type_objet, bool):
            raise ValidationException("L'id du type d'objet est invalide.")
        try:
            value = int(id_type_objet)
        except (ValueError, TypeError) as exc:
            raise ValidationException("L'id du type d'objet est invalide.") from exc
        if value <= 0:
            raise ValidationException("L'id doit être supérieur à 0.")
        return value

    def list_all(self) -> list[Type_Objet]:
        return [self._deserialize(item) for item in self._read_raw()]

    def get_by_id(self, id_type_objet: Any) -> Type_Objet:
        target = self._parse_id(id_type_objet)
        for item in self.list_all():
            if int(item.id_type_objet) == target:
                return item
        raise TypeObjetNotFound("Type d'objet introuvable.")

    def add(self, type_objet: Type_Objet) -> Type_Objet:
        serialized = self._serialize(type_objet)
        target_id = self._parse_id(type_objet.id_type_objet)
        target_titre = str(type_objet.titre).strip().lower()
        if not target_titre:
            raise ValidationException("Le titre du type d'objet est obligatoire.")

        raw_items = self._read_raw()
        for existing in raw_items:
            existing_id = existing.get("id_type_objet")
            existing_titre = str(existing.get("titre", "")).strip().lower()
            if existing_id == target_id or existing_titre == target_titre:
                raise TypeObjetAlreadyExistsException(
                    "Un type d'objet avec cet identifiant ou ce titre existe déjà."
                )

        raw_items.append(serialized)
        self._write_raw(raw_items)
        return type_objet

    def update(self, type_objet: Type_Objet) -> Type_Objet:
        serialized = self._serialize(type_objet)
        target_id = self._parse_id(type_objet.id_type_objet)
        target_titre = str(type_objet.titre).strip().lower()
        if not target_titre:
            raise ValidationException("Le titre du type d'objet est obligatoire.")

        raw_items = self._read_raw()
        found_index: int | None = None

        for idx, existing in enumerate(raw_items):
            existing_id = existing.get("id_type_objet")
            existing_titre = str(existing.get("titre", "")).strip().lower()
            if existing_id == target_id:
                found_index = idx
            elif existing_titre == target_titre:
                raise TypeObjetAlreadyExistsException(
                    "Ce titre est déjà utilisé par un autre type d'objet."
                )

        if found_index is None:
            raise TypeObjetNotFound("Type d'objet introuvable pour la mise à jour.")

        raw_items[found_index] = serialized
        self._write_raw(raw_items)
        return type_objet

    def charger_types_objets(self) -> list[Type_Objet]:
        return self.list_all()

    def sauvegarder_types_objets(self, liste_types: list[Type_Objet]) -> None:
        self._write_raw([self._serialize(item) for item in liste_types])

    def find_type_by_id(self, id_type_objet: Any) -> Type_Objet:
        return self.get_by_id(id_type_objet)
