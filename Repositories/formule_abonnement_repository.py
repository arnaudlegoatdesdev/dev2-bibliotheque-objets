from __future__ import annotations

from datetime import date, datetime
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from Exceptions.application_exceptions import *
from Models.Formules_Abonnement import Formules_Abonnement


def _serialize_date_or_datetime(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _parse_date_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return value
    return value


class FormuleAbonnementRepository:
    """Dépôt JSON pour les formules d'abonnement (`Formules_Abonnement`)."""

    def __init__(self, file_path: str | Path = Path("data/formules_abonnement.json")) -> None:
        if not file_path or not str(file_path).strip():
            raise ValidationException(
                "Le chemin du fichier JSON des formules d'abonnement est invalide."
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
                "Impossible d'initialiser le fichier des formules d'abonnement."
            ) from exc

    def _write_raw(self, raw_items: list[dict[str, Any]]) -> None:
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_items, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".formules_",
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
                "Erreur lors de l'écriture des formules d'abonnement sur le disque."
            ) from exc

    def _read_raw(self) -> list[dict[str, Any]]:
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON des formules d'abonnement."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON des formules d'abonnement est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON des formules d'abonnement est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON des formules d'abonnement est invalide."
            )

        return data

    def _serialize(self, formule: Formules_Abonnement) -> dict[str, Any]:
        if not isinstance(formule, Formules_Abonnement):
            raise ValidationException(
                "L'objet fourni n'est pas une instance valide de Formules_Abonnement."
            )
        return {
            "id_type_abonnement": formule.id_type_abonnement,
            "titre": formule.titre,
            "prix_abonnement": formule.prix_abonnement,
            "nbr_emprunts_possible": formule.nbr_emprunts_possible,
            "matricule_admin": formule.matricule_admin,
            "create_at": _serialize_date_or_datetime(formule.create_at),
            "update_at": _serialize_date_or_datetime(formule.update_at),
        }

    def _deserialize(self, raw: dict[str, Any]) -> Formules_Abonnement:
        required_keys = {
            "id_type_abonnement",
            "titre",
            "prix_abonnement",
            "nbr_emprunts_possible",
            "matricule_admin",
        }
        if not required_keys.issubset(raw.keys()):
            raise JsonFormatException(
                "Une formule d'abonnement est incomplète dans le JSON."
            )

        try:
            formule = Formules_Abonnement(
                raw["id_type_abonnement"],
                raw["titre"],
                raw["prix_abonnement"],
                raw["nbr_emprunts_possible"],
                raw["matricule_admin"],
            )
            if raw.get("create_at") is not None:
                dt = (
                    datetime.fromisoformat(raw["create_at"])
                    if isinstance(raw["create_at"], str)
                    else raw["create_at"]
                )
                setattr(formule, "_Formules_Abonnement__create_at", dt)
            if raw.get("update_at") is not None:
                dt = (
                    datetime.fromisoformat(raw["update_at"])
                    if isinstance(raw["update_at"], str)
                    else raw["update_at"]
                )
                formule.update_at = dt
            return formule
        except (ValueError, TypeError) as exc:
            raise JsonFormatException(
                "Impossible de désérialiser une formule d'abonnement."
            ) from exc

    def list_all(self) -> list[Formules_Abonnement]:
        return [self._deserialize(item) for item in self._read_raw()]

    def get_by_id(self, id_type_abonnement: Any) -> Formules_Abonnement:
        if id_type_abonnement is None or not str(id_type_abonnement).strip():
            raise ValidationException("L'identifiant de la formule d'abonnement est requis.")
        target = str(id_type_abonnement).strip()
        for formule in self.list_all():
            if str(formule.id_type_abonnement).strip() == target:
                return formule
        raise AbonnementNotFoundException("Formule d'abonnement introuvable.")

    def add(self, formule: Formules_Abonnement) -> Formules_Abonnement:
        serialized = self._serialize(formule)
        if not str(formule.id_type_abonnement).strip() or not str(formule.titre).strip():
            raise ValidationException(
                "L'identifiant et le titre de la formule sont obligatoires."
            )
        raw_items = self._read_raw()
        target_id = str(formule.id_type_abonnement).strip()
        target_titre = str(formule.titre).strip().lower()

        for existing in raw_items:
            if (
                str(existing.get("id_type_abonnement", "")).strip() == target_id
                or str(existing.get("titre", "")).strip().lower() == target_titre
            ):
                raise AbonnementAlreadyExistsException(
                    "Une formule avec cet identifiant ou ce titre existe déjà."
                )

        raw_items.append(serialized)
        self._write_raw(raw_items)
        return formule

    def update(self, formule: Formules_Abonnement) -> Formules_Abonnement:
        serialized = self._serialize(formule)
        raw_items = self._read_raw()
        target_id = str(formule.id_type_abonnement).strip()
        target_titre = str(formule.titre).strip().lower()

        found_index: int | None = None
        for idx, existing in enumerate(raw_items):
            existing_id = str(existing.get("id_type_abonnement", "")).strip()
            existing_titre = str(existing.get("titre", "")).strip().lower()
            if existing_id == target_id:
                found_index = idx
            elif existing_titre == target_titre:
                raise AbonnementAlreadyExistsException(
                    "Ce titre de formule est déjà utilisé par une autre formule."
                )

        if found_index is None:
            raise AbonnementNotFoundException(
                "Formule d'abonnement introuvable pour la mise à jour."
            )

        raw_items[found_index] = serialized
        self._write_raw(raw_items)
        return formule