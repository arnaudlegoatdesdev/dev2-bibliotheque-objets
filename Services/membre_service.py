from __future__ import annotations

from datetime import datetime
import re
from typing import Any
from uuid import uuid4

from Exceptions.application_exceptions import *
from Models.Abonnement import Abonnement
from Repositories.membre_Repository import MembreRepository
from Models.Membre import Membre

from datetime import date, datetime
from typing import Any

from Services.id_generator import next_prefixed_id

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ADRESSE_BELGE_RE = re.compile(
    r"^(?P<rue>[A-Za-zÀ-ÖØ-öø-ÿ0-9'’.\-\s]{2,100}?)\s+"
    r"(?P<numero>\d+[A-Za-z]?(?:[-/]\d+[A-Za-z]?)?)"
    r"(?:\s*(?:,?\s*(?:bte|bo[iî]te|b)\s*|/)\s*(?P<boite>[A-Za-z0-9\-]+))?"
    r"\s*,?\s+"
    r"(?P<cp>[1-9]\d{3})\s+"
    r"(?P<commune>[A-Za-zÀ-ÖØ-öø-ÿ'’.\-\s]{2,80})$",
    re.IGNORECASE,
)

def _add_one_year(start_date: date) -> date:
    """Signature : def _add_one_year(start_date: date) -> date

    Résumé : Ajoute exactement un an à une date en ramenant le 29 février au 28 février.

    PRE : `start_date` est une instance de `date` valide.

    POST : Ne modifie rien ; retourne une `date` à `year + 1` (ou `28 février` si `start_date` est un `29 février`).

    Exceptions :
    - Aucune exception levée pour une `date` valide.
    """
    try:
        return start_date.replace(year=start_date.year + 1)
    except ValueError:
        return start_date.replace(month=2, day=28, year=start_date.year + 1)

def _resolve_benevole_matricule(auth_service: Any, session_id: str) -> str:

    """Signature : def _resolve_benevole_matricule(auth_service: Any, session_id: str) -> str

    Résumé : Résout et normalise le matricule du bénévole connecté à partir de `session_id`.

    PRE : `auth_service` (si non `None`) expose `get_current_user(session_id)`.

    POST : Ne modifie pas les dépôts ; retourne le matricule en majuscules sans espaces superflus.

    Exceptions :
    - ValidationException : si `session_id` est vide/mauvais type, `auth_service` est `None`, ou le matricule est absent/vide.
    - AuthenticationException : si la session est invalide, expirée ou inactive.
    """

    if not isinstance(session_id, str) or not session_id.strip():
        raise ValidationException("L'identifiant de session (session_id) est requis.")
    if auth_service is None:
        raise ValidationException("Le service d'authentification est requis.")

    user = auth_service.get_current_user(session_id.strip())
    raw_matricule = getattr(user, "matricule", None) or getattr(
        user, "mat_benevole", None
    )
    if not isinstance(raw_matricule, str) or not raw_matricule.strip():
        raise ValidationException(
            "Le matricule de l'utilisateur connecté (mat_benevole) est introuvable."
        )
    return raw_matricule.strip().upper()


class MembreService:
    """Service métier pour la gestion des membres et de leur abonnement initial."""

    def __init__(
        self,
        membre_repo: Any,
        abonnement_repo: Any | None = None,
        formule_repo: Any | None = None,
        auth_service: Any | None = None,
    ) -> None:

        """Signature : def __init__(self, membre_repo: Any, abonnement_repo: Any | None = None, formule_repo: Any | None = None, auth_service: Any | None = None) -> None

        Résumé : Initialise le service des membres avec son dépôt obligatoire et ses dépendances optionnelles.

        PRE : Aucune contrainte préalable au-delà du contrôle de non-nullité de `membre_repo`.

        POST : Affecte `self._membre_repo`, `self._abonnement_repo`, `self._formule_repo` et `self._auth_service` ; ne modifie aucun dépôt.

        Exceptions :
        - ValidationException : si `membre_repo` est `None`.
        """

        if membre_repo is None:
            raise ValidationException("Le dépôt des membres est requis.")
        self._membre_repo = membre_repo
        self._abonnement_repo = abonnement_repo
        self._formule_repo = formule_repo
        self._auth_service = auth_service

    def _validate_non_empty_str(self, value: Any, field_label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValidationException(f"{field_label} est obligatoire.")
        return value.strip()

    def validate_adresse_belge(self, adresse: Any) -> str:

        """Signature : def validate_adresse_belge(self, adresse: Any) -> str

        Résumé : Valide et normalise une adresse postale belge au format 'Rue Numéro [bte X], CP Commune'.

        PRE : Aucune contrainte préalable au-delà de l'appel de méthode.

        POST : Ne modifie rien ; retourne l'adresse normalisée avec espaces condensés et boîte éventuelle.

        Exceptions :
        - TypeError : si `adresse` n'est pas une instance de `str`.
        - ValueError : si `adresse` est vide, ne correspond pas au motif belge ou si la rue ne contient aucune lettre.
        """

        if not isinstance(adresse, str):
            raise TypeError(f"L'adresse doit être une chaîne de caractères (str), reçu {type(adresse).__name__}.")

        cleaned = re.sub(r"\s+", " ", adresse).strip()
        if not cleaned:
            raise ValueError("L'adresse ne peut pas être vide.")

        match = ADRESSE_BELGE_RE.match(cleaned)
        if not match:
            raise ValueError(
                "Adresse belge invalide. Format attendu : 'Rue Numéro, CodePostal Commune' (ex. : 'Rue de la Loi 16, 1000 Bruxelles')."
            )

        rue = match.group("rue").strip(" ,")
        numero = match.group("numero").strip()
        boite = match.group("boite")
        cp = match.group("cp")
        commune = match.group("commune").strip(" ,")

        if not any(ch.isalpha() for ch in rue):
            raise ValueError("Le nom de la rue doit contenir au moins une lettre.")

        boite_part = f" bte {boite}" if boite else ""
        return f"{rue} {numero}{boite_part}, {cp} {commune}"

    def _validate_telephone(self, telephone: Any) -> str:
        if isinstance(telephone, bool):
            raise ValidationException("Le numéro de téléphone est invalide.")

        if isinstance(telephone, int):
            telephone = str(telephone)

        if not isinstance(telephone, str) or not telephone.strip():
            raise ValidationException("Le numéro de téléphone est obligatoire.")

        # Suppression des espaces et séparateurs
        cleaned = re.sub(r"[\s\-\.\(\)]", "", telephone.strip())

        # Normalisation de l'indicatif belge
        if cleaned.startswith("+32"):
            cleaned = "0" + cleaned[3:]
        elif cleaned.startswith("0032"):
            cleaned = "0" + cleaned[4:]

        # Validation du numéro belge
        pattern = r"^0(?:[1-9]\d{7,8})$"

        if not re.fullmatch(pattern, cleaned):
            raise ValidationException(
                "Le numéro de téléphone doit respecter le format belge."
            )

        return cleaned

    def _validate_date_debut(self, date_debut: date | str | None) -> date:
        if date_debut is None:
            return date.today()
        if isinstance(date_debut, datetime):
            return date_debut.date()
        if isinstance(date_debut, date):
            return date_debut
        if isinstance(date_debut, str) and date_debut.strip():
            try:
                return date.fromisoformat(date_debut.strip())
            except ValueError as exc:
                raise ValidationException(
                    "La date de début doit être au format AAAA-MM-JJ."
                ) from exc
        raise ValidationException("La date de début fournie est invalide.")

    def _validate_email(self, email: Any) -> str:
        cleaned = self._validate_non_empty_str(email, "email").lower()
        if not _EMAIL_PATTERN.match(cleaned):
            raise ValidationException("L'adresse e-mail fournie n'est pas valide.")
        return cleaned

    def _to_dict(self, membre: Any) -> dict[str, Any]:
        tel_val = getattr(membre, "tel", None)
        if tel_val is None:
            tel_val = getattr(membre, "telephone", None)
        return {
            "id_membre": membre.id_membre,
            "nom": membre.nom,
            "prenom": membre.prenom,
            "email": getattr(membre, "email", None),
            "tel": tel_val,
            "telephone": tel_val,
            "adresse": getattr(membre, "adresse", None),
            "image": getattr(membre, "image", None),
            "mat_benevole": membre.mat_benevole,
            "create_at": membre.create_at.isoformat()
            if isinstance(getattr(membre, "create_at", None), datetime)
            else str(getattr(membre, "create_at", "")),
            "update_at": membre.update_at.isoformat()
            if isinstance(getattr(membre, "update_at", None), datetime)
            else str(getattr(membre, "update_at", "")),
        }

    def create_membre_with_abonnement(
        self,
        session_id: str,
        nom: str,
        prenom: str,
        id_formule_abonnement: str,
        email: str | None = None,
        image: str | None = None,
        telephone: str | None = None,
        adresse: str | None = None,
        date_debut: date | str | None = None,
    ) -> dict[str, Any]:

        """Signature : def create_membre_with_abonnement(self, session_id: str, nom: str, prenom: str, id_formule_abonnement: str, email: str | None = None, image: str | None = None, telephone: str | None = None, adresse: str | None = None, date_debut: date | str | None = None) -> dict[str, Any]

        Résumé : Valide les données, vérifie l'unicité de l'e-mail, crée un membre (`MEM`) et son abonnement initial (`ABN`) d'un an avec rollback en cas d'échec.

        PRE : `self._membre_repo`, `self._abonnement_repo`, `self._formule_repo` et `self._auth_service` sont initialisés.

        POST : Persiste le `Membre` et l'`Abonnement` associé dans leurs dépôts respectifs et retourne `{"membre": ..., "abonnement": ...}`. Si la création de l'abonnement échoue, tente de supprimer le membre créé avant de propager l'exception.

        Exceptions :
        - ValidationException : si un dépôt requis est `None`, `session_id`/matricule invalide, champ obligatoire vide, e-mail/téléphone/date invalide, formule introuvable, ou e-mail déjà utilisé.
        - AuthenticationException : si la session est invalide, expirée ou inactive.
        - TypeError / ValueError : si `adresse` est d'un mauvais type ou non conforme au format belge.
        """

        if self._abonnement_repo is None or self._formule_repo is None:
            raise ValidationException(
                "Les dépôts d'abonnements et de formules sont requis pour créer un membre avec abonnement."
            )

        mat_benevole = _resolve_benevole_matricule(self._auth_service, session_id)
        clean_nom = self._validate_non_empty_str(nom, "Le nom du membre")
        clean_prenom = self._validate_non_empty_str(prenom, "Le prénom du membre")
        clean_formule_id = self._validate_non_empty_str(
            id_formule_abonnement, "La formule d'abonnement"
        )
        clean_email = self._validate_email(email)
        clean_tel = self._validate_telephone(telephone)

        clean_adresse = self.validate_adresse_belge(adresse)
        start_dt = self._validate_date_debut(date_debut)
        end_dt = _add_one_year(start_dt)

        # Vérifie que la formule existe avant toute persistance
        formule = self._formule_repo.get_by_id(clean_formule_id)
        if formule is None:
            raise ValidationException("La formule d'abonnement sélectionnée est introuvable.")

        existing_membres = self._membre_repo.list_membres()
        if clean_email:
            for m in existing_membres:
                m_email = getattr(m, "email", None)
                if isinstance(m_email, str) and m_email.strip().lower() == clean_email.lower():
                    raise ValidationException(
                        f"Un membre avec l'email '{clean_email}' existe déjà."
                    )

        membre_ids = [str(m.id_membre) for m in existing_membres]
        id_membre = next_prefixed_id("MEM", membre_ids)

        membre = Membre(
            id_membre=id_membre,
            nom=clean_nom,
            prenom=clean_prenom,
            email=clean_email,
            tel=clean_tel,
            adresse=clean_adresse,
            mat_benevole=mat_benevole,
            image=image,
        )
        saved_membre = self._membre_repo.add(membre)

        try:
            existing_abonnements = self._abonnement_repo.list_all()
            abn_ids = [str(a.id_abonnement) for a in existing_abonnements]
            id_abonnement = next_prefixed_id("ABN", abn_ids)

            abonnement = Abonnement(
                id_abonnement=id_abonnement,
                id_membre=saved_membre.id_membre,
                id_formule_abonnement=formule.id_type_abonnement,
                date_debut=start_dt,
                date_fin=end_dt,
                mat_benevole=mat_benevole,
            )
            saved_abonnement = self._abonnement_repo.add(abonnement)
        except Exception:
            # Rollback du membre si la création de l'abonnement échoue
            if hasattr(self._membre_repo, "delete"):
                try:
                    self._membre_repo.delete(saved_membre.id_membre)
                except Exception:
                    pass
            raise

        return {
            "membre": self._to_dict(saved_membre),
            "abonnement": {
                "id_abonnement": saved_abonnement.id_abonnement,
                "id_membre": saved_abonnement.id_membre,
                "id_type_abonnement": saved_abonnement.id_type_abonnement,
                "date_debut": saved_abonnement.date_debut.isoformat(),
                "date_fin": saved_abonnement.date_fin.isoformat(),
                "mat_benevole": saved_abonnement.mat_benevole,
            },
        }

    def update_membre(
        self,
        id_membre: str,
        nom: str | None = None,
        prenom: str | None = None,
        email: str | None = None,
        tel: str | None = None,
        adresse: str | None = None,
        image: str | None = None,
    ) -> dict[str, Any]:

        """Signature : def update_membre(self, id_membre: str, nom: str | None = None, prenom: str | None = None, email: str | None = None, tel: str | None = None, adresse: str | None = None, image: str | None = None) -> dict[str, Any]

        Résumé : Met à jour les champs non `None` d'un membre existant et actualise `update_at` si présent.

        PRE : `self._membre_repo` est initialisé et expose `get_by_id` et `update`.

        POST : Met à jour le membre dans `self._membre_repo` (en positionnant `None` si une chaîne fournie est vide après `.strip()`) et retourne sa représentation dictionnaire.

        Exceptions :
        - ValidationException : si `nom` ou `prenom` (lorsque non `None`) est vide ou d'un mauvais type.
        - NotFoundException / StorageException : selon l'implémentation du dépôt lors de la lecture ou de la mise à jour.
        """

        membre = self._membre_repo.get_by_id(id_membre)

        if nom is not None:
            membre.nom = self._validate_non_empty_str(nom, "Le nom du membre")
        if prenom is not None:
            membre.prenom = self._validate_non_empty_str(prenom, "Le prénom du membre")
        if email is not None:
            membre.email = email.strip() or None
        if tel is not None:
            membre.telephone = tel.strip() or None
        if adresse is not None:
            membre.adresse = adresse.strip() or None
        if image is not None:
            membre.image = image.strip() or None

        if hasattr(membre, "update_at"):
            membre.update_at = datetime.today()

        updated = self._membre_repo.update(membre)
        return self._to_dict(updated)

    def list_membres(self) -> list[dict[str, Any]]:

        """Signature : def list_membres(self) -> list[dict[str, Any]]

        Résumé : Retourne tous les membres sous forme de liste de dictionnaires.

        PRE : `self._membre_repo` est initialisé et expose `list_membres()`.

        POST : Ne modifie rien ; retourne une liste (éventuellement vide) de dictionnaires.

        Exceptions :
        - StorageException / JsonFormatException : selon l'implémentation de `list_membres()`.
        """
        return [self._to_dict(m) for m in self._membre_repo.list_membres()]

    def get_membre(self, id_membre: str) -> dict[str, Any]:

        """Signature : def get_membre(self, id_membre: str) -> dict[str, Any]

        Résumé : Récupère et sérialise un membre par son identifiant (EF-MEM-GET — à adapter).

        PRE : `self._membre_repo` est initialisé et expose `get_by_id(id_membre)`.

        POST : Ne modifie rien ; retourne le dictionnaire du membre trouvé.

        Exceptions :
        - NotFoundException / ValidationException : si l'identifiant est introuvable ou invalide selon le dépôt.
        """
        return self._to_dict(self._membre_repo.get_by_id(id_membre))
