from enum import StrEnum

class StatutReservation(StrEnum):
    CONFIRMEE = "Confirmée"
    ANNULEE = "Annulée"
    EXPIREE = "Expirée"
    TERMINEE = "Terminée"