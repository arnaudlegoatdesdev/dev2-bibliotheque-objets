import json
import os
from contextlib import suppress
from datetime import date, datetime, time
from pathlib import Path
from tempfile import NamedTemporaryFile

from Exceptions.application_exceptions import JsonFormatException, StorageException
from Models.Reservations import Reservations


class ReservationRepository:
    def __init__(self, chemin="data/reservation.json"):
        self._chemin = Path(chemin)

    def _lire(self):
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

    def lister(self):
        reservations = []
        for ligne in self._lire():
            try:
                debut = ligne.get("heure_debut")
                fin = ligne.get("heure_fin")
                creation = ligne.get("create_at")
                modification = ligne.get("update_at")

                reservation = Reservations(
                    id_reservation=ligne["id_reservation"],
                    date_reservation=date.fromisoformat(ligne["date_reservation"]),
                    date_prevu_emprunt=date.fromisoformat(ligne["date_prevu_emprunt"]),
                    date_prevu_retour=date.fromisoformat(ligne["date_prevu_retour"]),
                    id_membre=ligne["id_membre"],
                    id_benevole=ligne["id_benevole"],
                    ids_objets=ligne["ids_objets"],
                    statut=ligne["statut"],
                    heure_debut=time.fromisoformat(debut) if debut is not None else None,
                    heure_fin=time.fromisoformat(fin) if fin is not None else None,
                    create_at=datetime.fromisoformat(creation) if creation else None,
                    update_at=datetime.fromisoformat(modification) if modification else None,
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise JsonFormatException(
                    "Une réservation enregistrée est invalide."
                ) from exc

            reservations.append(reservation)

        return reservations

    def get_by_id(self, id_reservation):
        for reservation in self.lister():
            if reservation.id_reservation == id_reservation:
                return reservation

        raise ValueError("Réservation introuvable.")

    def enregistrer(self, reservation):
        ligne = {
            "id_reservation": reservation.id_reservation,
            "date_reservation": reservation.date_reservation.isoformat(),
            "date_prevu_emprunt": reservation.date_prevu_emprunt.isoformat(),
            "date_prevu_retour": reservation.date_prevu_retour.isoformat(),
            "id_membre": reservation.id_membre,
            "id_benevole": reservation.id_benevole,
            "ids_objets": reservation.ids_objets,
            "statut": reservation.statut.value,
            "heure_debut": reservation.heure_debut.isoformat() if reservation.heure_debut else None,
            "heure_fin": reservation.heure_fin.isoformat() if reservation.heure_fin else None,
            "create_at": reservation.create_at.isoformat(),
            "update_at": reservation.update_at.isoformat(),
        }

        lignes = self._lire()
        for index, ancienne_ligne in enumerate(lignes):
            if ancienne_ligne["id_reservation"] == reservation.id_reservation:
                lignes[index] = ligne
                break
        else:
            lignes.append(ligne)

        temporaire = None
        try:
            self._chemin.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self._chemin.parent, delete=False,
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