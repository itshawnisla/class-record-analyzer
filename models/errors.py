"""Custom exceptions.

Every error the user can cause inherits from AppError and carries the HTTP
status the API should answer with, so one handler in app.py covers them all.
"""


class AppError(Exception):
    status = 400


class ValidationError(AppError):
    """The request or a form field has a wrong value."""


class NotLoggedInError(AppError):
    status = 401


class ForbiddenError(AppError):
    status = 403


class NotFoundError(AppError):
    status = 404


class ConflictError(AppError):
    """The value is valid but clashes with something already saved."""

    status = 409


class TooManyAttemptsError(AppError):
    status = 429


class PipelineError(AppError):
    """The whole import must stop (as opposed to one bad row)."""


class FileReadError(PipelineError):
    """The file is missing, empty, too large or not readable as CSV."""


class SchemaError(PipelineError):
    """The columns of the file do not match the class setup."""


class RowError(PipelineError):
    """One row is invalid. The pipeline rejects that row and continues."""


class ChartServiceError(AppError):
    """QuickChart did not answer with an image."""

    status = 503
