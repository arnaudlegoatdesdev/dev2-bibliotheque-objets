import os
from Models.Objet import Objet
from Enums.StatutObjet import StatutObjet

liste_catalogues = []
liste_catalogues_retires = []

def charger_catalogue():
    if not os.path.exists("catalogue.txt"):
        print("aucun fichier membre existant")
        return
    with open("catalogue.txt","r") as fichier:
        for li in fichier:
            ligne = li.strip().split(";")
            if len(ligne) == 7:
                catalogue  = Objet(int(ligne[0]), ligne[1],ligne[2],ligne[3],ligne[4])
                #catalogue.etat = EtatObjet(ligne[5])  a implementer quandnje reviendrai pour agir sur l'etat d' un objet cet a dire d'ici peu
                catalogue.statut = ligne[6]
            liste_catalogues.append(catalogue)

def sauvegarder_catalogue():
    with open("catalogue.txt","w") as fichier:
        for i in liste_catalogues:
            fichier.write(f"{i.id_objet};{i.nom};{i.description};{i.mat_benevole};{i.id_type_objet};{i.etat};{i.statut}\n")


def ajouter_objet(id_objet,nom,description,mat_benevole,id_type_objet):

    if os.path.exists('catalogue.txt'):
        for m in liste_catalogues:
            if m.id_objet == id_objet:
                raise ValueError("un objet existe déja avec le même id le même id ")
    nouveau_objet = Objet(id_objet,nom,description,mat_benevole,id_type_objet)
    liste_catalogues.append(nouveau_objet)
    sauvegarder_catalogue()
    return nouveau_objet

def afficher_liste_catalogue():
    if not liste_catalogues:
        print(" la liste de catalogue est vide pour le moment")
        return
    print("------ LISTES CATALOGUES D'OBJETS ------")
    for ob in liste_catalogues:
        id = ob.id_objet
        nom = ob.nom
        etat = ob.etat
        statut = ob.statut
        description = ob.description
        mat_benevole = ob.mat_benevole
        id_type_objet = ob.id_type_objet

        print(f"ID : {id} {nom} {etat} {statut} {description} {mat_benevole} {id_type_objet}")

def modifier_objet(id):
    objet_a_modifier = ""
    objet_trouve = False

    for ob in liste_catalogues:
        if ob.id_objet == int(id):
            objet_trouve = True
            objet_a_modifier = ob
            break
    if not objet_trouve:
        print("aucun objet existant avec l'identifiant")
        return

    champ = input("enter le champ de l'objet que vous voulez modifier : nom, description")
    valeur = input("entrer a nouvelle valeur : ")

    if objet_trouve:
        if champ == "nom":
            objet_a_modifier.nom = valeur
        elif champ == "description":
            objet_a_modifier.description = valeur
        else:
            print("le champ entrer est non modifiable ou alors n'existe tout simplement pas ")

    sauvegarder_catalogue()
    print("objet modifier avec succes")



def verifier_disponibilite_objet(id):
    for ob in liste_catalogues:
        if str(ob.id_objet) == str(id):
            print("\n pour l objet " + str(id) + " le statut est " + ob.statut)
            return ob.statut

    print("aucun objet existant pour l'identifiant" )



def modifier_disponnibilite_objet(id):
    print ("l'objet a modifier est disponnible ou insdisponnible")
    valeur = input("entrer disponnible ou indisponible : ").strip().lower()

    for i in liste_catalogues:
        if i.id_objet == id:
            if valeur == "indisponible":
                i.statut = StatutObjet.INDISPONIBLE
                sauvegarder_catalogue()
                print("STATUT MODIFIE INDISPONIBLE")
            elif valeur == "disponible":
                i.statut = StatutObjet.DISPONIBLE
                sauvegarder_catalogue()
                print("STATUT MODIFIE DISPONIBLE")
            else:
                print ("impossible d'interpreter la valeur entrer ou alors elle n'existe pas")


"""
quelque petit details a modifier pour qu'il soit a présent complet 
"""
def retirer_objet(id):
    for ob in liste_catalogues:
        if ob.id_objet == int(id):
            liste_catalogues_retires.append(ob)
            liste_catalogues.remove(ob)

            print("l objet" + str(id) + " a été rétiré avec succes")
            sauvegarder_catalogue()
            return
    print("l'objet n'a pas été trouvé ou a déjà été rétiré")



charger_catalogue()

afficher_liste_catalogue()

#modifier_objet(5)

#verifier_disponibilite_objet(6)
#verifier_disponibilite_objet(5)

#modifier_disponnibilite_objet(5)
retirer_objet(5)

