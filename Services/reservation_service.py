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

    def _confirmee(self, id_reservation):
        reservation = self.consulter(id_reservation)

        if reservation.statut != StatutReservation.CONFIRMEE:
            raise ValidationException("Cette réservation est déjà clôturée.")

        return reservation

    def modifier_reservation(self, id_reservation, id_session, *, retrait, heure_debut, heure_fin, id_objet=None):
        self._matricule(id_session)
        ancienne = self._confirmee(id_reservation)
        maintenant = self._maintenant()

        if len(ancienne.ids_objets) != 1:
            raise ValidationException("La modification concerne un seul exemplaire.")

        if id_objet is None:
            id_objet = ancienne.ids_objets[0]

        self._verifier_membre(ancienne.id_membre, maintenant.date())
        exemplaire, retour = self.verifier_disponibilite(id_objet, retrait, heure_debut, heure_fin, ignorer=id_reservation)

        reservation = Reservations(id_reservation=ancienne.id_reservation, date_reservation=ancienne.date_reservation, date_prevu_emprunt=retrait, date_prevu_retour=retour, id_membre=ancienne.id_membre, id_benevole=ancienne.id_benevole, ids_objets=[exemplaire], heure_debut=heure_debut, heure_fin=heure_fin, create_at=ancienne.create_at, update_at=maintenant)

        return self._reservations.enregistrer(reservation)

    def annuler_reservation(self, id_reservation, id_session):
        self._matricule(id_session)
        reservation = self._confirmee(id_reservation)
        reservation.cloturer(StatutReservation.ANNULEE, self._maintenant())

        return self._reservations.enregistrer(reservation)

    def liste_imprimable(self, id_membre=None):
        lignes = ["Retrait | Permanence | Retour prévu | Membre | Objet | Statut"]
        reservations = self.lister(id_membre)
        reservations.sort(key=lambda r: (r.date_prevu_emprunt, r.heure_debut or time.min))

        for r in reservations:
            horaires = "Non précisés"

            if r.heure_debut is not None:
                horaires = f"{r.heure_debut:%H:%M} - {r.heure_fin:%H:%M}"

            objets = ", ".join(str(identifiant) for identifiant in r.ids_objets)
            lignes.append(f"{r.date_prevu_emprunt:%d/%m/%Y} | {horaires} | {r.date_prevu_retour:%d/%m/%Y} | {r.id_membre} | {objets} | {r.statut.value}")

        return "\n".join(lignes)

    def preparer_retrait(self, id_reservation, id_membre, ids_objets, jour):
        reservation = self._confirmee(id_reservation)
        maintenant = self._maintenant()

        if reservation.id_membre != id_membre or reservation.ids_objets != ids_objets:
            raise ValidationException("Le membre ou l'objet ne correspond pas à la réservation.")

        if jour != maintenant.date() or jour != reservation.date_prevu_emprunt:
            raise ValidationException("Le retrait doit avoir lieu à la date prévue.")

        if reservation.heure_debut is None or not reservation.heure_debut <= maintenant.time() < reservation.heure_fin:
            raise ValidationException("Le retrait doit avoir lieu pendant la permanence.")

        self._verifier_membre(id_membre, jour)
        retour = reservation.date_prevu_retour

        for id_objet in ids_objets:
            objet = self._objet(id_objet)

            if objet.statut != StatutObjet.DISPONIBLE:
                raise ValidationException("L'objet n'a pas encore été rendu.")

            self._verifier_prets(objet, jour, retour, jour)

        self.verifier_conflits(ids_objets, jour, retour, ignorer=id_reservation)
        return retour

    def terminer_retrait(self, id_reservation, id_emprunt):
        reservation = self._confirmee(id_reservation)
        emprunt = self._emprunts.get_by_id(id_emprunt)

        if emprunt is None or emprunt.date_retour is not None:
            raise ValidationException("Aucun emprunt en cours pour cet identifiant.")

        if emprunt.id_membre != reservation.id_membre or emprunt.ids_objets != reservation.ids_objets:
            raise ValidationException("L'emprunt ne correspond pas à la réservation.")

        if emprunt.date_debut != reservation.date_prevu_emprunt or emprunt.date_prevu_retour != reservation.date_prevu_retour:
            raise ValidationException("Les dates de l'emprunt ne correspondent pas à la réservation.")

        reservation.cloturer(StatutReservation.TERMINEE, self._maintenant())
        return self._reservations.enregistrer(reservation)
