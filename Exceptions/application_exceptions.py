from __future__ import annotations


class ApplicationException(Exception):
    """Exception de base commune à l'ensemble de l'application."""

    def __init__(self, message: str) -> None:
        cleaned_message = message.strip() if isinstance(message, str) else ""
        if not cleaned_message:
            cleaned_message = "Une erreur applicative est survenue."
        super().__init__(cleaned_message)
        self.message = cleaned_message


class ValidationException(ApplicationException):
    """Levée lorsqu'une donnée fournie ne respecte pas les règles de validation."""


class UserNotFoundException(ApplicationException):
    """Levée lorsqu'un utilisateur recherché n'existe pas."""


class UserAlreadyExistsException(ApplicationException):
    """Levée lorsqu'un utilisateur existe déjà (par exemple même adresse e-mail)."""


class AuthenticationException(ApplicationException):
    """Levée lorsque l'authentification échoue ou que la session est invalide."""


class InvalidPasswordException(ApplicationException):
    """Levée lorsque le mot de passe est invalide, incorrect ou mal confirmé."""


class AuthorizationException(ApplicationException):
    """Levée lorsqu'un utilisateur n'a pas l'autorisation d'effectuer l'action."""


class AdministratorRequiredException(AuthorizationException):
    """Levée lorsqu'une opération exige le rôle administrateur."""


class StorageException(ApplicationException):
    """Levée lors d'une erreur d'accès, de lecture ou d'écriture sur le stockage."""


class JsonFormatException(StorageException):
    """Levée lorsque le fichier JSON est vide, corrompu ou mal formaté."""

class MembreAlreadyExistsException(Exception):
    """Levée lorsqu'un membre existe déjà (même identifiant, e-mail ou matricule)."""


class MembreNotFoundException(Exception):
    """Levée lorsqu'un membre recherché est introuvable."""

class AbonnementAlreadyExistsException(Exception):
    """Levée lorsqu'une formule ou un abonnement existe déjà avec cet identifiant."""


class AbonnementNotFoundException(Exception):
    """Levée lorsqu'une formule ou un abonnement est introuvable."""

class ObjetNotFound(Exception):
    """ levé lorsque l'objet n'existe pas"""

class TypeObjetNotFound(Exception):
    """ levé lorsque le type d'objet n'existe pas"""

class CategorieValeurNotFoundException(Exception):
    """levé lorsque la cathegorie de valeur n'existe pas"""

class CategorieAlreadyExistsException(Exception):
    """ """

class TypeObjetAlreadyExistsException(Exception):
    """ """
class ObjetAlreadyExistsException(Exception):
    """ """