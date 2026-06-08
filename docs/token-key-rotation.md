# Token Encryption Key Rotation

## Background

OAuth tokens stored in `oauth_connections` (`access_token_encrypted`, `refresh_token_encrypted`) are encrypted with [Fernet](https://cryptography.io/en/latest/fernet/) symmetric encryption. The key is `APP_ENCRYPTION_KEY`, stored as a HF Space secret and read via `app/services/encryption.py`.

Fernet encryption is **not key-agnostic**: ciphertext encrypted with key A cannot be decrypted with key B. Rotating the key without migrating existing rows will cause all token decryptions to fail, breaking sync for every user.

---

## When rotation is needed

- Suspected or confirmed key compromise
- Routine key rotation policy (e.g. annual)
- Decommissioning a shared secret that was exposed in logs or config

---

## Option A — Re-encrypt existing rows (zero forced re-auth)

Use this when you want users to stay logged in through the rotation.

### Prerequisites

- Direct Supabase access (service role key or psql)
- Both the **old key** and the **new key** available in the environment running the script

### Steps

1. **Generate a new key** (if you don't have one already):
   ```python
   from cryptography.fernet import Fernet
   print(Fernet.generate_key().decode())
   ```

2. **Run the re-encryption script** against the database:
   ```python
   # re_encrypt_tokens.py
   import os
   import psycopg2
   from cryptography.fernet import Fernet

   OLD_KEY = os.environ["OLD_APP_ENCRYPTION_KEY"]
   NEW_KEY = os.environ["NEW_APP_ENCRYPTION_KEY"]
   DB_URL  = os.environ["DATABASE_URL"]  # postgres://...

   old_f = Fernet(OLD_KEY.encode())
   new_f = Fernet(NEW_KEY.encode())

   conn = psycopg2.connect(DB_URL)
   cur  = conn.cursor()

   cur.execute("""
       SELECT id, access_token_encrypted, refresh_token_encrypted
       FROM oauth_connections
       WHERE status = 'active'
   """)

   rows = cur.fetchall()
   for row_id, enc_access, enc_refresh in rows:
       new_access  = new_f.encrypt(old_f.decrypt(enc_access.encode())).decode()
       new_refresh = new_f.encrypt(old_f.decrypt(enc_refresh.encode())).decode()
       cur.execute("""
           UPDATE oauth_connections
           SET access_token_encrypted  = %s,
               refresh_token_encrypted = %s,
               updated_at = NOW()
           WHERE id = %s
       """, (new_access, new_refresh, row_id))

   conn.commit()
   cur.close()
   conn.close()
   print(f"Re-encrypted {len(rows)} rows.")
   ```

3. **Update the HF Space secret** `APP_ENCRYPTION_KEY` to the new key value.

4. **Restart the Space** (Settings → Factory restart) so the app picks up the new key.

5. **Verify** that sync still works for at least one user before discarding the old key.

---

## Option B — Force re-authentication (simpler, disruptive)

Use this when re-encryption is impractical (e.g. old key is already gone).

### Steps

1. **Revoke all active connections** in the database:
   ```sql
   UPDATE oauth_connections
   SET status     = 'revoked',
       updated_at = NOW()
   WHERE status = 'active';
   ```

2. **Update the HF Space secret** `APP_ENCRYPTION_KEY` to the new key.

3. **Restart the Space.**

4. Users will see an "account not connected" state and must re-authorise via the Connect button. On re-auth the new key encrypts their fresh tokens.

---

## After rotation (both options)

- Delete or archive the old key from any notes, `.env` files, or CI secrets.
- Record the rotation date and reason in your team's runbook or incident log.
- The old key can decrypt old ciphertext forever — treat it as sensitive until fully purged.

---

## Notes

- `encryption.py` uses a single Fernet key (no `MultiFernet` key chaining). If you want zero-downtime rotation in future, consider switching to `MultiFernet([new_f, old_f])` during a transition window.
- The `APP_ENCRYPTION_KEY` must be a valid 32-byte URL-safe base64-encoded string (output of `Fernet.generate_key()`).
