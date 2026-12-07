"""Domain-specific exceptions so callers can handle failures precisely."""


class GSTSahayakError(Exception):
    """Base class for all application errors."""


class CaseNotFoundError(GSTSahayakError):
    pass


class UnsupportedCaseTypeError(GSTSahayakError):
    pass


class FolderError(GSTSahayakError):
    pass
