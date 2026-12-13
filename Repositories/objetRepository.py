import json
from pathlib import Path
from Exceptions.application_exceptions import *
from Models.Objet import Objet
from Enums.StatutObjet import StatutObjet



class objetRepository:
    def __init__(self, file_path: Path = Path("../data/catalogue_objet.json")) -> None:
        self._file_path = Path(file_path)

    def charger_objets(self) -> list[Objet]:
        # Si le fichier n'existe pas encore, on retourne une liste vide
        if not self._file_path.exists():
            return []

        with open(self._file_path, "r", encoding="utf-8") as fichier:
            try:
                donnees = json.load(fichier)
            except json.JSONDecodeError:
                return []

        liste_objets = []
        for d in donnees:
            objet = Objet(
                int(d["id_objet"]),
                d["nom"],
                d["description"],
                d["mat_benevole"],
                d["id_type_objet"]
            )
            if "statut" in d:
                objet.statut = StatutObjet(d["statut"])
            liste_objets.append(objet)
        return liste_objets

    def sauvegarder_objets(self, liste_objets: list[Objet]) -> None:
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

        donnees = []
        for o in liste_objets:
            # Gère la conversion proprement si statut/etat sont des Enums ou des strings
            statut_val = o.statut.value if hasattr(o.statut, "value") else str(o.statut)
            etat_val = o.etat.value if hasattr(o.etat, "value") else str(o.etat)

            donnees.append({
                "id_objet": o.id_objet,
                "nom": o.nom,
                "description": o.description,
                "mat_benevole": o.mat_benevole,
                "id_type_objet": o.id_type_objet,
                "etat": etat_val,
                "statut": statut_val
            })

        with open(self._file_path, "w", encoding="utf-8") as fichier:
            json.dump(donnees, fichier, indent=4, ensure_ascii=False)

    def find_objet_by_id(self, id_objet) -> Objet:
        try:
            value = int(id_objet)
        except (ValueError, TypeError):
            raise ValidationException("L'id de l'objet est invalide.")

        if value <= 0:
            raise ValidationException("L'id doit être supérieur à 0.")

        liste_objets = self.charger_objets()
        for o in liste_objets:
            if o.id_objet == value:
                return o

        raise ObjetNotFound("Objet introuvable.")


    def find_objet_by_type(self,id_type_objet) -> Objet:
        try:
            value = int(id_type_objet)
        except (ValueError, TypeError):
            raise ValidationException("L'id du type de l'objet introuvable.")

        if value <= 0:
            raise ValidationException("L'id du type doit être supérieur a 1.")

        liste_objets = self.charger_objets()
        for o in liste_objets:
            if o.id_type_objet == value:
                return o

        raise ObjetNotFound("Objet introuvable.")


    def find_objet_by_mat_benevole(self,mat_benevole) -> Objet:
        try:
            value = int(mat_benevole)
        except (ValueError, TypeError):
            raise ValidationException("Le matricule du benevole qui a créé l'objet existe pas ou c'est pas le bon mat.")

        if value <= 0:
            raise ValidationException("l'id du benevole doit être superieur a  1")


        liste_objets = self.charger_objets()
        for o in liste_objets:
            if o.mat_benevole == value:
                return o

        raise ObjetNotFound("Objet introuvable.")

repo = objetRepository()
objet = repo.find_objet_by_id(1)
print(objet.nom,objet.statut)

objets = repo.find_objet_by_type(35)
print(objets.nom,objets.statut)

obj = repo.find_objet_by_mat_benevole(4)
print(obj.nom,obj.statut)