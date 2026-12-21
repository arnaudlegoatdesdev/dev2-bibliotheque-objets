from datetime import date, datetime, time
from Enums.StatutReservation import StatutReservation


class Reservations:
    def __init__(
        self, id_reservation, date_reservation, date_prevu_emprunt, date_prevu_retour,
        id_membre, id_benevole, ids_objets, create_at=None, update_at=None, *,
        heure_debut=None, heure_fin=None, statut=StatutReservation.CONFIRMEE,
    ):
        if not isinstance(ids_objets, list) or not ids_objets:
            raise ValueError("Il faut au moins un exemplaire")

        if date_prevu_retour < date_prevu_emprunt:
            raise ValueError("Le retour ne peut pas précéder le retrait")

        if (heure_debut is None) != (heure_fin is None):
            raise ValueError("Les deux heures de permanence sont nécessaires")

        if heure_debut is not None and heure_debut >= heure_fin:
            raise ValueError("La permanence doit finir après son début")

        self.__heure_debut = heure_debut
        self.__heure_fin = heure_fin
        self.__id_reservation = id_reservation
        self.__date_reservation = date_reservation
        self.__date_prevu_emprunt = date_prevu_emprunt
        self.__date_prevu_retour = date_prevu_retour
        self.__id_membre = id_membre
        self.__id_benevole = id_benevole
        self.__ids_objets = ids_objets
        self.__statut = StatutReservation(statut)
        self.__create_at = create_at if create_at is not None else datetime.today()
        self.__update_at = update_at if update_at is not None else datetime.today()

    @property
    def id_reservation(self) -> str:
        return self.__id_reservation

    @property
    def date_reservation(self) -> date:
        return self.__date_reservation

    @date_reservation.setter
    def date_reservation(self, date_reservation) -> None:
        self.__date_reservation = date_reservation

    @property
    def date_prevu_emprunt(self) -> date:
        return self.__date_prevu_emprunt

    @property
    def date_prevu_retour(self) -> date:
        return self.__date_prevu_retour

    @date_prevu_emprunt.setter
    def date_prevu_emprunt(self,date_prevu_emprunt) -> None:
        self.__date_prevu_emprunt = date_prevu_emprunt

    @property
    def id_membre(self) -> str:
        return self.__id_membre

    @property
    def id_benevole(self) -> str:
        return self.__id_benevole

    @property
    def ids_objets(self) -> list:
        return self.__ids_objets

    @property
    def create_at(self) -> datetime:
        return self.__create_at

    @property
    def update_at(self) -> datetime:
        return self.__update_at

    @property
    def statut(self) -> StatutReservation:
        return self.__statut

    @update_at.setter
    def update_at(self, valeur) -> None:
        self.__update_at = valeur

    @property
    def heure_debut(self) -> time | None:
        return self.__heure_debut

    @property
    def heure_fin(self) -> time | None:
        return self.__heure_fin

    def est_echue(self, maintenant):
        if self.statut != StatutReservation.CONFIRMEE:
            return False
        if not maintenant.date() == self.date_prevu_emprunt:
            return maintenant.date() > self.date_prevu_emprunt
        return self.heure_fin is not None and maintenant.time() >= self.heure_fin

    def cloturer(self, statut, maintenant):
        if self.statut != StatutReservation.CONFIRMEE:
            raise ValueError("Cette réservation est déjà terminée.")
        statut = StatutReservation(statut)
        if statut == StatutReservation.CONFIRMEE:
            raise ValueError("Statut invalide.")
        self.__statut = statut
        self.__update_at = maintenant