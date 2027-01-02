from datetime import datetime


class Categorie_Valeur:
    def __init__(self, id_categorie,titre,description,montant_caution,id_administrateur,create_at: datetime | None = None,update_at: datetime | None = None) -> None:
        self.__id_categorie = id_categorie
        self.__titre = titre
        self.__description = description
        self.__montant_caution = montant_caution
        self.__id_administrateur = id_administrateur
        self.__create_at = create_at if create_at is not None else datetime.today()
        self.__update_at = update_at if update_at is not None else datetime.today()

    @property
    def id_categorie(self) -> str:
        return self.__id_categorie

    @property
    def titre(self) -> str:
        return self.__titre

    @titre.setter
    def titre(self, titre) -> None:
        self.__titre = titre

    @property
    def description(self) -> str:
        return self.__description

    @description.setter
    def description(self, description) -> None:
        self.__description = description

    @property
    def montant_caution(self) -> int:
        return self.__montant_caution

    @montant_caution.setter
    def montant_caution(self, montant_caution: int) -> None:
        valeur = int(montant_caution)
        if valeur < 0:
            raise ValueError("Le montant de caution ne peut pas être négatif.")
        self.__montant_caution = valeur
        self.__update_at = datetime.now()

    @property
    def id_administrateur(self) -> str:
        return self.__id_administrateur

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
