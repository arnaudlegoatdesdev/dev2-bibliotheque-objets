from datetime import date, datetime, timedelta
from uuid import uuid4

from Enums.EtatObjet import EtatObjet
from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import ValidationException
from Models.Emprunt import Emprunt
from Services.auth_service import AuthService


ETATS_PRETABLES = (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE)


class EmpruntService:
    def __init__(
        self, *, auth_service: AuthService, membre_repo=None, chercher_objet=None,
        abonnement_repo=None, formule_repo=None, emprunt_repo=None,
        sauvegarder_objet=None,
    ):
        if (abonnement_repo is None) != (formule_repo is None):
            raise ValueError("Il faut fournir les dépôts des abonnements et des formules.")

        if sauvegarder_objet is not None and emprunt_repo is None:
            raise ValueError("Il faut aussi fournir le dépot des emprunts.")

        self._emprunts = []
        self._membre_repo = membre_repo
        self._chercher_objet = chercher_objet
        self._sauvegarder_objet = sauvegarder_objet
        self._abonnement_repo = abonnement_repo
        self._formule_repo = formule_repo
        self._emprunt_repo = emprunt_repo
        self._auth_service = auth_service

    def _lire_emprunts(self):
        if self._emprunt_repo is not None:
            return self._emprunt_repo.lister()
        return self._emprunts

    def _enregistrer_avec_objet(self, emprunt, objet, etat, statut):
        ancien_etat = objet.etat
        ancien_statut = objet.statut
        objet.etat = etat
        objet.statut = statut

        catalogue_modifie = False
        try:
            if self._sauvegarder_objet is not None:
                self._sauvegarder_objet(objet)
                catalogue_modifie = True

            if self._emprunt_repo is not None:
                self._emprunt_repo.enregistrer(emprunt)
            elif emprunt.date_retour is None:
                self._emprunts.append(emprunt)
        except Exception:
            # Si l'écriture du prêt échoue, remettre le catalogue comme avant.
            objet.etat = ancien_etat
            objet.statut = ancien_statut
            if catalogue_modifie:
                self._sauvegarder_objet(objet)
            raise

    def objet_est_emprunte(self, id_objet):
        return any(
            emprunt.date_retour is None
            for emprunt in self.lister_emprunts(id_objet=id_objet)
        )

    def _obtenir_objet(self, id_objet):
        if self._chercher_objet is None:
            raise ValueError("La recherche dans le catalogue n'est pas configurée.")

        objet = self._chercher_objet(id_objet)
        if objet is None:
            raise ValueError("Objet introuvable.")
        return objet

    def creer_emprunt_par_ids(self, id_membre, id_objet, id_session, date_debut=None):
        if self._membre_repo is None:
            raise ValueError("Le dépôt des membres n'est pas configuré.")

        if self._abonnement_repo is None:
            raise ValueError("Le contrôle des abonnements n'est pas configuré.")

        membre = self._membre_repo.get_by_id(id_membre)
        objet = self._obtenir_objet(id_objet)
        return self.creer_emprunt(membre, objet, id_session, date_debut)

    def enregistrer_retour_par_ids(
        self, id_emprunt, id_objet, nouvel_etat, date_du_retour=None,
        reservation_bloquante=False,
    ):
        objet = self._obtenir_objet(id_objet)
        return self.enregistrer_retour(
            id_emprunt, objet, nouvel_etat, date_du_retour, reservation_bloquante,
        )

    def _verifier_membre(self, id_membre, date_debut):
        abonnements_actifs = [
            abonnement
            for abonnement in self._abonnement_repo.list_by_membre(id_membre)
            if abonnement.status_abonnement == StatutAbonnement.ACTIF
            and abonnement.date_debut <= date_debut <= abonnement.date_fin
        ]
        if not abonnements_actifs:
            raise ValueError("Le membre n'a pas d'abonnement valide.")

        abonnement = max(abonnements_actifs, key=lambda abonnement: abonnement.date_debut)
        formule = self._formule_repo.get_by_id(abonnement.id_type_abonnement)
        emprunts_en_cours = [
            emprunt
            for emprunt in self.lister_emprunts(id_membre=id_membre, date_du_jour=date_debut)
            if emprunt.date_retour is None
        ]

        if any(emprunt.est_en_retard(date_debut) for emprunt in emprunts_en_cours):
            raise ValueError("Le membre a un emprunt en retard.")

        objets_empruntes = sum(len(emprunt.ids_objets) for emprunt in emprunts_en_cours)
        if objets_empruntes >= formule.nbr_emprunts_possible:
            raise ValueError("Le membre a atteint sa limite d'emprunts.")

    def creer_emprunt(self, membre, objet, id_session: str, date_debut=None):

        """
        PRE : Le membre, l'objet et l'identifiant de la session active sont fournis.
        Si la date de début est absente, le prêt commence aujourd'hui.
        POST : Enregistre et renvoie le prêt avec une échéance à sept jours.
        Le prêt conserve l'identifiant de l'utilisateur connecté.
        L'objet devient indisponible. S'il est déjà indisponible ou dans
        un état non prêtable, la méthode lève ValueError. Quand les dépôts
        d'abonnements et de formules sont fournis, le membre doit aussi
        avoir un abonnement valide, sans retard et sous sa limite d'emprunts.
        """

        if objet.statut != StatutObjet.DISPONIBLE or self.objet_est_emprunte(objet.id_objet):
            raise ValueError("Cet objet est indisponible.")

        if objet.etat not in ETATS_PRETABLES:
            raise ValueError("Cet objet n'est pas en état d'être prêté.")

        if date_debut is None:
            date_debut = date.today()

        if self._abonnement_repo is not None:
            self._verifier_membre(membre.id_membre, date_debut)

        benevole = self._auth_service.get_authenticated_user(id_session)

        raw_matricule = getattr(benevole, "matricule", None) or getattr(
            benevole, "matricule_admin", None
        )
        if not isinstance(raw_matricule, str) or not raw_matricule.strip():
            raise ValidationException(
                "Le matricule de l'administrateur connecté est introuvable."
            )
        clean_benevol = raw_matricule.strip().upper()

        emprunt = Emprunt(
            id_emprunt=str(uuid4()),
            date_debut=date_debut,
            date_prevu_retour=date_debut + timedelta(days=7),
            date_retour=None,
            id_benevole=clean_benevol,
            ids_objets=[objet.id_objet],
            id_membre=membre.id_membre,
        )

        self._enregistrer_avec_objet(emprunt, objet, objet.etat, StatutObjet.INDISPONIBLE)
        return emprunt

    def trouver_emprunt(self, id_emprunt):
        for emprunt in self._lire_emprunts():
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
        emprunt.etat_retour = etat
        emprunt.update_at = datetime.today()

        if etat in ETATS_PRETABLES and not reservation_bloquante:
            statut = StatutObjet.DISPONIBLE
        else:
            statut = StatutObjet.INDISPONIBLE

        self._enregistrer_avec_objet(emprunt, objet, etat, statut)
        return emprunt

    def lister_emprunts(
        self, statut=None, id_membre=None, id_objet=None, date_du_jour=None
    ):
        resultats = []
        for emprunt in self._lire_emprunts():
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
        emprunt.update_at = datetime.today()
        if self._emprunt_repo is not None:
            self._emprunt_repo.enregistrer(emprunt)
        return emprunt
