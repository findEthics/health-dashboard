from typing import Optional


class TokenRefreshError(Exception):
    def __init__(self, error_details: str, is_permanent: bool = False, user_id: Optional[str] = None):
        self.error_details = error_details
        self.is_permanent = is_permanent
        self.user_id = user_id
        super().__init__(f"Token refresh failed: {error_details}")
