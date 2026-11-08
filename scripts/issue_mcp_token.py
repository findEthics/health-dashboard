#!/usr/bin/env python3
"""Issue or revoke a health-coach MCP token.

The raw token is printed once and never stored; only sha256(token) goes to the
database. Identity for every MCP request is resolved from this token, so no user
id is ever hardcoded in env or passed as a tool argument.

Usage:
    python -m scripts.issue_mcp_token --email you@example.com --label hermes-laptop
    python -m scripts.issue_mcp_token --list
    python -m scripts.issue_mcp_token --revoke <token_id>
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
from datetime import datetime, timezone

from app.api.deps import get_db


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue(email: str, label: str) -> int:
    db = get_db()
    res = db.table("users").select("id,email").eq("email", email).maybe_single().execute()
    user = (res.data if res is not None else None) or None
    if not user:
        print(f"No user with email {email!r}", file=sys.stderr)
        return 1

    from app.services.ownership import is_owner
    if not is_owner(db, user["id"]):
        print("Token issuance denied: designated active owner required", file=sys.stderr)
        return 1
    token = "hc_" + secrets.token_urlsafe(32)
    db.table("mcp_tokens").insert(
        {"user_id": user["id"], "token_hash": _hash(token), "label": label}
    ).execute()

    print("Token issued. Store it now — it is not recoverable.\n")
    print(f"  user   : {user['email']}")
    print(f"  label  : {label}")
    print(f"  token  : {token}\n")
    return 0


def list_tokens() -> int:
    db = get_db()
    rows = (
        db.table("mcp_tokens")
        .select("id,user_id,label,created_at,last_used_at,revoked_at")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    if not rows:
        print("No MCP tokens issued.")
        return 0
    for r in rows:
        state = "REVOKED" if r["revoked_at"] else "active"
        print(
            f"{r['id']}  {state:8}  {r['label']:20}  "
            f"created={r['created_at'][:10]}  last_used={r['last_used_at'] or '-'}"
        )
    return 0


def revoke(token_id: str) -> int:
    db = get_db()
    db.table("mcp_tokens").update(
        {"revoked_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", token_id).execute()
    print(f"Revoked {token_id}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--email")
    p.add_argument("--label", default="unnamed-client")
    p.add_argument("--list", action="store_true")
    p.add_argument("--revoke")
    a = p.parse_args()

    if a.list:
        return list_tokens()
    if a.revoke:
        return revoke(a.revoke)
    if a.email:
        return issue(a.email, a.label)
    p.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
