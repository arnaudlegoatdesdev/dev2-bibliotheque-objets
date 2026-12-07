from datetime import date, timedelta
from uuid import uuid4

from Enums.EtatObjet import EtatObjet
from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet
from Models.Emprunt import Emprunt


ETATS_PRETABLES = (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE)


class EmpruntService:
    def __init__(self, *, membre_repo=None, chercher_objet=None):
        self._emprunts = []
        self._membre_repo = membre_repo
        self._chercher_objet = chercher_objet

    def _obtenir_objet(self, id_objet):
        if self._chercher_objet is None:
            raise ValueError("La recherche dans le catalogue n'est pas configurée.")

        objet = self._chercher_objet(id_objet)
        if objet is None:
            raise ValueError("Objet introuvable.")
        return objet

    def creer_emprunt_par_ids(self, id_membre, id_objet, id_benevole, date_debut=None):
        if self._membre_repo is None:
            raise ValueError("Le dépôt des membres n'est pas configuré.")

        membre = self._membre_repo.get_by_id(id_membre)
        objet = self._obtenir_objet(id_objet)
        return self.creer_emprunt(membre, objet, id_benevole, date_debut)

    def enregistrer_retour_par_ids(
        self, id_emprunt, id_objet, nouvel_etat, date_du_retour=None,
        reservation_bloquante=False,
    ):
        objet = self._obtenir_objet(id_objet)
        return self.enregistrer_retour(
            id_emprunt, objet, nouvel_etat, date_du_retour, reservation_bloquante,
        )

    def creer_emprunt(self, membre, objet, id_benevole, date_debut=None):

        """
        PRE : Le membre, l'objet et l'identifiant du bénévole sont fournis.
        Si la date de début est absente, le prêt commence aujourd'hui.
        POST : Enregistre et renvoie le prêt avec une échéance à sept jours.
        L'objet devient indisponible. S'il est déjà indisponible ou dans
        un état non prêtable, la méthode lève ValueError.
        """

        if objet.statut != StatutObjet.DISPONIBLE:
            raise ValueError("Cet objet est indisponible.")

        if objet.etat not in ETATS_PRETABLES:
            raise ValueError("Cet objet n'est pas en état d'être prêté.")

        if date_debut is None:
            date_debut = date.today()

        emprunt = Emprunt(
            id_emprunt=str(uuid4()),
            date_debut=date_debut,
            date_prevu_retour=date_debut + timedelta(days=7),
            date_retour=None,
            id_benevole=id_benevole,
            ids_objets=[objet.id_objet],
            id_membre=membre.id_membre,
        )

        self._emprunts.append(emprunt)
        objet.statut = StatutObjet.INDISPONIBLE
        return emprunt

    def trouver_emprunt(self, id_emprunt):
        for emprunt in self._emprunts:
            if emprunt.id == id_emprunt:
                return emprunt

        raise ValueError("Emprunt introuvable.")

    def enregistrer_retour(
        self, id_emprunt, objet, nouvel_etat, date_du_retour=None,
        reservation_bloquante=False,
    ):
        emprunt = self.trouver_emprunt(id_emprunt)
        if objet.id_objet not in emprunt.ids_objets:
            raise ValueError("Cet objet ne correspond pas à l'emprunt.")

        etat = EtatObjet(nouvel_etat)
        if date_du_retour is None:
            date_du_retour = date.today()

        if date_du_retour < emprunt.date_debut:
            raise ValueError("Le retour précède la date de début du prêt.")

        emprunt.enregistrer_retour(date_du_retour)
        objet.etat = etat

        if etat in ETATS_PRETABLES and not reservation_bloquante:
            objet.statut = StatutObjet.DISPONIBLE
        else:
            objet.statut = StatutObjet.INDISPONIBLE

        return emprunt

    def lister_emprunts(
        self, statut=None, id_membre=None, id_objet=None, date_du_jour=None
    ):
        resultats = []
        for emprunt in self._emprunts:
            if id_membre is not None and emprunt.id_membre != id_membre:
                continue
            if id_objet is not None and id_objet not in emprunt.ids_objets:
                continue

            statut_actuel = emprunt.status_emprunt
            if emprunt.est_en_retard(date_du_jour):
                statut_actuel = StatutEmprunt.EN_RETARD

            if statut is None or statut == statut_actuel:
                resultats.append(emprunt)

        return resultats

    def prolonger_emprunt(self, id_emprunt, reservation_bloquante):
        emprunt = self.trouver_emprunt(id_emprunt)

        if emprunt.date_retour is not None:
            raise ValueError("Cet emprunt a déjà été rendu.")
        if emprunt.a_ete_prolonge:
            raise ValueError("Cet emprunt a déjà été prolongé.")
        if reservation_bloquante:
            raise ValueError("Une réservation empêche la prolongation.")

        emprunt.date_prevu_retour += timedelta(days=7)
        emprunt.a_ete_prolonge = True
        return emprunt