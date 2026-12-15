"""API error type matching the documented envelope (docs/API-Documentation.md §10)."""

import uuid


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.request_id = f"req_{uuid.uuid4().hex[:16]}"

    def to_body(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "request_id": self.request_id,
            }
        }
