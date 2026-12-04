import json
from pathlib import Path

from Exceptions.application_exceptions import *
from Models.Membre import Membre
import re


class MemberRepository:
    def __init__(self, file_path: Path = Path("../data/membre.json")) -> None:
        self._file_path = Path(file_path)

    def charger_membres(self) -> list[Membre]:
        # Si le fichier n'existe pas encore, on retourne une liste vide
        if not self._file_path.exists():
            return []

        with open(self._file_path, "r", encoding="utf-8") as fichier:
            donnees = json.load(fichier)

        liste_membres = []
        for d in donnees:
            # On reconstruit chaque objet Membre à partir du dictionnaire JSON
            membre = Membre(
                d["id"],
                d["nom"],
                d["prenom"],
                d["tel"],
                d["adresse"],
                d["email"],
                d["image"],
                d["mat_benevole"]
            )
            liste_membres.append(membre)

        return liste_membres

    def sauvegarder_membres(self, liste_membres: list[Membre]) -> None:
        # Crée automatiquement le dossier "data" s'il n'existe pas encore
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

        # On transforme chaque objet Membre en dictionnaire (attention : m.id et non m.id_membre)
        donnees = []
        for m in liste_membres:
            donnees.append({
                "id":  m.id_membre,
                "nom": m.nom,
                "prenom": m.prenom,
                "tel": m.tel,
                "adresse": m.adresse,
                "email": m.email,
                "image": m.image,
                "mat_benevole": m.mat_benevole
            })

        with open(self._file_path, "w", encoding="utf-8") as fichier:
            json.dump(donnees, fichier, indent=4, ensure_ascii=False)


    def find_member_by_email(self,value):
        email = value.strip().lower()
        liste_membre = self.charger_membres()
        # 1. Vérification que c'est bien un format d'email valide (ex: nom@domaine.com)
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            raise ValidationException("Format d'adresse email invalide.")

        # 2. Recherche du membre dans liste_membres
        member = ""
        for m in liste_membre:
            if m.email.strip().lower() == email:
                member = m
                return member

        raise MembreNotFoundException("utilisateur introuvable.")



    def find_member_by_id(self,id):
        try:
            value = int(id)
        except ValueError:
            raise ValidationException("L'id est invalide")

        liste_membre = self.charger_membres()
        if not value :
            raise ValidationException("l'id invalide.")

        # 2. Recherche du membre dans liste_membres
        member = ""
        for m in liste_membre:
            if m.id_membre == value:
                member = m
                return member

        raise MembreNotFoundException (" utilisateur not found")



