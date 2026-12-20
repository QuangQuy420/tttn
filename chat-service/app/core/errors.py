"""`ChatError` — a failure with its own HTTP status, envelope `error.code` and a Vietnamese
message safe to show to the customer."""


class ChatError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
