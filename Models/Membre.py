
from datetime import datetime


from datetime import datetime


class Membre:
    def __init__(
        self,
        id_membre: str,
        nom: str,
        prenom: str,
        tel: int | str,
        adresse: str,
        email: str,
        image: str | None,
        mat_benevole: str,
        create_at: datetime | None = None,
        update_at: datetime | None = None
    ) -> None:
        self.__id = id_membre
        self.__nom = nom
        self.__prenom = prenom
        self.__tel = tel
        self.__adresse = adresse
        self.__email = email
        self.__image = image
        self.__mat_benevole = mat_benevole
        self.__create_at = create_at if create_at is not None else datetime.today()
        self.__update_at = update_at if update_at is not None else datetime.today()

    @property
    def id_membre(self) -> str:
        return self.__id

    @property
    def nom(self) -> str:
        return self.__nom

    @nom.setter
    def nom(self, nom: str) -> None:
        self.__nom = nom

    @property
    def prenom(self) -> str:
        return self.__prenom

    @prenom.setter
    def prenom(self, prenom: str) -> None:
        self.__prenom = prenom

    @property
    def tel(self) -> int | str:
        return self.__tel

    @tel.setter
    def tel(self, tel: int | str) -> None:
        self.__tel = tel

    @property
    def image(self) -> str | None:
        return self.__image

    @image.setter
    def image(self, image: str | None) -> None:
        self.__image = image

    @property
    def adresse(self) -> str:
        return self.__adresse

    @adresse.setter
    def adresse(self, adresse: str) -> None:
        self.__adresse = adresse

    @property
    def email(self) -> str:
        return self.__email

    @email.setter
    def email(self, email: str) -> None:
        self.__email = email

    @property
    def mat_benevole(self) -> str:
        return self.__mat_benevole

    @property
    def create_at(self) -> datetime:
        return self.__create_at

    @property
    def update_at(self) -> datetime:
        return self.__update_at

    @update_at.setter
    def update_at(self, valeur: datetime) -> None:
        self.__update_at = valeur

    def __str__(self) -> str:
        pass