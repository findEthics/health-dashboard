"""Fail-closed single-owner admission for this personal dashboard."""
import logging
logger = logging.getLogger(__name__)


def get_owner(db):
    try:
        result = db.table("personal_owner").select("user_id").eq("singleton", True).maybe_single().execute()
        if not result or not isinstance(result.data, dict):
            return None
        user = db.table("users").select("id,email,google_subject_id,is_active").eq("id", result.data["user_id"]).maybe_single().execute()
        if not user or not isinstance(user.data, dict) or user.data.get("is_active") is not True:
            return None
        return user.data
    except Exception:
        logger.warning("Owner registration unavailable; admission denied")
        return None


def is_owner(db, user_id):
    owner = get_owner(db)
    return bool(owner and owner["id"] == user_id)


def admits_google_identity(db, userinfo):
    owner = get_owner(db)
    return bool(owner and userinfo.get("verified_email") is True
                and userinfo.get("id") == owner["google_subject_id"]
                and userinfo.get("email", "").casefold() == owner["email"].casefold())
