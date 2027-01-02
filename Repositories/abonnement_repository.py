from __future__ import annotations

from datetime import date, datetime
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from Enums.StatutAbonnement import StatutAbonnement
from Exceptions.application_exceptions import *
from Models.Abonnement import Abonnement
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


class AbonnementRepository:
    """Dépôt JSON pour les abonnements (`Abonnement`)."""

    def __init__(self, file_path: str | Path = Path("data/abonnements.json")) -> None:
        if not file_path or not str(file_path).strip():
            raise ValidationException("Le chemin du fichier JSON des abonnements est invalide.")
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
                "Impossible d'initialiser le fichier des abonnements."
            ) from exc

    def _write_raw(self, raw_items: list[dict[str, Any]]) -> None:
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_items, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".abonnements_",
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
                "Erreur lors de l'écriture des abonnements sur le disque."
            ) from exc

    def _read_raw(self) -> list[dict[str, Any]]:
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON des abonnements."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON des abonnements est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON des abonnements est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON des abonnements est invalide."
            )

        return data

    def _serialize(self, abonnement: Abonnement) -> dict[str, Any]:
        if not isinstance(abonnement, Abonnement):
            raise ValidationException(
                "L'objet fourni n'est pas une instance valide de Abonnement."
            )
        statut_val = (
            abonnement.status_abonnement.value
            if isinstance(abonnement.status_abonnement, StatutAbonnement)
            else str(abonnement.status_abonnement)
        )
        return {
            "id_abonnement": abonnement.id_abonnement,
            "date_debut": _serialize_date_or_datetime(abonnement.date_debut),
            "date_fin": _serialize_date_or_datetime(abonnement.date_fin),
            "mat_benevole": abonnement.mat_benevole,
            "id_membre": abonnement.id_membre,
            "id_type_abonnement": abonnement.id_type_abonnement,
            "status_abonnement": statut_val,
            "create_at": _serialize_date_or_datetime(abonnement.create_at),
            "update_at": _serialize_date_or_datetime(abonnement.update_at),
        }

    def _deserialize(self, raw: dict[str, Any]) -> Abonnement:
        required_keys = {
            "id_abonnement",
            "date_debut",
            "date_fin",
            "mat_benevole",
            "id_membre",
            "id_type_abonnement",
        }
        if not required_keys.issubset(raw.keys()):
            raise JsonFormatException("Un enregistrement abonnement est incomplet dans le JSON.")

        try:
            abonnement = Abonnement(
                raw["id_abonnement"],
                _parse_date_value(raw["date_debut"]),
                _parse_date_value(raw["date_fin"]),
                raw["mat_benevole"],
                raw["id_membre"],
                raw["id_type_abonnement"],
            )
            if raw.get("status_abonnement") is not None:
                abonnement.status_abonnement = StatutAbonnement(raw["status_abonnement"])
            if raw.get("create_at") is not None:
                dt = (
                    datetime.fromisoformat(raw["create_at"])
                    if isinstance(raw["create_at"], str)
                    else raw["create_at"]
                )
                setattr(abonnement, "_Abonnement__create_at", dt)
            if raw.get("update_at") is not None:
                dt = (
                    datetime.fromisoformat(raw["update_at"])
                    if isinstance(raw["update_at"], str)
                    else raw["update_at"]
                )
                abonnement.update_at = dt
            return abonnement
        except (ValueError, TypeError) as exc:
            raise JsonFormatException(
                "Impossible de désérialiser un abonnement depuis le JSON."
            ) from exc

    def list_all(self) -> list[Abonnement]:
        return [self._deserialize(item) for item in self._read_raw()]

    def get_by_id(self, id_abonnement: Any) -> Abonnement:
        if id_abonnement is None or not str(id_abonnement).strip():
            raise ValidationException("L'identifiant de l'abonnement est requis.")
        target = str(id_abonnement).strip()
        for ab in self.list_all():
            if str(ab.id_abonnement).strip() == target:
                return ab
        raise AbonnementNotFoundException("Abonnement introuvable.")

    def list_by_membre(self, id_membre: str) -> list[Abonnement]:
        if not isinstance(id_membre, str) or not id_membre.strip():
            raise ValidationException("L'identifiant du membre est requis.")
        target = id_membre.strip()
        return [ab for ab in self.list_all() if str(ab.id_membre).strip() == target]

    def add(self, abonnement: Abonnement) -> Abonnement:
        serialized = self._serialize(abonnement)
        if not str(abonnement.id_abonnement).strip() or not str(abonnement.id_membre).strip():
            raise ValidationException(
                "L'identifiant de l'abonnement et l'identifiant du membre sont obligatoires."
            )
        raw_items = self._read_raw()
        target_id = str(abonnement.id_abonnement).strip()

        for existing in raw_items:
            if str(existing.get("id_abonnement", "")).strip() == target_id:
                raise AbonnementAlreadyExistsException(
                    "Un abonnement avec cet identifiant existe déjà."
                )

        raw_items.append(serialized)
        self._write_raw(raw_items)
        return abonnement

    def update(self, abonnement: Abonnement) -> Abonnement:
        serialized = self._serialize(abonnement)
        raw_items = self._read_raw()
        target_id = str(abonnement.id_abonnement).strip()

        found_index: int | None = None
        for idx, existing in enumerate(raw_items):
            if str(existing.get("id_abonnement", "")).strip() == target_id:
                found_index = idx
                break

        if found_index is None:
            raise AbonnementNotFoundException("Abonnement introuvable pour la mise à jour.")

        raw_items[found_index] = serialized
        self._write_raw(raw_items)
        return abonnement