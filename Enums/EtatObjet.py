from enum import StrEnum


class EtatObjet(StrEnum):
  BON_ETAT = "Bon_état"
  ENDOMMAGE = "Endommage"
  INCOMPLETE = "Incomplet"
  HORS_SERVICE = "Hors_service"
  EN_REPARATION = "En_réparation"
  USURE_NORMALE = "Usure normale"