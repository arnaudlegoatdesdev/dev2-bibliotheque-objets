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

try:
    import bcrypt
except ImportError:  # pragma: no cover
    bcrypt = None  # type: ignore[assignment]


class PasswordHasher:
    """Gère le hashage sécurisé et la vérification des mots de passe."""

    MIN_PASSWORD_LENGTH = 8

    def __init__(self, min_length: int = MIN_PASSWORD_LENGTH) -> None:
        """Initialise le service de hashage de mots de passe.

        PRE :
        - `min_length` est un entier strictement positif (`>= 1`).
        - Au moins une bibliothèque adaptée (`argon2-cffi` ou `bcrypt`) est disponible.

        POST :
        - L'instance est prête à hasher avec un sel unique et vérifier les mots de passe.

        RAISES :
        - ValidationException : si `min_length` est invalide.
        - StorageException : si aucune bibliothèque de hashage sécurisée n'est installée.
        """
        if not isinstance(min_length, int) or isinstance(min_length, bool) or min_length < 1:
            raise ValidationException(
                "La longueur minimale du mot de passe doit être un entier supérieur ou égal à 1."
            )

        if Argon2PasswordHasher is None and bcrypt is None:
            raise StorageException(
                "Aucune bibliothèque de hashage sécurisée (argon2-cffi ou bcrypt) n'est disponible."
            )

        self._min_length: int = min_length
        self._argon2 = Argon2PasswordHasher() if Argon2PasswordHasher is not None else None

    @property
    def min_length(self) -> int:
        """Retourne la longueur minimale requise pour un mot de passe."""
        return self._min_length

    def validate_password_policy(self, plain_password: str) -> None:
        """Vérifie qu'un mot de passe en clair respecte les règles de sécurité minimales.

        PRE :
        - `plain_password` est fourni par l'appelant.

        POST :
        - Aucune exception n'est levée si le mot de passe respecte la politique définie.

        RAISES :
        - InvalidPasswordException : si le mot de passe n'est pas une chaîne valide ou est trop court.
        """
        if not isinstance(plain_password, str) or not plain_password:
            raise InvalidPasswordException("Le mot de passe ne peut pas être vide.")

        if len(plain_password) < self._min_length:
            raise InvalidPasswordException(
                f"Le mot de passe doit contenir au moins {self._min_length} caractères."
            )

    def hash_password(self, plain_password: str) -> str:
        """Hashe un mot de passe en clair avec un sel unique (Argon2id ou bcrypt).

        PRE :
        - `plain_password` est une chaîne valide respectant la politique de mot de passe.

        POST :
        - Retourne un hash encodé contenant un sel unique aléatoire.
        - Le mot de passe en clair n'est jamais retourné ni inclus dans un message d'erreur.

        RAISES :
        - InvalidPasswordException : si le mot de passe ne respecte pas les règles de validité.
        - StorageException : si le moteur de hashage rencontre une erreur interne.
        """
        self.validate_password_policy(plain_password)

        try:
            if self._argon2 is not None:
                return self._argon2.hash(plain_password)

            assert bcrypt is not None
            salt = bcrypt.gensalt()
            hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
            return hashed.decode("utf-8")
        except InvalidPasswordException:
            raise
        except Exception as exc:
            raise StorageException(
                "Erreur technique lors du hashage du mot de passe."
            ) from exc

    def verify_password(self, plain_password: str, password_hash: str) -> bool:
        """Vérifie si un mot de passe en clair correspond au hash enregistré.

        PRE :
        - `plain_password` est une chaîne non vide.
        - `password_hash` est une chaîne non vide représentant un hash existant.

        POST :
        - Retourne `True` si le mot de passe correspond au hash, `False` s'il est incorrect.

        RAISES :
        - InvalidPasswordException : si `plain_password` ou `password_hash` est vide ou mal formé.
        - StorageException : si le hash utilise un format non pris en charge par l'environnement.
        """
        if not isinstance(plain_password, str) or not plain_password:
            raise InvalidPasswordException("Le mot de passe fourni est vide.")
        if not isinstance(password_hash, str) or not password_hash.strip():
            raise InvalidPasswordException("Le hash enregistré est manquant ou invalide.")

        # Format Argon2 (ex. $argon2id$...)
        if password_hash.startswith("$argon2"):
            if self._argon2 is None:
                raise StorageException(
                    "Le format de hash Argon2 n'est pas pris en charge dans cet environnement."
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

        # Format bcrypt (ex. $2b$... ou $2a$...)
        if password_hash.startswith(("$2a$", "$2b$", "$2y$")):
            if bcrypt is None:
                raise StorageException(
                    "Le format de hash bcrypt n'est pas pris en charge dans cet environnement."
                )
            try:
                return bool(
                    bcrypt.checkpw(
                        plain_password.encode("utf-8"),
                        password_hash.encode("utf-8"),
                    )
                )
            except ValueError as exc:
                raise InvalidPasswordException(
                    "Le format du hash bcrypt est invalide."
                ) from exc
            except Exception as exc:
                raise StorageException(
                    "Erreur lors de la vérification du hash bcrypt."
                ) from exc

        raise InvalidPasswordException(
            "Le hash enregistré n'utilise pas un algorithme de hashage sécurisé reconnu."
        )