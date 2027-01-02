from Enums.EtatObjet import EtatObjet
from Exceptions.application_exceptions import *
from Models.Objet import Objet
from Enums.StatutObjet import StatutObjet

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


def _parse_enum(enum_cls: Any, raw_value: Any, default: Any) -> Any:
    if isinstance(raw_value, enum_cls):
        return raw_value
    if raw_value is None:
        return default
    text = str(raw_value).strip()
    for member in enum_cls:
        if member.value == text or member.name == text:
            return member
    return enum_cls(text)


def _parse_datetime(raw_value: Any) -> datetime | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, datetime):
        return raw_value
    if isinstance(raw_value, str) and raw_value.strip():
        return datetime.fromisoformat(raw_value.strip())
    raise ValueError("Format de date/heure invalide.")


class ObjetRepository:
    """Dépôt JSON pour le catalogue d'objets (`Objet`)."""

    REQUIRED_KEYS = {
        "id_objet",
        "nom",
        "description",
        "mat_benevole",
        "id_type_objet",
        "id_categorie_valeur",
    }

    def __init__(self, file_path: str | Path = Path("data/catalogue_objet.json")) -> None:
        if not file_path or not str(file_path).strip():
            raise ValidationException(
                "Le chemin du fichier JSON du catalogue d'objets est invalide."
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
                "Impossible d'initialiser le fichier du catalogue d'objets."
            ) from exc

    def _write_raw(self, raw_items: list[dict[str, Any]]) -> None:
        temp_path: Path | None = None
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(raw_items, indent=2, ensure_ascii=False)

            fd, temp_name = tempfile.mkstemp(
                prefix=".catalogue_",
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
                "Erreur lors de l'écriture du catalogue d'objets sur le disque."
            ) from exc

    def _read_raw(self) -> list[dict[str, Any]]:
        self._ensure_storage_exists()
        try:
            content = self._file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageException(
                "Impossible de lire le fichier JSON du catalogue d'objets."
            ) from exc

        if not content.strip():
            raise JsonFormatException("Le fichier JSON du catalogue d'objets est vide.")

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise JsonFormatException(
                "Le fichier JSON du catalogue d'objets est mal formaté."
            ) from exc

        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise JsonFormatException(
                "La structure du fichier JSON du catalogue d'objets est invalide."
            )

        return data

    def _serialize(self, objet: Objet) -> dict[str, Any]:
        if not isinstance(objet, Objet):
            raise ValidationException(
                "L'objet fourni n'est pas une instance valide de Objet."
            )
        statut_val = (
            objet.statut.value if hasattr(objet.statut, "value") else str(objet.statut)
        )
        etat_val = objet.etat.value if hasattr(objet.etat, "value") else str(objet.etat)
        return {
            "id_objet": objet.id_objet,
            "nom": objet.nom,
            "description": objet.description,
            "mat_benevole": objet.mat_benevole,
            "id_type_objet": objet.id_type_objet,
            "id_categorie_valeur": objet.id_categorie_valeur,
            "etat": etat_val,
            "statut": statut_val,
            "create_at": _serialize_date_or_datetime(objet.create_at),
            "update_at": _serialize_date_or_datetime(objet.update_at),
        }

    def _deserialize(self, raw: dict[str, Any]) -> Objet:
        if not self.REQUIRED_KEYS.issubset(raw.keys()):
            raise JsonFormatException("Un objet est incomplet dans le JSON.")

        try:
            etat = _parse_enum(EtatObjet, raw.get("etat"), EtatObjet.BON_ETAT)
            statut = _parse_enum(StatutObjet, raw.get("statut"), StatutObjet.DISPONIBLE)
            create_dt = _parse_datetime(raw.get("create_at"))
            update_dt = _parse_datetime(raw.get("update_at"))

            objet = Objet(
                id_objet=self._parse_id(raw["id_objet"], "L'id de l'objet"),
                nom=str(raw["nom"]),
                description=str(raw["description"]),
                mat_benevole=str(raw["mat_benevole"]).strip(),
                id_type_objet=self._parse_id(
                    raw["id_type_objet"], "L'id du type de l'objet"
                ),
                id_categorie_valeur=self._parse_id(
                    raw["id_categorie_valeur"], "L'id de la catégorie de valeur"
                ),
                create_at=create_dt,
                update_at=update_dt,
            )
            if hasattr(objet, "etat"):
                objet.etat = etat
            if hasattr(objet, "statut"):
                objet.statut = statut
            return objet
        except (ValueError, TypeError, ValidationException) as exc:
            raise JsonFormatException("Impossible de désérialiser un objet.") from exc

    @staticmethod
    def _parse_id(value: Any, label: str) -> str:
        if value is None or isinstance(value, bool):
            raise ValidationException(f"{label} est invalide.")
        parsed = str(value).strip()
        if not parsed:
            raise ValidationException(f"{label} est invalide.")
        return parsed

    @staticmethod
    def _parse_positive_int(value: Any, label: str) -> int:
        if isinstance(value, bool):
            raise ValidationException(f"{label} est invalide.")
        try:
            parsed = int(value)
        except (ValueError, TypeError) as exc:
            raise ValidationException(f"{label} est invalide.") from exc
        if parsed <= 0:
            raise ValidationException(f"{label} doit être supérieur à 0.")
        return parsed

    def list_all(self) -> list[Objet]:
        return [self._deserialize(item) for item in self._read_raw()]

    def get_by_id(self, id_objet: Any) -> Objet:
        target = self._parse_id(id_objet, "L'id de l'objet")
        for objet in self.list_all():
            if str(objet.id_objet).strip() == target:
                return objet
        raise ObjetNotFound("Objet introuvable.")

    def add(self, objet: Objet) -> Objet:
        serialized = self._serialize(objet)
        target_id = self._parse_id(objet.id_objet, "L'id de l'objet")
        target_type = self._parse_id(objet.id_type_objet, "L'id du type de l'objet")
        target_cat = self._parse_id(
            objet.id_categorie_valeur, "L'id de la catégorie de valeur"
        )
        serialized["id_objet"] = target_id
        serialized["id_type_objet"] = target_type
        serialized["id_categorie_valeur"] = target_cat
        if not str(objet.nom).strip():
            raise ValidationException("Le nom de l'objet est obligatoire.")

        raw_items = self._read_raw()
        for existing in raw_items:
            if str(existing.get("id_objet", "")).strip() == target_id:
                raise ObjetAlreadyExistsException(
                    f"Un objet avec l'identifiant {target_id} existe déjà."
                )

        raw_items.append(serialized)
        self._write_raw(raw_items)
        return objet

    def update(self, objet: Objet) -> Objet:
        serialized = self._serialize(objet)
        target_id = self._parse_id(objet.id_objet, "L'id de l'objet")
        serialized["id_objet"] = target_id
        raw_items = self._read_raw()

        for idx, existing in enumerate(raw_items):
            existing_id = existing.get("id_objet")
            if (
                existing_id is not None
                and not isinstance(existing_id, bool)
                and str(existing_id).strip() == target_id
            ):
                raw_items[idx] = serialized
                self._write_raw(raw_items)
                return objet

        raise ObjetNotFound("Objet introuvable pour la mise à jour.")

    def find_by_type(self, id_type_objet: Any) -> list[Objet]:
        target_type = self._parse_id(id_type_objet, "L'id du type de l'objet")
        matches = [
            o for o in self.list_all() if str(o.id_type_objet).strip() == target_type
        ]
        if not matches:
            raise ObjetNotFound("Aucun objet trouvé pour ce type.")
        return matches

    def find_by_categorie_valeur(self, id_categorie_valeur: Any) -> list[Objet]:
        target_cat = self._parse_id(
            id_categorie_valeur, "L'id de la catégorie de valeur"
        )
        matches = [
            o
            for o in self.list_all()
            if str(o.id_categorie_valeur).strip() == target_cat
        ]
        if not matches:
            raise ObjetNotFound("Aucun objet trouvé pour cette catégorie de valeur.")
        return matches

    def find_by_mat_benevole(self, mat_benevole: Any) -> list[Objet]:
        if mat_benevole is None or not str(mat_benevole).strip():
            raise ValidationException("Le matricule du bénévole est invalide.")
        target_mat = str(mat_benevole).strip().upper()
        matches = [
            o
            for o in self.list_all()
            if str(o.mat_benevole).strip().upper() == target_mat
        ]
        if not matches:
            raise ObjetNotFound("Aucun objet trouvé pour ce matricule bénévole.")
        return matches

    # Compatibilité avec l'API précédente
    def charger_objets(self) -> list[Objet]:
        return self.list_all()

    def sauvegarder_objets(self, liste_objets: list[Objet]) -> None:
        self._write_raw([self._serialize(item) for item in liste_objets])

    def find_objet_by_id(self, id_objet: Any) -> Objet:
        return self.get_by_id(id_objet)

    def find_objet_by_type(self, id_type_objet: Any) -> list[Objet]:
        return self.find_by_type(id_type_objet)

    def find_objet_by_mat_benevole(self, mat_benevole: Any) -> list[Objet]:
        return self.find_by_mat_benevole(mat_benevole)
