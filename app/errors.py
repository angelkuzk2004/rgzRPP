class AppError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, detail: str = ""):
        super().__init__(detail)
        self.detail = detail or self.code


class EntityNotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ForbiddenActionError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class InvalidTransitionError(AppError):
    status_code = 409
    code = "INVALID_STATE"


class ConditionFailedError(AppError):
    status_code = 422
    code = "CONDITION_FAILED"
