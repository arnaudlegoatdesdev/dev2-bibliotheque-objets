from __future__ import annotations

from Exceptions.application_exceptions import (
    InvalidPasswordException,
    StorageException,
    ValidationException,
)

try:
    from argon2 import PasswordHasher as Argon2PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError
except ImportError:  # pragma: no cover
    Argon2PasswordHasher = None  # type: ignore[assignment,misc]
    InvalidHashError = Exception  # type: ignore[assignment,misc]
    VerificationError = Exception  # type: ignore[assignment,misc]


class PasswordHasher:
    """Gère le hashage sécurisé et la vérification des mots de passe avec Argon2id."""

    MIN_PASSWORD_LENGTH = 8

    def __init__(self, min_length: int = MIN_PASSWORD_LENGTH) -> None:
        """Signature : def __init__(self, min_length: int = MIN_PASSWORD_LENGTH) -> None

        Résumé : Initialise le service de hashage avec la longueur minimale requise et le moteur Argon2id.

        PRE : Aucune contrainte préalable au-delà des contrôles effectués sur `min_length` et l'environnement.

        POST : Initialise `self._min_length` et `self._argon2` ; ne modifie aucun stockage.

        Exceptions :
- ValidationException : si `min_length` n'est pas un entier strictement positif (`>= 1`) ou est un booléen.
- StorageException : si `argon2-cffi` n'est pas disponible.
        """
        if not isinstance(min_length, int) or isinstance(min_length, bool) or min_length < 1:
            raise ValidationException(
                "La longueur minimale du mot de passe doit être un entier supérieur ou égal à 1."
            )

        if Argon2PasswordHasher is None:
            raise StorageException(
                "La bibliothèque argon2-cffi n'est pas disponible."
            )

        self._min_length: int = min_length
        self._argon2 = Argon2PasswordHasher()

    @property
    def min_length(self) -> int:
        """Retourne la longueur minimale requise pour un mot de passe."""
        return self._min_length

    def validate_password_policy(self, plain_password: str) -> None:
        """Signature : def validate_password_policy(self, plain_password: str) -> None

        Résumé : Vérifie qu'un mot de passe en clair est une chaîne non vide d'au moins `self._min_length` caractères.

        PRE : `self._min_length` est initialisé.

        POST : Ne modifie rien ; n'émet aucune sortie si la politique est satisfaite.

        Exceptions :
- InvalidPasswordException : si `plain_password` n'est pas une chaîne non vide ou a une longueur inférieure à `self._min_length`.
        """
        if not isinstance(plain_password, str) or not plain_password:
            raise InvalidPasswordException("Le mot de passe ne peut pas être vide.")

        if len(plain_password) < self._min_length:
            raise InvalidPasswordException(
                f"Le mot de passe doit contenir au moins {self._min_length} caractères."
            )

    def hash_password(self, plain_password: str) -> str:
        """Signature : def hash_password(self, plain_password: str) -> str

        Résumé : Valide la politique puis hashe `plain_password` avec un sel unique via Argon2id.

        PRE : `self._argon2` est disponible ; `self._min_length` est initialisé.

        POST : Ne modifie rien ; retourne un hash Argon2id encodé contenant un sel aléatoire.

        Exceptions :
- InvalidPasswordException : si `plain_password` ne respecte pas la politique de mot de passe.
- StorageException : en cas d'erreur interne du moteur Argon2.
        """
        self.validate_password_policy(plain_password)

        try:
            return self._argon2.hash(plain_password)
        except InvalidPasswordException:
            raise
        except Exception as exc:
            raise StorageException(
                "Erreur technique lors du hashage du mot de passe."
            ) from exc

    def verify_password(self, plain_password: str, password_hash: str) -> bool:
        """Signature : def verify_password(self, plain_password: str, password_hash: str) -> bool

        Résumé : Vérifie si `plain_password` correspond à un hash Argon2id enregistré.

        PRE : `self._argon2` est chargé.

        POST : Ne modifie rien ; retourne `True` en cas de correspondance, `False` si la vérification échoue.

        Exceptions :
- InvalidPasswordException : si `plain_password` est vide, `password_hash` est manquant/mal formé, ou n'utilise pas Argon2.
- StorageException : en cas d'erreur interne du moteur Argon2.
        """
        if not isinstance(plain_password, str) or not plain_password:
            raise InvalidPasswordException("Le mot de passe fourni est vide.")
        if not isinstance(password_hash, str) or not password_hash.strip():
            raise InvalidPasswordException("Le hash enregistré est manquant ou invalide.")

        if not password_hash.startswith("$argon2"):
            raise InvalidPasswordException(
                "Le hash enregistré n'utilise pas un format Argon2 reconnu."
            )

        try:
            return bool(self._argon2.verify(password_hash, plain_password))
        except VerificationError:
            return False
        except InvalidHashError as exc:
            raise InvalidPasswordException(
                "Le format du hash enregistré est invalide."
            ) from exc
        except Exception as exc:
            raise StorageException(
                "Erreur lors de la vérification du hash Argon2."
            ) from exc