import json
from pathlib import Path
from Exceptions.application_exceptions import *
from Models.Type_Objet import Type_Objet


class typeObjetRepository:
    def __init__(self, file_path: Path = Path("../data/type_objet.json")) -> None:
        self._file_path = Path(file_path)

    def charger_types_objets(self) -> list[TypeObjet]:
        # Si le fichier n'existe pas encore, on retourne une liste vide
        if not self._file_path.exists():
            return []

        with open(self._file_path, "r", encoding="utf-8") as fichier:
            try:
                donnees = json.load(fichier)
            except json.JSONDecodeError:
                return []

        liste_types = []
        for d in donnees:
            type_objet = Type_Objet(
                int(d["id_type_objet"]),
                d["titre"],
                d["description"],
                d["piece_manquante_possible"],
                d["id_administrateur"]

            )
            liste_types.append(type_objet)

        return liste_types

    def sauvegarder_types_objets(self, liste_types: list[TypeObjet]) -> None:
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

        donnees = []
        for t in liste_types:
            donnees.append({
                "id_type_objet": t.id_type_objet,
                "titre": t.titre,
                "description": t.description,
                "piece_manquante_possible": t.piece_manquante_possible,
                "id_administrateur": t.id_administrateur
            })

        with open(self._file_path, "w", encoding="utf-8") as fichier:
            json.dump(donnees, fichier, indent=4, ensure_ascii=False)


    def find_type_by_id(self, id_type_objet) -> TypeObjet:
        try:
            value = int(id_type_objet)
        except (ValueError, TypeError):
            raise ValidationException("L'id du type d'objet est invalide.")

        if value <= 0:
            raise ValidationException("L'id doit être supérieur à 0.")

        liste_types = self.charger_types_objets()
        for t in liste_types:
            if t.id_type_objet == value:
                return t

        raise TypeObjetNotFound("Type d'objet introuvable.")
