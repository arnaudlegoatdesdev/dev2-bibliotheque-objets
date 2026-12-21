from contextlib import nullcontext
from datetime import date, datetime

from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet


class Emprunt:
    def __init__(self, id_emprunt, date_debut, date_prevu_retour, date_retour,id_benevole, ids_objets, id_membre,create_at: datetime | None = None,update_at: datetime | None = None):
        self.__id_emprunt = id_emprunt
        self.__date_debut = date_debut
        self.__date_prevu_retour = date_prevu_retour
        self.__date_retour = date_retour
        self.__a_ete_prolonge = False
        self.__etat_retour = None
        self.__id_benevole = id_benevole
        self.__ids_objets = ids_objets
        self.__caution_restituer = None
        self.__status_emprunt = StatutEmprunt.EN_COURS
        self.__id_membre = id_membre
        self.__create_at = create_at if create_at is not None else datetime.today()
        self.__update_at = update_at if update_at is not None else datetime.today()

    @property
    def id_emprunt(self) -> str:
        return self.__id_emprunt

    @property
    def date_debut(self) -> date:
        return self.__date_debut

    @date_debut.setter
    def date_debut(self,date_debut) -> None:
        self.__date_debut = date_debut

    @property
    def date_prevu_retour(self) -> date:
        return self.__date_prevu_retour

    @date_prevu_retour.setter
    def date_prevu_retour(self,date_prevu_retour) -> None:
        self.__date_prevu_retour= date_prevu_retour

    @property
    def date_retour(self) -> date | None:
        return self.__date_retour

    @date_retour.setter
    def date_retour(self,date_retour) -> None:
        self.__date_retour = date_retour

    @property
    def caution_restituer(self) -> int | None:
        return self.__caution_restituer

    @caution_restituer.setter
    def caution_restituer(self,caution_restituer) -> None:
        self.__caution_restituer = caution_restituer

    @property
    def status_emprunt(self) -> StatutEmprunt:
        return self.__status_emprunt

    @status_emprunt.setter
    def status_emprunt(self,status_emprunt: StatutEmprunt) -> None:
        self.__status_emprunt = status_emprunt

    @property
    def a_ete_prolonge(self) -> bool:
        return self.__a_ete_prolonge

    @a_ete_prolonge.setter
    def a_ete_prolonge(self,a_ete_prolonge) -> None:
        self.__a_ete_prolonge = a_ete_prolonge

    @property
    def etat_retour(self) -> int | None:
        return self.__etat_retour

    @etat_retour.setter
    def etat_retour(self,etat_retour) -> None:
        self.__etat_retour = etat_retour

    @property
    def id_benevole(self) -> int:
        return self.__id_benevole

    @property
    def ids_objets(self) -> list:
        return self.__ids_objets

    @property
    def id_membre(self) -> int:
        return self.__id_membre

    @property
    def create_at(self) -> datetime:
        return self.__create_at

    @property
    def update_at(self) -> datetime:
        return self.__update_at

    @update_at.setter
    def update_at(self, valeur) -> None:
        self.__update_at = valeur

    def __str__(self):
        pass

    def est_en_retard(self, date_du_jour: date | None = None) -> bool:

        """
        PRE : L'emprunt a une date de retour prévue. Si aucune date n'est
        fournie, la méthode utilise la date d'aujourd'hui.
        POST : Renvoie True si l'objet est encore sorti et que l'échéance
        est dépassée. Renvoie False sinon.
        """

        if date_du_jour is None:
            date_du_jour = date.today()

        return self.date_retour is None and date_du_jour > self.date_prevu_retour

    def enregistrer_retour(self, date_du_retour: date) -> None:

        """
        PRE : La date du retour est fournie.
        POST : Enregistre la date du retour et passe le statut à RETOURNE.
        Si un retour existe déjà, lève ValueError et conserve la première date.
        """

        if self.date_retour is not None:
            raise ValueError("Cet emprunt a déjà été rendu.")
        else:
            self.date_retour = date_du_retour
            self.status_emprunt = StatutEmprunt.RETOURNE
