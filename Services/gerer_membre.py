import os
from Enums.StatutAbonnement import StatutAbonnement
from datetime import datetime
from Models.Abonnement import  Abonnement
from Models.Membre import Membre
liste_membres = []

def charger_membre():
    if not os.path.exists("membre.txt"):
        print("aucun fichier membre existant")
        return
    with open("membre.txt","r") as fichier:
        for li in fichier:
            ligne = li.strip().split(";")
            if len(ligne) == 8:
                membre  = Membre(ligne[0], ligne[1],ligne[2],ligne[3],ligne[4],ligne[5],ligne[6],ligne[7])
                liste_membres.append(membre)

def sauvegarder_membre():
    with open("membre.txt","w") as fichier:
        for i in liste_membres:
            fichier.write(f"{i.id_membre};{i.nom};{i.prenom};{i.tel};{i.adresse};{i.email};{i.image};{i.mat_benevole}\n")


def creer_membre(id_membre, nom, prenom,tel,adresse,email, image, mat_benevole):

    if os.path.exists('membre.txt'):
        for m in liste_membres:
            if m.id_membre == id_membre or m.email == email :
                raise ValueError("une personne ayant le même id ou le même email exitse déja")

    nouveau_membre = Membre(id_membre, nom, prenom,tel,adresse,email, image, mat_benevole)
    liste_membres.append(nouveau_membre)
    sauvegarder_membre()
    return nouveau_membre



def afficher_liste_membres():
    if not liste_membres:
        print("aucun membre existant pour le moment")
        return

    print("----- LISTES DES MEMBRES -----")
    for i in liste_membres:
        id = i.id_membre
        nom = i.nom
        prenom = i.prenom
        tel = i.tel
        adresse = i.adresse
        email = i.email
        image = i.image
        mat_benevole = i.mat_benevole

        print(f"ID : {id} {nom} {prenom} {tel} {adresse} {email} {image} {mat_benevole}")


def modifier_membre(id):
    membre_a_modifier = ""
    membre_trouve = False
    for m in liste_membres:
        if m.id_membre == id:
            membre_trouve = True
            membre_a_modifier = m
        else :
            print("aucun membre existant avec l'id : " + id)

    champ = input("entrer ce que vous voulez modifier (nom, prenom, tel, adresse, email, image)")
    valeur = input("entrer la nouvelle valeur a modifier: ")

    if membre_trouve:
        if champ == "nom":
            membre_a_modifier.nom = valeur
        elif champ == "prenom":
            membre_a_modifier.prenom = valeur
        elif champ == "tel":
            membre_a_modifier.tel = valeur
        elif champ == "adresse":
            membre_a_modifier.adresse = valeur
        elif champ == "email":
            membre_a_modifier.email = valeur
        elif champ == "image":
            membre_a_modifier.image = valeur
        else:
            print("la valeur que vous avez entrer est nom modifiable ou alors la valeur n'existe tout simplement pas")
            return
    sauvegarder_membre()


"""cette fonction sera finis d'être encode quand on aura de nouveau
toute les fonctionnalités liés a un abonnement et a un type d'abonnement. pour l'instant il y'a plus ou moins le squelette mais il manque a nouveaux
un esemble de trucs pour qu'elle soit opérationnelle 

entre autre la liste des abonnments qu'on pourra recuperer puis faire le check
car c'est elle qui contiendra tout les abonnement possible ainsi que chaque abo lié aux membres
"""
def verifier_abonnement_memmbre(id):
    listes_abo = []
    date_jour = datetime.today()
    for abo in liste_abo:
        if abo.id_membre == id:
            if abo.date_fin >= date_jour:
                return StatutAbonnement.ACTIF
            else:
                return StatutAbonnement.EXPIRE


charger_membre()
afficher_liste_membres()
