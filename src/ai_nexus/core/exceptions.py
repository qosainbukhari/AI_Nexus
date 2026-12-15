class AppException(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
    ):
        super().__init__(message)

        self.message = message
        self.status_code = status_code
        self.error_code = error_code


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
    def __init__(
        self,
        message: str = "Invalid email or password",
    ):
        super().__init__(
            message=message,
            status_code=401,
            error_code="UNAUTHORIZED",
        )


class ForbiddenException(AppException):
    def __init__(
        self,
        message: str = "Insufficient permissions",
    ):
        super().__init__(
            message=message,
            status_code=403,
            error_code="FORBIDDEN",
        )
