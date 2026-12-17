from src.utils.exceptions.error_codes import ErrorCode


class AppError(Exception):
    def __init__(self, error_code: ErrorCode, detail: str | None = None):
        self.error_code = error_code
        self.detail = detail
        super().__init__(detail or error_code.message)
    
class InvalidDocumentError(AppError):
    pass

class RepositoryError(AppError):
    pass

class DocumentNotFoundError(AppError): 
    pass

class ServiceError(AppError):
    pass

class ClientError(AppError): pass 

class JobSourceError(Exception):
    """Raised when fetching or parsing posts from the job source fails."""

class ExtractionError(AppError):
    """Raised when a job post cannot be extracted into the expected schema."""
    pass

class JobPostNotFoundError(AppError):
    pass

class NotificationError(AppError):
    """Raised when a job notification cannot be sent."""
    pass
