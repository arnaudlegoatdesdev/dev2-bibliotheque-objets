
from Exceptions.application_exceptions import JsonFormatException, StorageException
from Models.Reservations import Reservations

from contextlib import suppress
from datetime import date, datetime, time
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any



class ReservationRepository:
    """Dépôt JSON atomique pour les réservations."""

    def __init__(self, chemin: str | Path = Path("data/reservation.json")) -> None:
        self._chemin = Path(chemin)

    def _lire(self) -> list[dict[str, Any]]:
        try:
            with self._chemin.open(encoding="utf-8") as fichier:
                lignes = json.load(fichier)
        except FileNotFoundError:
            return []
        except (json.JSONDecodeError, UnicodeError) as exc:
            raise JsonFormatException(
                "Le fichier des réservations est mal formaté."
            ) from exc
        except OSError as exc:
            raise StorageException("Impossible de lire les réservations.") from exc

        if not isinstance(lignes, list) or any(
            not isinstance(ligne, dict) or not ligne.get("id_reservation")
            for ligne in lignes
        ):
            raise JsonFormatException(
                "Le fichier doit contenir une liste de réservations."
            )

        return lignes

    @staticmethod
    def _construire_reservation(ligne: dict[str, Any]) -> Reservations:
        try:
            debut = ligne.get("heure_debut")
            fin = ligne.get("heure_fin")
            creation = ligne.get("create_at")
            modification = ligne.get("update_at")
            statut_raw = ligne["statut"]
            statut = getattr(statut_raw, "value", statut_raw)

            return Reservations(
                id_reservation=ligne["id_reservation"],
                date_reservation=date.fromisoformat(ligne["date_reservation"]),
                date_prevu_emprunt=date.fromisoformat(ligne["date_prevu_emprunt"]),
                date_prevu_retour=date.fromisoformat(ligne["date_prevu_retour"]),
                id_membre=ligne["id_membre"],
                id_benevole=ligne["id_benevole"],
                ids_objets=list(ligne.get("ids_objets") or []),
                statut=statut,
                heure_debut=time.fromisoformat(debut) if debut else None,
                heure_fin=time.fromisoformat(fin) if fin else None,
                create_at=datetime.fromisoformat(creation) if creation else None,
                update_at=datetime.fromisoformat(modification) if modification else None,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise JsonFormatException(
                "Une réservation enregistrée est invalide."
            ) from exc

    @staticmethod
    def _serialiser_reservation(reservation: Reservations) -> dict[str, Any]:
        statut = reservation.statut
        statut_valeur = statut.value if hasattr(statut, "value") else statut
        now_iso = datetime.now().isoformat()

        return {
            "id_reservation": reservation.id_reservation,
            "date_reservation": reservation.date_reservation.isoformat(),
            "date_prevu_emprunt": reservation.date_prevu_emprunt.isoformat(),
            "date_prevu_retour": reservation.date_prevu_retour.isoformat(),
            "id_membre": reservation.id_membre,
            "id_benevole": reservation.id_benevole,
            "ids_objets": list(reservation.ids_objets),
            "statut": statut_valeur,
            "heure_debut": (
                reservation.heure_debut.isoformat()
                if reservation.heure_debut is not None
                else None
            ),
            "heure_fin": (
                reservation.heure_fin.isoformat()
                if reservation.heure_fin is not None
                else None
            ),
            "create_at": (
                reservation.create_at.isoformat()
                if reservation.create_at is not None
                else now_iso
            ),
            "update_at": (
                reservation.update_at.isoformat()
                if reservation.update_at is not None
                else now_iso
            ),
        }

    def lister(self) -> list[Reservations]:
        return [self._construire_reservation(ligne) for ligne in self._lire()]

    def get_by_id(self, id_reservation: str) -> Reservations | None:
        if not isinstance(id_reservation, str) or not id_reservation.strip():
            return None
        cible = id_reservation.strip()
        for ligne in self._lire():
            if ligne.get("id_reservation") == cible:
                return self._construire_reservation(ligne)
        return None

    def list_by_objet(self, id_objet: Any) -> list[Reservations]:
        resultats: list[Reservations] = []
        for ligne in self._lire():
            ids_objets = ligne.get("ids_objets") or []
            if id_objet in ids_objets:
                resultats.append(self._construire_reservation(ligne))
        return resultats

    def enregistrer(self, reservation: Reservations) -> Reservations:
        ligne = self._serialiser_reservation(reservation)
        lignes = self._lire()

        for index, ancienne_ligne in enumerate(lignes):
            if ancienne_ligne["id_reservation"] == ligne["id_reservation"]:
                lignes[index] = ligne
                break
        else:
            lignes.append(ligne)

        temporaire: Path | None = None
        try:
            self._chemin.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._chemin.parent,
                delete=False,
            ) as fichier:
                temporaire = Path(fichier.name)
                json.dump(lignes, fichier, indent=2, ensure_ascii=False)
                fichier.flush()
                os.fsync(fichier.fileno())

            temporaire.replace(self._chemin)
        except (OSError, TypeError, ValueError) as exc:
            raise StorageException(
                "Impossible de sauvegarder les réservations."
            ) from exc
        finally:
            if temporaire is not None:
                with suppress(OSError):
                    temporaire.unlink(missing_ok=True)

        return reservation