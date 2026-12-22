from calendar import monthrange
from datetime import date, datetime, time, timedelta
from uuid import uuid4

from Enums.EtatObjet import EtatObjet
from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutObjet import StatutObjet
from Enums.StatutReservation import StatutReservation
from Exceptions.application_exceptions import MembreNotFoundException, ObjetNotFound, ValidationException
from Models.Reservations import Reservations


def trois_mois_apres(jour):
    mois = jour.month + 3
    annee = jour.year

    if mois > 12:
        mois -= 12
        annee += 1

    dernier_jour = monthrange(annee, mois)[1]
    return date(annee, mois, min(jour.day, dernier_jour))


def chevauche(debut, fin, autre_debut, autre_fin):
    return debut <= autre_fin and autre_debut <= fin


class ReservationService:
    def __init__(self, *, reservation_repo, emprunt_repo, objet_repo, membre_repo, abonnement_repo, auth_service, types_fete, maintenant=datetime.now):
        self._reservations = reservation_repo
        self._emprunts = emprunt_repo
        self._objets = objet_repo
        self._membres = membre_repo
        self._abonnements = abonnement_repo
        self._auth = auth_service
        self._types_fete = {str(identifiant) for identifiant in types_fete}
        self._maintenant = maintenant

    def _matricule(self, id_session):
        utilisateur = self._auth.get_authenticated_user(id_session)
        matricule = getattr(utilisateur, "matricule", None)

        if not matricule:
            matricule = getattr(utilisateur, "matricule_admin", None)

        if not isinstance(matricule, str) or not matricule.strip():
            raise ValidationException("Matricule du bénévole introuvable.")

        return matricule.strip().upper()

    def _verifier_membre(self, id_membre, jour):
        try:
            membre = self._membres.get_by_id(id_membre)
        except MembreNotFoundException as exc:
            raise ValidationException("Membre introuvable") from exc

        for abonnement in self._abonnements.list_by_membre(membre.id_membre):
            if abonnement.status_abonnement == StatutAbonnement.ACTIF and abonnement.date_debut <= jour <= abonnement.date_fin:
                return membre.id_membre

        raise ValidationException("Le membre doit avoir un abonnement actif.")

    def _objet(self, id_objet):
        try:
            objet = self._objets.get_by_id(id_objet)
        except ObjetNotFound as exc:
            raise ValidationException("Exemplaire absent du catalogue.") from exc

        if objet.statut not in (StatutObjet.DISPONIBLE, StatutObjet.EMPRUNTE):
            raise ValidationException("Cet exemplaire est indisponible.")

        if objet.etat not in (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE):
            raise ValidationException("L'état de cet exemplaire empêche la réservation.")

        return objet

    def _date_retour(self, objet, retrait, heure_debut, heure_fin, maintenant):
        if type(retrait) is not date:
            raise ValidationException("Date de retrait invalide.")

        if not isinstance(heure_debut, time) or not isinstance(heure_fin, time):
            raise ValidationException("Indique les heures de la permanence")

        if heure_fin <= heure_debut:
            raise ValidationException("Horaires de permanence invalides.")

        if datetime.combine(retrait, heure_fin) <= maintenant:
            raise ValidationException("Cette permanence est déja terminée.")

        if str(objet.id_type_objet) in self._types_fete:
            if retrait.weekday() != 5:
                raise ValidationException("Le matériel de fête se retire le samedi.")

            if retrait > trois_mois_apres(maintenant.date()):
                raise ValidationException("Réservation limitée à trois mois a l'avance.")

            return retrait + timedelta(days=4)

        return retrait + timedelta(days=7)

    def lister(self, id_membre=None):
        maintenant = self._maintenant()
        resultat = []

        for reservation in self._reservations.lister():
            if reservation.est_echue(maintenant):
                reservation.cloturer(StatutReservation.EXPIREE, maintenant)
                self._reservations.enregistrer(reservation)

            if id_membre is None or reservation.id_membre == id_membre:
                resultat.append(reservation)

        return resultat

    def consulter(self, id_reservation):
        for reservation in self.lister():
            if reservation.id_reservation == id_reservation:
                return reservation

        raise ValidationException("Réservation introuvable.")

    def verifier_conflits(self, ids_objets, debut, fin, *, ignorer=None):
        cibles = {str(identifiant) for identifiant in ids_objets}

        for reservation in self.lister():
            if reservation.statut != StatutReservation.CONFIRMEE:
                continue

            if reservation.id_reservation == ignorer:
                continue

            if not any(str(objet) in cibles for objet in reservation.ids_objets):
                continue

            if chevauche(debut, fin, reservation.date_prevu_emprunt, reservation.date_prevu_retour):
                raise ValidationException("Un exemplaire est déjà réservé sur cette période.")

    def _verifier_prets(self, objet, debut, fin, aujourd_hui):
        pret_trouve = False

        for pret in self._emprunts.lister():
            if pret.date_retour is not None:
                continue

            if not any(str(identifiant) == str(objet.id_objet) for identifiant in pret.ids_objets):
                continue

            pret_trouve = True

            if pret.date_prevu_retour < aujourd_hui:
                raise ValidationException("Cet exemplaire est en retard de retour.")

            if chevauche(debut, fin, pret.date_debut, pret.date_prevu_retour):
                raise ValidationException("Un emprunt occupe déjà cet exemplaire.")

        if objet.statut == StatutObjet.EMPRUNTE and not pret_trouve:
            raise ValidationException("Exemplaire emprunté sans date de retour connue.")

    def verifier_disponibilite(self, id_objet, retrait, heure_debut, heure_fin, *, ignorer=None):
        maintenant = self._maintenant()
        objet = self._objet(id_objet)
        retour = self._date_retour(objet, retrait, heure_debut, heure_fin, maintenant)

        self._verifier_prets(objet, retrait, retour, maintenant.date())
        self.verifier_conflits([objet.id_objet], retrait, retour, ignorer=ignorer)

        return objet.id_objet, retour

    def creer_reservation(self, id_membre, id_objet, id_session, retrait, heure_debut, heure_fin):
        maintenant = self._maintenant()
        matricule = self._matricule(id_session)
        membre = self._verifier_membre(id_membre, maintenant.date())
        exemplaire, retour = self.verifier_disponibilite(id_objet, retrait, heure_debut, heure_fin)

        reservation = Reservations(id_reservation=str(uuid4()), date_reservation=maintenant.date(), date_prevu_emprunt=retrait, date_prevu_retour=retour, id_membre=membre, id_benevole=matricule, ids_objets=[exemplaire], heure_debut=heure_debut, heure_fin=heure_fin, create_at=maintenant, update_at=maintenant)

        return self._reservations.enregistrer(reservation)
