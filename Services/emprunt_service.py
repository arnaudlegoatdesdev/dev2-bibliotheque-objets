from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from Enums.EtatObjet import EtatObjet
from Enums.StatutAbonnement import StatutAbonnement
from Enums.StatutEmprunt import StatutEmprunt
from Enums.StatutObjet import StatutObjet
from Exceptions.application_exceptions import StorageException, ValidationException
from Models.Emprunt import Emprunt
from Repositories.emprunt_repository import EmpruntRepository
from Repositories.objetRepository import ObjetRepository
from Repositories.reservation_repository import ReservationRepository
from Services.ObjetService import ObjetService
from Services.abonnement_service import AbonnementService
from Services.auth_service import AuthService
from Services.facture_emprunt_service import FactureEmpruntService
from Services.formule_abonnement_service import FormuleAbonnementService
from Services.id_generator import next_prefixed_id

ETATS_PRETABLES = (EtatObjet.BON_ETAT, EtatObjet.USURE_NORMALE)


class EmpruntService:
    """Service métier pour les emprunts."""

    def __init__(
        self,
        *,
        auth_service: AuthService | None = None,
        emprunt_repo: EmpruntRepository | None = None,
        abonnement_service: AbonnementService | None = None,
        formule_service: FormuleAbonnementService | None = None,
        objet_service: ObjetService | None = None,
        objet_repo: ObjetRepository | None = None,
        reservation_repo: ReservationRepository | None = None,
        categorie_repo: Any | None = None,
        duree_pret_jours: int = 7,
        duree_prolongation_jours: int = 7,
    ) -> None:

        """Signature : def __init__(self, *, auth_service=None, emprunt_repo=None, abonnement_service=None, formule_service=None, objet_service=None, objet_repo=None, reservation_repo=None, categorie_repo=None, duree_pret_jours=7, duree_prolongation_jours=7) -> None

        Résumé : Initialise le service d'emprunts avec ses dépendances optionnelles et ses durées de prêt/prolongation (EF-EMP-INIT — à adapter).

        PRE : Aucune contrainte préalable au-delà du contrôle des durées.

        POST : Enregistre les références de dépôts/services et les durées sur `self` ; ne modifie aucun stockage.

        Exceptions :
        - ValidationException : si `duree_pret_jours <= 0` ou `duree_prolongation_jours <= 0`.
        """


        if duree_pret_jours <= 0 or duree_prolongation_jours <= 0:
            raise ValidationException("Les durées doivent être supérieures à 0.")

        self._auth_service = auth_service
        self._emprunt_repo = emprunt_repo if emprunt_repo is not None else EmpruntRepository()
        self._abonnement_service = abonnement_service
        self._formule_service = formule_service
        self._objet_service = objet_service
        self._objet_repo = objet_repo
        self._reservation_repo = reservation_repo
        self._categorie_repo = categorie_repo
        self._duree_pret_jours = duree_pret_jours
        self._duree_prolongation_jours = duree_prolongation_jours

    def _a_reservation_bloquante(self, ids_objets: list[Any]) -> bool:
        if self._reservation_repo is None:
            return False

        reservations = (
            self._reservation_repo.lister()
            if hasattr(self._reservation_repo, "lister")
            else []
        )
        cibles = set(ids_objets)

        for resa in reservations:
            statut = getattr(resa, "statut", None) or getattr(resa, "status", None)
            statut_str = str(getattr(statut, "value", statut or "")).upper()
            if statut_str in {"ANNULEE", "ANNULÉE", "EXPIREE", "EXPIRÉE", "CLOTUREE", "TERMINEE"}:
                continue

            resa_objets = getattr(resa, "ids_objets", None)
            if resa_objets is not None and any(obj_id in cibles for obj_id in resa_objets):
                return True

            id_obj = getattr(resa, "id_objet", None)
            if id_obj in cibles:
                return True

        return False

    def marquer_emprunts_en_retard(self) -> list[Emprunt]:

        """Signature : def marquer_emprunts_en_retard(self) -> list[Emprunt]

        Résumé : Passe en `EN_RETARD` et persiste les emprunts en cours dont la date de retour est dépassée à l'instant courant.

        PRE : `self._emprunt_repo` est initialisé et expose `lister()` et `enregistrer(emprunt)`.

        POST : Met à jour et enregistre les emprunts en retard dans `self._emprunt_repo` ; retourne la liste complète des emprunts lus.

        Exceptions :
        - StorageException / AttributeError : si `self._emprunt_repo` est `None` ou échoue lors de la lecture/écriture.
        """
        date_ref = date.today()
        emprunts = self._emprunt_repo.lister()

        for emprunt in emprunts:
            if emprunt.status_emprunt in (StatutEmprunt.EN_RETARD, StatutEmprunt.RETOURNE):
                continue
            try:
                en_retard = emprunt.est_en_retard(date_ref)
            except TypeError:
                en_retard = emprunt.est_en_retard()

            if en_retard:
                emprunt.status_emprunt = StatutEmprunt.EN_RETARD
                self._emprunt_repo.enregistrer(emprunt)

        return emprunts

    def liste_emprunts(self) -> list[Emprunt]:
        """Signature : def liste_emprunts(self) -> list[Emprunt]

        Résumé : Retourne la liste des emprunts stockés dans le dépôt JSON.

        PRE : `self._emprunt_repo` est initialisé et expose `lister()`.

        POST : Ne modifie rien ; retourne la liste des instances `Emprunt`.

        Exceptions :
        - AttributeError : si `self._emprunt_repo` est `None`.
        - StorageException / JsonFormatException : selon l'implémentation du dépôt.
        """

        return self._emprunt_repo.lister()

    @staticmethod
    def _to_date(value: Any) -> date | None:
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return None
            return date.fromisoformat(raw[:10])
        return None

    @staticmethod
    def _get_attr(obj: Any, *names: str, default: Any = None) -> Any:
        if isinstance(obj, dict):
            for name in names:
                if name in obj:
                    return obj[name]
            return default
        for name in names:
            if hasattr(obj, name):
                return getattr(obj, name)
        return default

    @staticmethod
    def _parse_etat_objet(nouvel_etat: EtatObjet | str) -> EtatObjet:
        if isinstance(nouvel_etat, EtatObjet):
            return nouvel_etat
        if isinstance(nouvel_etat, str):
            cleaned = nouvel_etat.strip()
            for member in EtatObjet:
                if member.value == cleaned or member.name.upper() == cleaned.upper():
                    return member
            try:
                return EtatObjet(cleaned)
            except ValueError as exc:
                raise ValidationException("État de retour invalide.") from exc
        raise ValidationException("État de retour invalide.")

    def _calculer_plafond_caution_objets(self, ids_objets: list[Any]) -> int | None:
        """Calcule le plafond de caution depuis les catégories de valeur des objets, si disponible."""
        if self._objet_repo is None or self._categorie_repo is None:
            return None

        total = 0
        found_any = False
        for id_obj in ids_objets:
            objet = self._objet_repo.get_by_id(id_obj)
            if objet is None:
                continue
            cat_id = self._get_attr(
                objet,
                "id_categorie_valeur",
                "categorie_valeur_id",
                "id_categorie",
                "categorie_id",
            )
            if not cat_id:
                continue
            cat = (
                self._categorie_repo.get_by_id(cat_id)
                if hasattr(self._categorie_repo, "get_by_id")
                else None
            )
            if cat is None:
                continue
            montant = self._get_attr(cat, "caution", "montant_caution", "montant", "valeur")
            if isinstance(montant, (int, float)) and not isinstance(montant, bool):
                total += max(0, int(montant))
                found_any = True

        return total if found_any else None

    def verifier_membre(
        self,
        id_membre: Any,
        nombre_objets: int,
        date_debut: date | None = None,
    ) -> bool:

        """Signature : def verifier_membre(self, id_membre: Any, nombre_objets: int, date_debut: date | None = None) -> bool

        Résumé : Vérifie l'abonnement actif et valide à `date_debut`, l'absence de retard et le quota de la formule.

        PRE : `self._abonnement_service`, `self._formule_service` et `self._emprunt_repo` sont initialisés.

        POST : Ne modifie aucun dépôt ; retourne `True` si le membre est éligible à l'emprunt.

        Exceptions :
        - ValidationException : si `nombre_objets <= 0` ou booléen, `id_membre` vide, abonnement absent/inactif/hors période, dates invalides, formule introuvable, emprunt en retard, ou quota dépassé.
        """

        if (
            not isinstance(nombre_objets, int)
            or isinstance(nombre_objets, bool)
            or nombre_objets <= 0
        ):
            raise ValidationException(
                "Le nombre d'objets à emprunter doit être supérieur à 0."
            )

        reference = self._to_date(date_debut) or date.today()
        cible_membre = str(id_membre).strip().lower()
        if not cible_membre:
            raise ValidationException("Identifiant membre invalide.")

        abonnements = self._abonnement_service.list_abonnements() or []
        abos_membre = [
            ab
            for ab in abonnements
            if str(self._get_attr(ab, "id_membre", default="")).strip().lower() == cible_membre
        ]
        if not abos_membre:
            raise ValidationException("Le membre n'a pas d'abonnement.")

        abos_actifs = []
        for ab in abos_membre:
            statut_abo = self._get_attr(ab, "status_abonnement", "statut_abonnement")
            statut_norm = str(getattr(statut_abo, "value", statut_abo) or "").strip().upper()
            if statut_abo == StatutAbonnement.ACTIF or statut_norm == "ACTIF":
                abos_actifs.append(ab)

        if not abos_actifs:
            raise ValidationException("Le membre n'a pas d'abonnement actif.")

        abo = abos_actifs[-1]
        date_debut_abo = self._to_date(self._get_attr(abo, "date_debut"))
        date_fin_abo = self._to_date(self._get_attr(abo, "date_fin"))
        if date_debut_abo is None or date_fin_abo is None:
            raise ValidationException("Dates d'abonnement invalides.")
        if not (date_debut_abo <= reference <= date_fin_abo):
            raise ValidationException(
                "L'abonnement du membre n'est pas valide à cette date."
            )

        id_formule = self._get_attr(abo, "id_type_abonnement")
        formule = self._formule_service.get_formule(id_formule)
        if formule is None:
            raise ValidationException("Formule d'abonnement introuvable.")

        emprunts_en_cours = [
            e
            for e in (self.liste_emprunts() or [])
            if str(self._get_attr(e, "id_membre", default="")).strip().lower() == cible_membre
            and self._to_date(self._get_attr(e, "date_retour")) is None
        ]

        for e in emprunts_en_cours:
            est_retard = getattr(e, "est_en_retard", None)
            if callable(est_retard) and est_retard(reference):
                raise ValidationException("Le membre a un emprunt en retard.")
            prevu = self._to_date(self._get_attr(e, "date_prevu_retour"))
            if not callable(est_retard) and prevu is not None and prevu < reference:
                raise ValidationException("Le membre a un emprunt en retard.")

        objets_deja_empruntes = 0
        for e in emprunts_en_cours:
            ids_objets = self._get_attr(e, "ids_objets", default=[])
            if isinstance(ids_objets, (list, tuple, set)):
                objets_deja_empruntes += len(ids_objets)

        quota_raw = self._get_attr(formule, "nbr_emprunts_possible", default=0)
        quota_max = int(quota_raw) if quota_raw is not None else 0
        if objets_deja_empruntes + nombre_objets > quota_max:
            raise ValidationException(
                "La formule du membre ne permet pas d'emprunter autant d'objets."
            )

        return True

    def sauvegarder(self, emprunt, objets):
        anciens_objets = []

        try:
            for objet in objets:
                ancien = self._objet_repo.get_by_id(objet.id_objet)
                self._objet_repo.update(objet)
                anciens_objets.append(ancien)

            self._emprunt_repo.enregistrer(emprunt)

        except StorageException:
            for ancien in reversed(anciens_objets):
                self._objet_repo.update(ancien)
            raise

    def creer_emprunt(
        self,
        id_membre: Any,
        ids_objets: list[Any],
        id_session: str,
        date_debut: date | None = None,
    ) -> Emprunt:

        """Signature : def creer_emprunt(self, id_membre: Any, ids_objets: list[Any], id_session: str, date_debut: date | None = None) -> Emprunt

        Résumé : Valide l'éligibilité du membre et la disponibilité des objets, puis crée et enregistre un emprunt.

        PRE : `self._auth_service` et `self._emprunt_repo` sont initialisés ; `self._objet_repo` est fourni si le contrôle/mise à jour des objets est requis.

        POST : Enregistre le nouvel `Emprunt` dans `self._emprunt_repo`, passe les objets contrôlés en `StatutObjet.EMPRUNTE` (si `self._objet_repo` est présent) et retourne l'emprunt créé.

        Exceptions :
        - ValidationException : si `ids_objets` est vide/non liste, membre inéligible, objet déjà emprunté/introuvable/indisponible/non prêtable, ou matricule de session absent.
        - AuthenticationException : si `id_session` est invalide, expirée ou inactive.
        """

        if not isinstance(ids_objets, list) or not ids_objets:
            raise ValidationException(
                "Au moins un objet est requis pour créer un emprunt."
            )

        debut = date.today() if date_debut is None else date_debut

        self.verifier_membre(id_membre, len(ids_objets), debut)

        emprunts_existants = self.liste_emprunts()
        emprunts_actifs = [e for e in emprunts_existants if e.date_retour is None]

        objets = []
        for id_obj in ids_objets:
            if any(id_obj in e.ids_objets for e in emprunts_actifs):
                raise ValidationException(f"L'objet {id_obj} est déjà emprunté.")
            if self._objet_repo is not None:
                objet = self._objet_repo.get_by_id(id_obj)
                if objet is None:
                    raise ValidationException(f"Objet introuvable : {id_obj}.")
                if objet.statut != StatutObjet.DISPONIBLE:
                    raise ValidationException(f"L'objet {id_obj} est indisponible.")
                if objet.etat not in ETATS_PRETABLES:
                    raise ValidationException(
                        f"L'objet {id_obj} n'est pas en état d'être prêté."
                    )
                objets.append(objet)

        benevole = self._auth_service.get_authenticated_user(id_session)
        matricule = getattr(benevole, "matricule", None) or getattr(
            benevole, "matricule_admin", None
        )
        if not isinstance(matricule, str) or not matricule.strip():
            raise ValidationException(
                "Le matricule de l'utilisateur connecté est introuvable."
            )

        existing_ids = [
            str(getattr(e, "id_emprunt", None) or getattr(e, "id", ""))
            for e in emprunts_existants
        ]
        nouvel_id = str(next_prefixed_id("EMP", existing_ids))

        emprunt = Emprunt(
            id_emprunt=nouvel_id,
            date_debut=debut,
            date_prevu_retour=debut + timedelta(days=self._duree_pret_jours),
            date_retour=None,
            id_benevole=matricule.strip().upper(),
            ids_objets=list(ids_objets),
            id_membre=id_membre,
        )
        emprunt.caution_restituer = None

        for objet in objets:
            objet.statut = StatutObjet.EMPRUNTE
            if hasattr(objet, "update_at"):
                objet.update_at = datetime.now()

        self.sauvegarder(emprunt, objets)
        return emprunt

    def enregistrer_retour(
        self,
        id_emprunt: Any,
        nouvel_etat: EtatObjet | str,
        date_du_retour: date | str | None = None,
        caution_restituee: int = 0,
    ) -> Emprunt:

        """Signature : def enregistrer_retour(self, id_emprunt: Any, nouvel_etat: EtatObjet | str, date_du_retour: date | str | None = None, caution_restituee: int = 0) -> Emprunt

        Résumé : Clôture un emprunt actif, enregistre l'état et la caution restituée, et met à jour le statut des objets.

        PRE : `self._emprunt_repo` est initialisé ; `self._objet_repo` est fourni si la mise à jour des objets est requise.

        POST : Met à jour `date_retour`, `etat_retour`, `caution_restituer` et `update_at` sur l'emprunt enregistré ; remet les objets en `DISPONIBLE` si l'état est `BON_ETAT`/`USURE_NORMALE` sans réservation bloquante, sinon `INDISPONIBLE`.

        Exceptions :
        - ValidationException : si `caution_restituee` est négative/booléenne/non entière, emprunt introuvable ou déjà rendu, caution supérieure au plafond, `nouvel_etat` invalide, `date_du_retour` invalide ou antérieure à `date_debut`, ou objet introuvable.
        """

        if (
            not isinstance(caution_restituee, int)
            or isinstance(caution_restituee, bool)
            or caution_restituee < 0
        ):
            raise ValidationException(
                "Le montant de la caution restituée doit être un entier positif ou nul."
            )

        emprunt = self._emprunt_repo.get_by_id(id_emprunt)
        if emprunt is None:
            raise ValidationException("Emprunt introuvable.")

        if emprunt.date_retour is not None:
            raise ValidationException("Cet emprunt a déjà été rendu.")

        plafond_caution = self._calculer_plafond_caution_objets(emprunt.ids_objets)
        if plafond_caution is not None and plafond_caution > 0 and caution_restituee > plafond_caution:
            raise ValidationException(
                "La caution restituée ne peut pas dépasser la caution maximale des objets."
            )

        etat = self._parse_etat_objet(nouvel_etat)

        retour = self._to_date(date_du_retour)
        if retour is None:
            if date_du_retour is None:
                retour = date.today()
            elif isinstance(date_du_retour, str):
                try:
                    retour = date.fromisoformat(date_du_retour.strip()[:10])
                except ValueError as exc:
                    raise ValidationException("Date de retour invalide.") from exc
            else:
                raise ValidationException("Date de retour invalide.")

        date_debut = self._to_date(emprunt.date_debut)
        if date_debut is not None and retour < date_debut:
            raise ValidationException("La date de retour est antérieure au début du prêt.")

        ETATS_REMISE_DISPONIBLE = (
            EtatObjet.BON_ETAT,
            EtatObjet.USURE_NORMALE,
        )

        objets_mis_a_jour = []
        if self._objet_repo is not None:
            reservation_active = self._a_reservation_bloquante(emprunt.ids_objets)
            nouveau_statut = (
                StatutObjet.DISPONIBLE
                if etat in ETATS_REMISE_DISPONIBLE and not reservation_active
                else StatutObjet.INDISPONIBLE
            )
            now = datetime.now()
            for id_obj in emprunt.ids_objets:
                objet = self._objet_repo.get_by_id(id_obj)
                if objet is None:
                    raise ValidationException(f"Objet introuvable : {id_obj}.")
                objet.etat = etat
                objet.statut = nouveau_statut
                if hasattr(objet, "update_at"):
                    objet.update_at = now
                objets_mis_a_jour.append(objet)

        emprunt.enregistrer_retour(retour)
        emprunt.etat_retour = etat
        emprunt.caution_restituer = caution_restituee
        emprunt.update_at = datetime.now()

        self.sauvegarder(emprunt, objets_mis_a_jour)
        return emprunt

    def prolonger_emprunt(
        self,
        id_emprunt: Any,
        jours: int | None = None,
    ) -> Emprunt:

        """Signature : def prolonger_emprunt(self, id_emprunt: Any, jours: int | None = None) -> Emprunt

        Résumé : Prolonge une unique fois la date de retour prévue d'un emprunt actif sans réservation bloquante (EF-EMP-PROLONG — à adapter).

        PRE : `self._emprunt_repo` est initialisé.

        POST : Ajoute `jours` (ou `self._duree_prolongation_jours`) à `date_prevu_retour`, marque `a_ete_prolonge = True`, actualise `update_at` et enregistre l'emprunt.

        Exceptions :
        - ValidationException : si l'emprunt est introuvable, déjà rendu, déjà prolongé, bloqué par une réservation, ou si la durée est `<= 0`.
        """

        emprunt = self._emprunt_repo.get_by_id(id_emprunt)

        if emprunt is None:
            raise ValidationException("Emprunt introuvable.")
        if emprunt.date_retour is not None:
            raise ValidationException("Cet emprunt a déjà été rendu.")
        if emprunt.a_ete_prolonge:
            raise ValidationException("Cet emprunt a déjà été prolongé.")
        if self._a_reservation_bloquante(emprunt.ids_objets):
            raise ValidationException("Une réservation empêche la prolongation.")

        ajout = self._duree_prolongation_jours if jours is None else jours
        if ajout <= 0:
            raise ValidationException("La durée de prolongation doit être supérieure à 0.")

        emprunt.date_prevu_retour += timedelta(days=ajout)
        emprunt.a_ete_prolonge = True
        emprunt.update_at = datetime.now()

        self._emprunt_repo.enregistrer(emprunt)
        return emprunt