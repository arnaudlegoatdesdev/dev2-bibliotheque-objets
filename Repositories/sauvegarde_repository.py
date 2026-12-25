from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from Models.Sauvegarde import Sauvegarde


class SauvegardeRepository:
    def __init__(self, fichier_json: str | Path = "data/sauvegardes.json") -> None:
        self._fichier = Path(fichier_json)

    @property
    def fichier(self) -> Path:
        return self._fichier

    def _assurer_fichier(self) -> None:
        self._fichier.parent.mkdir(parents=True, exist_ok=True)
        if not self._fichier.exists():
            self._ecrire_atomique([])

    def _ecrire_atomique(self, donnees: list[dict[str, Any]]) -> None:
        self._fichier.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(donnees, ensure_ascii=False, indent=2).encode("utf-8")

        fd, tmp_path_str = tempfile.mkstemp(
            prefix=f".{self._fichier.name}.",
            suffix=".tmp",
            dir=str(self._fichier.parent),
        )
        tmp_path = Path(tmp_path_str)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self._fichier)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _to_dict(sauvegarde: Sauvegarde) -> dict[str, Any]:
        return {
            "id_sauvegarde": sauvegarde.id_sauvegarde,
            "titre": sauvegarde.titre,
            "description": sauvegarde.description,
            "date": sauvegarde.date.isoformat(),
            "url": sauvegarde.url,
            "id_benevole": sauvegarde.id_benevole,
            "create_at": sauvegarde.create_at.isoformat(),
            "update_at": sauvegarde.update_at.isoformat(),
        }

    @staticmethod
    def _from_dict(data: dict[str, Any]) -> Sauvegarde:
        return Sauvegarde(
            id_sauvegarde=data["id_sauvegarde"],
            titre=data["titre"],
            description=data.get("description", ""),
            date=data["date"],
            url=data["url"],
            id_benevole=data["id_benevole"],
            create_at=data.get("create_at"),
            update_at=data.get("update_at"),
        )

    def _charger_brut(self) -> list[dict[str, Any]]:
        self._assurer_fichier()
        contenu = self._fichier.read_text(encoding="utf-8").strip()
        if not contenu:
            return []
        donnees = json.loads(contenu)
        if not isinstance(donnees, list):
            raise ValueError("Le fichier de sauvegardes doit contenir une liste JSON.")
        return donnees

    def lister(self) -> list[Sauvegarde]:
        return [self._from_dict(item) for item in self._charger_brut()]

    def get_by_id(self, id_sauvegarde: Any) -> Sauvegarde | None:
        cible = str(id_sauvegarde).strip()
        for item in self._charger_brut():
            if str(item.get("id_sauvegarde", "")).strip() == cible:
                return self._from_dict(item)
        return None

    def enregistrer(self, sauvegarde: Sauvegarde) -> Sauvegarde:
        donnees = self._charger_brut()
        cible = sauvegarde.id_sauvegarde
        nouveau_dict = self._to_dict(sauvegarde)

        remplace = False
        for index, item in enumerate(donnees):
            if str(item.get("id_sauvegarde", "")).strip() == cible:
                donnees[index] = nouveau_dict
                remplace = True
                break

        if not remplace:
            donnees.append(nouveau_dict)

        self._ecrire_atomique(donnees)
        return sauvegarde
