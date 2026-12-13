from Models.Type_Objet import Type_Objet
from Exceptions.application_exceptions import *
from Repositories.type_objet_repository import  typeObjetRepository

repo = typeObjetRepository()
liste_type_objet = []

def charger_type():
    global liste_type_objet
    liste_type_objet = repo.charger_types_objets()

def sauvegarder_type():
    repo.sauvegarder_types_objets(liste_type_objet)


def creer_type(id_type_objet,titre,description,piece_manquante_possible,id_administrateur):

    for m in liste_type_objet:
        if m.id_type_objet == id_type_objet or m.titre == titre:
            raise ValueError("ce type d'objet existe déja pas la peine de le créer 2 fois ")

    nouveau_type = Type_Objet(id_type_objet,titre,description,piece_manquante_possible,id_administrateur)
    liste_type_objet.append(nouveau_type)
    sauvegarder_type()
    return nouveau_type

def afficher_liste_type():
    if not liste_type_objet:
        raise ValueError("il n'y a pour le moment aucun type d'objet créer ")

    print("------ LISTES DES TYPES D'OBJETS ------")
    for ty in liste_type_objet:
        id = ty.id_type_objet
        titre = ty.titre
        description = ty.description
        piece_manquante_possible = ty.piece_manquante_possible
        id_administrateur = ty.id_administrateur

        print(f"ID : {id} {titre} {description} {piece_manquante_possible} {id_administrateur}")

def modifier_type(id):
    type_a_modifier = ""
    type_trouve = False

    for ty in liste_type_objet:
        if ty.id_type_objet == id:
            type_trouve = True
            type_a_modifier = ty
            break
    if not type_trouve:
        raise TypeObjetNotFound("le type n'est pas trouvé dans la liste de type d'objet existante")

    champ = input("entrer le champ que vous voulez modifier dans ce type : titre , description , piece_manquante_possible : ").strip().lower()
    valeur = input ("entrer le nouvelle valeur pour ce champ : ").strip().lower()


    if type_trouve:
        if champ == "titre":
            type_a_modifier.titre = valeur
        elif champ == "description":
            type_a_modifier.description = valeur
        elif champ == "piece_manquante_possible":
            type_a_modifier.piece_manquante_possible = valeur

        else:
            raise ValueError(" le champ entré est non modifiable ou alors n'existe tout simplement pas ")



    sauvegarder_type()
    print("type modifier avec succes")



#creer_type(1,'type1',"un type comme ca","oui",45)

#creer_type(2,'type1',"un type comme ca","oui",45)

#sauvegarder_type()
charger_type()

afficher_liste_type()
#modifier_type(1)