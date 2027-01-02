from datetime import datetime

from datetime import date, datetime


def _parse_datetime(value: datetime | date | str, label: str) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{label} invalide.") from exc
    raise ValueError(f"{label} invalide.")


class Sauvegarde:
    def __init__(
        self,
        id_sauvegarde: str,
        titre: str,
        description: str,
        date: datetime | date | str,
        url: str,
        id_benevole: str,
        create_at: datetime | str | None = None,
        update_at: datetime | str | None = None,
    ) -> None:
        self.__id_sauvegarde = self._valider_texte(id_sauvegarde, "id_sauvegarde")
        self.__titre = self._valider_texte(titre, "titre")
        self.__description = "" if description is None else str(description).strip()
        self.__date = _parse_datetime(date, "date")
        self.__url = self._valider_url(url)
        self.__id_benevole = self._valider_texte(id_benevole, "id_benevole").upper()

        now = datetime.now()
        self.__create_at = (
            now if create_at is None else _parse_datetime(create_at, "create_at")
        )
        self.__update_at = (
            self.__create_at
            if update_at is None
            else _parse_datetime(update_at, "update_at")
        )

    @staticmethod
    def _valider_texte(valeur: object, champ: str) -> str:
        if not isinstance(valeur, str) or not valeur.strip():
            raise ValueError(f"Le champ {champ} est obligatoire.")
        return valeur.strip()

    @staticmethod
    def _valider_url(valeur: object) -> str:
        url = Sauvegarde._valider_texte(valeur, "url")
        if url.startswith(("https://", "http://", "file://")):
            return url
        # Si tu veux garder la validation stricte du domaine, laisse lever ValueError
        # et normalise uniquement dans SauvegardeService / _CreerSauvegardeDialog.
        raise ValueError(
            "L'URL de sauvegarde doit commencer par http://, https:// ou file://."
        )

    @property
    def id_sauvegarde(self) -> str:
        return self.__id_sauvegarde

    @property
    def titre(self) -> str:
        return self.__titre

    @titre.setter
    def titre(self, valeur: str) -> None:
        self.__titre = self._valider_texte(valeur, "titre")

    @property
    def description(self) -> str:
        return self.__description

    @description.setter
    def description(self, valeur: str | None) -> None:
        self.__description = "" if valeur is None else str(valeur).strip()

    @property
    def date(self) -> datetime:
        return self.__date

    @date.setter
    def date(self, valeur: datetime | date | str) -> None:
        self.__date = _parse_datetime(valeur, "date")

    @property
    def url(self) -> str:
        return self.__url

    @url.setter
    def url(self, valeur: str) -> None:
        self.__url = self._valider_url(valeur)

    @property
    def id_benevole(self) -> str:
        return self.__id_benevole

    @property
    def create_at(self) -> datetime:
        return self.__create_at

    @property
    def update_at(self) -> datetime:
        return self.__update_at

    @update_at.setter
    def update_at(self, valeur: datetime | str) -> None:
        self.__update_at = _parse_datetime(valeur, "update_at")

    def __str__(self) -> str:
        return f"[{self.__id_sauvegarde}] {self.__titre} ({self.__date:%Y-%m-%d %H:%M})"