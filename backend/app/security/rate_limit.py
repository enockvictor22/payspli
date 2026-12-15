"""Rate limiting for sensitive endpoints (docs/Security.md §1; SlowAPI)."""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
