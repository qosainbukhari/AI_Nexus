class AppException(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.headers = headers


class BadRequestException(AppException):
    def __init__(self, message: str = "Invalid request"):
        super().__init__(
            message=message,
            status_code=400,
            error_code="BAD_REQUEST",
        )


class NotFoundException(AppException):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(
            message=message,
            status_code=404,
            error_code="RESOURCE_NOT_FOUND",
        )


class ConflictException(AppException):
    def __init__(self, message: str = "Resource already exists"):
        super().__init__(
            message=message,
            status_code=409,
            error_code="RESOURCE_CONFLICT",
        )


class UnauthorizedException(AppException):
    def __init__(self, message: str = "Invalid email or password"):
        super().__init__(
            message=message,
            status_code=401,
            error_code="UNAUTHORIZED",
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenException(AppException):
    def __init__(self, message: str = "Insufficient permissions"):
        super().__init__(
            message=message,
            status_code=403,
            error_code="FORBIDDEN",
        )


class RateLimitException(AppException):
    def __init__(
        self,
        retry_after: int,
        message: str = "Too many requests. Please try again later.",
    ):
        super().__init__(
            message=message,
            status_code=429,
            error_code="RATE_LIMITED",
            headers={"Retry-After": str(max(1, retry_after))},
        )


class ServiceUnavailableException(AppException):
    def __init__(
        self,
        message: str = "Service temporarily unavailable",
    ):
        super().__init__(
            message=message,
            status_code=503,
            error_code="SERVICE_UNAVAILABLE",
        )


class ExternalServiceException(AppException):
    """An upstream provider (LLM, OAuth provider) failed."""

    def __init__(
        self,
        message: str = "External service error",
        status_code: int = 502,
        error_code: str = "EXTERNAL_SERVICE_ERROR",
    ):
        super().__init__(
            message=message,
            status_code=status_code,
            error_code=error_code,
        )
