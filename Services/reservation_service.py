from calendar import monthrange
from datetime import date, datetime, time, timedelta

from Enums.EtatObjet import EtatObjet
from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutObjet import StatutObjet
from Enums.StatutReservation import StatutReservation
from Exceptions.application_exceptions import (
    MembreNotFoundException,
    ObjetNotFound,
    TypeObjetNotFound,
    ValidationException,
)
from Models.Emprunt import Emprunt
from Models.Reservations import Reservations
from Repositories.abonnement_repository import AbonnementRepository
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.membre_Repository import MembreRepository
from Repositories.objetRepository import ObjetRepository
from Repositories.reservation_repository import ReservationRepository
from Services.auth_service import AuthService
from Services.emprunt_service import EmpruntService
from Services.id_generator import next_prefixed_id
from Services.notification_service import NotificationService, logger


def trois_mois_apres(jour: date) -> date:
    mois = jour.month + 3
    annee = jour.year

    if mois > 12:
        mois -= 12
        annee += 1

    dernier_jour = monthrange(annee, mois)[1]
    return date(annee, mois, min(jour.day, dernier_jour))


def chevauche(debut: date, fin: date, autre_debut: date, autre_fin: date) -> bool:
    return debut <= autre_fin and autre_debut <= fin


class ReservationService:
    def __init__(
        self,
        *,
        reservation_repo: ReservationRepository | None = None,
        emprunt_repo: EmpruntRepository | None = None,
        emprunt_service: EmpruntService | None = None,
        objet_repo: ObjetRepository | None = None,
        membre_repo: MembreRepository | None = None,
        abonnement_repo: AbonnementRepository | None = None,
        auth_service: AuthService | None = None,
        types_fete,
        type_objet_repo=None,
        maintenant=datetime.now,
        notification_service: NotificationService | None = None,
    ):

        """Signature : def __init__(self, *, reservation_repo: ReservationRepository | None = None, emprunt_repo: EmpruntRepository | None = None, emprunt_service: EmpruntService | None = None, objet_repo: ObjetRepository | None = None, membre_repo: MembreRepository | None = None, abonnement_repo: AbonnementRepository | None = None, auth_service: AuthService | None = None, types_fete, maintenant=datetime.now) -> None

        Résumé : Initialise le service de réservation avec ses dépôts, services associés, types de matériel de fête et horloge injectable.

        PRE : `types_fete` est itérable ; `maintenant` est appelable et retourne un `datetime`.

        POST : Affecte les attributs internes et normalise `self._types_fete` en ensemble de chaînes ; ne modifie aucun dépôt.

        Exceptions :
        - TypeError : si `types_fete` n'est pas itérable.
        """

        self._reservations = reservation_repo
        self._emprunt_repo = emprunt_repo
        self._emprunts = emprunt_service
        self._objets = objet_repo
        self._type_objet_repo = type_objet_repo
        self._membres = membre_repo
        self._abonnements = abonnement_repo
        self._auth = auth_service
        self._types_fete = {str(identifiant) for identifiant in types_fete}
        self._maintenant = maintenant
        self._notification_service = notification_service

    def _repo_emprunts(self):
        if self._emprunt_repo is not None:
            return self._emprunt_repo
        if self._emprunts is not None and hasattr(self._emprunts, "get_by_id"):
            return self._emprunts
        return None

    def _liste_emprunts(self):
        if self._emprunt_repo is not None and hasattr(self._emprunt_repo, "lister"):
            return self._emprunt_repo.lister()
        if self._emprunts is not None and hasattr(self._emprunts, "liste_emprunts"):
            return self._emprunts.liste_emprunts()
        return []

    def _matricule(self, id_session: str) -> str:
        utilisateur = self._auth.get_authenticated_user(id_session)
        matricule = getattr(utilisateur, "matricule", None)

        if not matricule:
            matricule = getattr(utilisateur, "matricule_admin", None)

        if not isinstance(matricule, str) or not matricule.strip():
            raise ValidationException("Matricule du bénévole introuvable.")

        return matricule.strip().upper()

    def _verifier_membre(self, id_membre, jour: date):
        try:
            membre = self._membres.get_by_id(id_membre)
        except MembreNotFoundException as exc:
            raise ValidationException("Membre introuvable") from exc

        for abonnement in self._abonnements.list_by_membre(membre.id_membre):
            if (
                abonnement.status_abonnement == StatutAbonnement.ACTIF
                and abonnement.date_debut <= jour <= abonnement.date_fin
            ):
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

    def _date_retour(
        self,
        objet,
        retrait: date,
        heure_debut: time,
        heure_fin: time,
        maintenant: datetime,
    ) -> date:
        if type(retrait) is not date:
            raise ValidationException("Date de retrait invalide.")

        if not isinstance(heure_debut, time) or not isinstance(heure_fin, time):
            raise ValidationException("Indique les heures de la permanence")

        if heure_fin <= heure_debut:
            raise ValidationException("Horaires de permanence invalides.")

        if datetime.combine(retrait, heure_fin) <= maintenant:
            raise ValidationException("Cette permanence est déja terminée.")

        materiel_fete = str(objet.id_type_objet) in self._types_fete

        if not materiel_fete and self._type_objet_repo is not None:
            try:
                type_objet = self._type_objet_repo.get_by_id(objet.id_type_objet)
            except TypeObjetNotFound as exc:
                raise ValidationException("Type d'objet introuvable.") from exc

            titre = type_objet.titre.strip().lower()
            titre = titre.replace("é", "e").replace("ê", "e")
            materiel_fete = titre == "materiel de fete"

        if materiel_fete:
            if retrait.weekday() != 5:
                raise ValidationException("Le matériel de fête se retire le samedi.")

            if retrait > trois_mois_apres(maintenant.date()):
                raise ValidationException(
                    "Réservation limitée à trois mois a l'avance."
                )

            return retrait + timedelta(days=4)

        return retrait + timedelta(days=7)

    def expirer_reservations_echues(self) -> list:

        """Signature : def expirer_reservations_echues(self) -> list

        Résumé : Clôture en `EXPIREE` et persiste les réservations échues à l'instant courant.

        PRE : `self._reservations` est initialisé et expose `lister()` et `enregistrer(reservation)` ; `self._maintenant` est appelable.

        POST : Met à jour et enregistre les réservations échues dans `self._reservations` ; retourne la liste complète des réservations lues.

        Exceptions :
        - StorageException / AttributeError : si `self._reservations` est `None` ou échoue lors de la lecture/écriture.
        """


        maintenant = self._maintenant()
        reservations = list(self._reservations.lister())

        for reservation in reservations:
            if reservation.est_echue(maintenant):
                reservation.cloturer(StatutReservation.EXPIREE, maintenant)
                self._reservations.enregistrer(reservation)

        return reservations

    def lister(self, id_membre=None, *, expirer: bool = True):

        """Signature : def lister(self, id_membre=None, *, expirer: bool = True) -> list

        Résumé : Retourne les réservations, optionnellement après expiration des réservations échues, filtrées par membre si fourni.

        PRE : `self._reservations` est initialisé et expose `lister()`.

        POST : Si `expirer` est vrai, peut muter et persister les réservations échues ; retourne une liste de réservations (filtrée si `id_membre` est non `None`).

        Exceptions :
        - StorageException / AttributeError : si `self._reservations` est `None` ou échoue lors de l'accès.
        """


        reservations = (
            self.expirer_reservations_echues()
            if expirer
            else list(self._reservations.lister())
        )

        if id_membre is None:
            return reservations

        cible = str(id_membre)
        return [r for r in reservations if str(r.id_membre) == cible]

    def consulter(self, id_reservation):

        """Signature : def consulter(self, id_reservation) -> Reservations

        Résumé : Recherche une réservation par son identifiant après expiration éventuelle des réservations échues.

        PRE : `self._reservations` est initialisé.

        POST : Peut persister des expirations via `self.lister()` ; retourne la réservation correspondante.

        Exceptions :
        - ValidationException : si aucune réservation ne correspond à `id_reservation`.
        """

        cible = str(id_reservation)
        for reservation in self.lister():
            if str(reservation.id_reservation) == cible:
                return reservation

        raise ValidationException("Réservation introuvable.")

    def verifier_conflits(self, ids_objets, debut: date, fin: date, *, ignorer=None):

        """Signature : def verifier_conflits(self, ids_objets, debut: date, fin: date, *, ignorer=None) -> None

        Résumé : Vérifie qu'aucune réservation confirmée (hors `ignorer`) ne chevauche `[debut, fin]` pour les objets ciblés.

        PRE : `ids_objets` est itérable ; `debut <= fin` ; `self._reservations` est initialisé.

        POST : Peut persister des expirations via `self.lister()` ; n'émet aucun retour si aucun conflit n'est détecté.

        Exceptions :
        - ValidationException : si un exemplaire est déjà réservé sur la période.
        """

        cibles = {str(identifiant) for identifiant in ids_objets}
        ignorer_str = None if ignorer is None else str(ignorer)

        for reservation in self.lister():
            if reservation.statut != StatutReservation.CONFIRMEE:
                continue

            if ignorer_str is not None and str(reservation.id_reservation) == ignorer_str:
                continue

            if not any(str(objet) in cibles for objet in reservation.ids_objets):
                continue

            if chevauche(
                debut,
                fin,
                reservation.date_prevu_emprunt,
                reservation.date_prevu_retour,
            ):
                raise ValidationException(
                    "Un exemplaire est déjà réservé sur cette période."
                )

    def _verifier_prets(self, objet, debut: date, fin: date, aujourd_hui: date):
        pret_trouve = False
        id_cible = str(objet.id_objet)

        for pret in self._liste_emprunts():
            if pret.date_retour is not None:
                continue

            if not any(str(identifiant) == id_cible for identifiant in pret.ids_objets):
                continue

            pret_trouve = True

            if pret.date_prevu_retour < aujourd_hui:
                raise ValidationException("Cet exemplaire est en retard de retour.")

            if chevauche(debut, fin, pret.date_debut, pret.date_prevu_retour):
                raise ValidationException(
                    "Un emprunt occupe déjà cet exemplaire."
                )

        if objet.statut == StatutObjet.EMPRUNTE and not pret_trouve:
            raise ValidationException(
                "Exemplaire emprunté sans date de retour connue."
            )

    def verifier_disponibilite(
        self,
        id_objet,
        retrait: date,
        heure_debut: time,
        heure_fin: time,
        *,
        ignorer=None,
    ):

        """Signature : def verifier_disponibilite(self, id_objet, retrait: date, heure_debut: time, heure_fin: time, *, ignorer=None) -> tuple[Any, date]

        Résumé : Valide l'exemplaire, la date de retrait/permanence, l'absence d'emprunt bloquant et l'absence de conflit de réservation.

        PRE : `self._objets` et `self._reservations` sont initialisés ; `self._maintenant` est appelable.

        POST : Peut persister des expirations de réservations échues ; retourne `(objet.id_objet, date_retour_prevue)`.

        Exceptions :
        - ValidationException : si l'exemplaire est absent/indisponible/mal en état, les horaires ou la date sont invalides, un emprunt bloque ou une réservation chevauche la période.
        """


        maintenant = self._maintenant()
        objet = self._objet(id_objet)
        retour = self._date_retour(objet, retrait, heure_debut, heure_fin, maintenant)

        self._verifier_prets(objet, retrait, retour, maintenant.date())
        self.verifier_conflits([objet.id_objet], retrait, retour, ignorer=ignorer)

        return objet.id_objet, retour

    def creer_reservation(
        self,
        id_membre,
        id_objet,
        id_session: str,
        retrait: date,
        heure_debut: time,
        heure_fin: time,
    ):

        """Signature : def creer_reservation(self, id_membre, id_objet, id_session: str, retrait: date, heure_debut: time, heure_fin: time) -> Reservations

        Résumé : Authentifie le bénévole, vérifie l'abonnement actif et la disponibilité, génère un identifiant `RES` et enregistre la réservation.

        PRE : `self._auth`, `self._membres`, `self._abonnements`, `self._objets` et `self._reservations` sont initialisés.

        POST : Persiste et retourne la nouvelle `Reservations` confirmée ; en cas d'échec de validation, aucune réservation n'est créée.

        Exceptions :
        - ValidationException : si le matricule est introuvable, le membre/abonnement est invalide, l'exemplaire est indisponible, les horaires/dates sont invalides ou un conflit existe.
        - AuthenticationException : si `id_session` est invalide ou expirée.
        """



        maintenant = self._maintenant()
        matricule = self._matricule(id_session)
        membre = self._verifier_membre(id_membre, maintenant.date())
        self._verifier_membre(id_membre, retrait)
        exemplaire, retour = self.verifier_disponibilite(
            id_objet, retrait, heure_debut, heure_fin
        )

        reservations_existantes = list(self._reservations.lister())
        existing_ids = [
            str(getattr(r, "id_reservation", None) or getattr(r, "id", ""))
            for r in reservations_existantes
        ]
        nouvel_id = str(next_prefixed_id("RES", existing_ids))

        reservation = Reservations(
            id_reservation=nouvel_id,
            date_reservation=maintenant.date(),
            date_prevu_emprunt=retrait,
            date_prevu_retour=retour,
            id_membre=membre,
            id_benevole=matricule,
            ids_objets=[exemplaire],
            heure_debut=heure_debut,
            heure_fin=heure_fin,
            create_at=maintenant,
            update_at=maintenant,
        )

        saved = self._reservations.enregistrer(reservation)

        notification_service = getattr(self, "_notification_service", None)
        if notification_service is not None:
            try:
                ok, msg = notification_service.envoyer_confirmation_reservation(saved)
                if ok:
                    logger.info(msg)
                else:
                    logger.warning(msg)
            except Exception as exc:
                logger.warning(
                    "Échec envoi e-mail de confirmation pour la réservation %s : %s",
                    nouvel_id,
                    exc,
                )


        return saved

    def _confirmee(self, id_reservation):
        reservation = self.consulter(id_reservation)

        if reservation.statut != StatutReservation.CONFIRMEE:
            raise ValidationException("Cette réservation est déjà clôturée.")

        return reservation

    def modifier_reservation(
        self,
        id_reservation,
        id_session: str,
        *,
        retrait: date,
        heure_debut: time,
        heure_fin: time,
        id_objet=None,
    ):

        """Signature : def modifier_reservation(self, id_reservation, id_session: str, *, retrait: date, heure_debut: time, heure_fin: time, id_objet=None) -> Reservations

        Résumé : Modifie la date, la permanence ou l'exemplaire d'une réservation confirmée après vérifications et enregistre la mise à jour.

        PRE : `self._auth`, `self._membres`, `self._abonnements`, `self._objets` et `self._reservations` sont initialisés.

        POST : Persiste et retourne la `Reservations` mise à jour en conservant son identifiant, sa date de création et son bénévole initial.

        Exceptions :
        - ValidationException : si la réservation est introuvable/déjà clôturée, contient plusieurs objets, le membre n'a pas d'abonnement actif, ou la nouvelle disponibilité échoue.
        - AuthenticationException : si `id_session` est invalide ou expirée.
        """


        self._matricule(id_session)
        ancienne = self._confirmee(id_reservation)
        maintenant = self._maintenant()

        if len(ancienne.ids_objets) != 1:
            raise ValidationException("La modification concerne un seul exemplaire.")

        if id_objet is None:
            id_objet = ancienne.ids_objets[0]

        self._verifier_membre(ancienne.id_membre, maintenant.date())
        self._verifier_membre(ancienne.id_membre, retrait)
        exemplaire, retour = self.verifier_disponibilite(
            id_objet, retrait, heure_debut, heure_fin, ignorer=id_reservation
        )

        reservation = Reservations(
            id_reservation=ancienne.id_reservation,
            date_reservation=ancienne.date_reservation,
            date_prevu_emprunt=retrait,
            date_prevu_retour=retour,
            id_membre=ancienne.id_membre,
            id_benevole=ancienne.id_benevole,
            ids_objets=[exemplaire],
            heure_debut=heure_debut,
            heure_fin=heure_fin,
            create_at=ancienne.create_at,
            update_at=maintenant,
        )

        return self._reservations.enregistrer(reservation)

    def annuler_reservation(self, id_reservation, id_session: str):

        """Signature : def annuler_reservation(self, id_reservation, id_session: str) -> Reservations

        Résumé : Authentifie le bénévole, clôture une réservation confirmée en `ANNULEE` et l'enregistre.

        PRE : `self._auth` et `self._reservations` sont initialisés.

        POST : Passe le statut de la réservation à `ANNULEE`, met à jour sa date de clôture, l'enregistre et la retourne.

        Exceptions :
        - ValidationException : si la réservation est introuvable, déjà clôturée ou le matricule est introuvable.
        - AuthenticationException : si `id_session` est invalide ou expirée.
                """

        self._matricule(id_session)
        reservation = self._confirmee(id_reservation)
        reservation.cloturer(StatutReservation.ANNULEE, self._maintenant())

        return self._reservations.enregistrer(reservation)

    def liste_imprimable(self, id_membre=None) -> str:

        """Signature : def liste_imprimable(self, id_membre=None) -> str

        Résumé : Formate en texte tabulaire trié les réservations (filtrées par membre si fourni) pour impression.

        PRE : `self._reservations` est initialisé.

        POST : Peut persister des expirations via `self.lister()` ; retourne une chaîne multi-lignes avec en-tête.

        Exceptions :
        - StorageException / AttributeError : si `self._reservations` est `None` ou échoue lors de la lecture.
        """


        lignes = ["Retrait | Permanence | Retour prévu | Membre | Objet | Statut"]
        reservations = list(self.lister(id_membre))
        reservations.sort(
            key=lambda r: (r.date_prevu_emprunt, r.heure_debut or time.min)
        )

        for r in reservations:
            if r.heure_debut is not None and r.heure_fin is not None:
                horaires = f"{r.heure_debut:%H:%M} - {r.heure_fin:%H:%M}"
            else:
                horaires = "Non précisés"

            objets = ", ".join(str(identifiant) for identifiant in r.ids_objets)
            lignes.append(
                f"{r.date_prevu_emprunt:%d/%m/%Y} | {horaires} | "
                f"{r.date_prevu_retour:%d/%m/%Y} | {r.id_membre} | {objets} | "
                f"{r.statut.value}"
            )

        return "\n".join(lignes)

    def valider_retrait(
        self,
        id_reservation: str,
        id_membre,
        ids_objets: list,
        id_session: str,
        jour: date | None = None,
    ) -> tuple[Reservations, Emprunt]:

        """Signature : def valider_retrait(self, id_reservation: str, id_membre, ids_objets: list, id_session: str, jour: date | None = None) -> tuple[Reservations, Emprunt]

        Résumé : Valide le retrait d'une réservation, crée l'emprunt aligné sur la durée prévue et clôture la réservation en `TERMINEE`.

        PRE : `self._emprunts` et `self._reservations` sont initialisés.

        POST : Crée l'`Emprunt` (avec `date_prevu_retour` alignée si nécessaire) et clôture la `Reservations` en `TERMINEE` ; en cas d'échec de clôture, tente de supprimer l'emprunt créé si `self._emprunt_repo` expose `supprimer`.

        Exceptions :
        - ValidationException : si le service d'emprunt est absent, les garde-fous de `preparer_retrait` échouent, la création d'emprunt échoue ou `terminer_retrait` échoue.
        """

        if self._emprunts is None:
            raise ValidationException("Service d'emprunt non configuré.")

        date_retrait = self._maintenant().date() if jour is None else jour

        # 1. Garde-fous + récupération de la date de retour prévue par la réservation
        date_retour_prevue = self.preparer_retrait(
            id_reservation=id_reservation,
            id_membre=id_membre,
            ids_objets=ids_objets,
            jour=date_retrait,
        )

        # 2. Création de l'emprunt (met les objets en EMPRUNTE et génère l'ID EMP-...)
        emprunt = self._emprunts.creer_emprunt(
            id_membre=id_membre,
            ids_objets=list(ids_objets),
            id_session=id_session,
            date_debut=date_retrait,
        )

        # Alignement éventuel sur la durée spécifique de la réservation (ex. 4j fête vs 7j standard)
        if emprunt.date_prevu_retour != date_retour_prevue:
            emprunt.date_prevu_retour = date_retour_prevue
            if self._emprunt_repo is not None:
                self._emprunt_repo.enregistrer(emprunt)

        # 3. Clôture de la réservation (avec compensation minimale si échec)
        try:
            reservation = self.terminer_retrait(
                id_reservation=id_reservation,
                id_emprunt=emprunt.id_emprunt,
            )
        except Exception:
            if self._emprunt_repo is not None and hasattr(self._emprunt_repo, "supprimer"):
                self._emprunt_repo.supprimer(emprunt.id_emprunt)
            raise

        return reservation, emprunt

    def preparer_retrait(self, id_reservation, id_membre, ids_objets, jour: date) -> date:

        """Signature : def preparer_retrait(self, id_reservation, id_membre, ids_objets, jour: date) -> date

        Résumé : Vérifie la cohérence, la date, la permanence, l'abonnement et la disponibilité des objets avant retrait.

        PRE : `self._reservations`, `self._membres`, `self._abonnements` et `self._objets` sont initialisés.

        POST : Ne modifie pas les dépôts (hors expiration éventuelle via `_confirmee`) ; retourne `reservation.date_prevu_retour`.

        Exceptions :
        - ValidationException : si la réservation est clôturée/introuvable, membre/objets non concordants, hors date/permanence, abonnement inactif, objet non disponible, emprunt bloquant ou conflit.
        """

        reservation = self._confirmee(id_reservation)
        maintenant = self._maintenant()

        if str(reservation.id_membre) != str(id_membre) or {
            str(x) for x in reservation.ids_objets
        } != {str(x) for x in ids_objets}:
            raise ValidationException(
                "Le membre ou l'objet ne correspond pas à la réservation."
            )

        if jour != maintenant.date() or jour != reservation.date_prevu_emprunt:
            raise ValidationException("Le retrait doit avoir lieu à la date prévue.")

        if (
            reservation.heure_debut is None
            or reservation.heure_fin is None
            or not (reservation.heure_debut <= maintenant.time() < reservation.heure_fin)
        ):
            raise ValidationException(
                "Le retrait doit avoir lieu pendant la permanence."
            )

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

        """Signature : def terminer_retrait(self, id_reservation, id_emprunt) -> Reservations

        Résumé : Contrôle la concordance de l'emprunt en cours avec la réservation et clôture celle-ci en `TERMINEE`.

        PRE : `self._reservations` est initialisé et le dépôt d'emprunts résolu expose `get_by_id`.

        POST : Passe le statut de la réservation à `TERMINEE`, l'enregistre dans `self._reservations` et la retourne.

        Exceptions :
        - ValidationException : si le dépôt d'emprunts est absent, la réservation est clôturée/introuvable, l'emprunt est absent/déjà rendu ou ses membres/objets/dates ne correspondent pas.
        """



        reservation = self._confirmee(id_reservation)
        repo_emprunts = self._repo_emprunts()
        if repo_emprunts is None:
            raise ValidationException("Dépôt d'emprunts non configuré.")

        emprunt = repo_emprunts.get_by_id(id_emprunt)

        if emprunt is None or emprunt.date_retour is not None:
            raise ValidationException("Aucun emprunt en cours pour cet identifiant.")

        if str(emprunt.id_membre) != str(reservation.id_membre) or {
            str(x) for x in emprunt.ids_objets
        } != {str(x) for x in reservation.ids_objets}:
            raise ValidationException(
                "L'emprunt ne correspond pas à la réservation."
            )

        if (
            emprunt.date_debut != reservation.date_prevu_emprunt
            or emprunt.date_prevu_retour != reservation.date_prevu_retour
        ):
            raise ValidationException(
                "Les dates de l'emprunt ne correspondent pas à la réservation."
            )

        reservation.cloturer(StatutReservation.TERMINEE, self._maintenant())
        return self._reservations.enregistrer(reservation)

