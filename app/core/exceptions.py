# Custom exceptions for ChoralBook

class ChoralBookError(Exception):
    """Base exception class for ChoralBook errors"""
    pass


class UserNotFoundError(ChoralBookError):
    """Raised when a user is not found in the database"""
    pass


class ChoirNotFoundError(ChoralBookError):
    """Raised when a choir is not found"""
    pass


class SongNotFoundError(ChoralBookError):
    """Raised when a song is not found"""
    pass


class CategoryNotFoundError(ChoralBookError):
    """Raised when a category is not found"""
    pass


class ProgramNotFoundError(ChoralBookError):
    """Raised when a program is not found"""
    pass


class PermissionDeniedError(ChoralBookError):
    """Raised when an operation is executed without appropriate permissions"""
    pass


class SyncConflictError(ChoralBookError):
    """Raised when a conflict is detected during synchronization"""
    pass


class DuplicateSongNumberError(ChoralBookError):
    """Raised when trying to assign an already existing song number in the same choir"""
    pass


class EmptySongContentError(ChoralBookError):
    """Raised when a song is created without a title or without lyric blocks"""
    pass


class CategoryInUseError(ChoralBookError):
    """Raised when trying to delete a category that still contains songs"""
    pass