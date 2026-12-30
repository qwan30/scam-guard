# Session rotation runbook

The Protect sandbox issues a new random loopback cookie during the one-time `/start` bootstrap. A new gateway process also generates a new cookie and rejects the previous cookie. The gateway now enforces configurable idle and absolute lifetimes and generates a fresh one-time bootstrap code after expiry. [The restart drill](../../wp/WP10/restart-run.txt) verifies restart rotation and encrypted recovery without resending a confirmed transfer. HTTP tests cover both expiry paths.

## Required release behavior

1. Generate a new session identifier at every authenticated bootstrap and after a process restart.
2. Keep the cookie `HttpOnly` and `SameSite=Strict`. Use `Secure` when the serving origin is HTTPS.
3. Bind the session to the intended loopback origin and reject a missing or stale cookie before reading request bodies.
4. Expire sessions at a configured idle and absolute lifetime. Expiry must require a fresh bootstrap or re-authentication and must not resend a financial command.
5. Revoke all active sessions when the underlying Core token or tenant authorization is revoked.
6. Record only an opaque session reference in audit and telemetry. Never log the cookie, bearer token or recovery key.

## Current boundary

The checked-in gateway implements one-time bootstrap, restart rotation, server-side session timestamps, idle timeout and absolute timeout. Expiry invalidates the cookie and creates a new bootstrap code. The browser receives `AUTHENTICATION_REQUIRED` and must bootstrap again without replaying a financial command. The gateway remains a disposable loopback boundary. A production deployment still needs an identity provider, durable session revocation and a user-facing re-authentication flow.

Configure `PROTECT_SESSION_IDLE_SECONDS` and `PROTECT_SESSION_ABSOLUTE_SECONDS` as positive values. The defaults are 15 minutes idle and 8 hours absolute, and the absolute lifetime must be at least the idle lifetime.
