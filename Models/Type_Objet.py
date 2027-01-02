from datetime import datetime


class Type_Objet:
    def __init__(self, id_type_objet,titre,description,piece_manquante_possible,id_administrateur,create_at: datetime | None = None,update_at: datetime | None = None) -> None:
        self.__id_type_objet = id_type_objet
        self.__titre = titre
        self.__description = description
        self.__piece_manquante_possible = piece_manquante_possible
        self.__id_administrateur = id_administrateur
        self.__create_at = create_at if create_at is not None else datetime.today()
        self.__update_at = update_at if update_at is not None else datetime.today()

    @property
    def id_type_objet(self) -> str:
        return self.__id_type_objet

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
    def piece_manquante_possible(self) -> bool:
        return self.__piece_manquante_possible

    @piece_manquante_possible.setter
    def piece_manquante_possible(self, value) -> None:
        self.__piece_manquante_possible = value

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