# Security Policy

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private reporting: go to the repository's **Security** tab and choose **Report a vulnerability**. Include:

- what the issue is and which component it affects (API route, file, function),
- steps to reproduce or a proof of concept,
- the impact you expect.

You should get an acknowledgement within 7 days. Once a fix is ready, it will be released and you will be credited unless you prefer not to be.

## Supported versions

Only the latest commit on `main` gets security fixes.

## Scope and threat model

Finvy is a **paper-trading** app: it holds no real money and connects to no broker. It does hold account data (emails, password hashes, profile details such as name, phone, city and date of birth, sessions) and API keys for third-party services, so those are what we protect.

In scope:

- Authentication or authorization bypass (reading or changing another user's data).
- Injection, SSRF, path traversal or remote code execution.
- Leaks of secrets, tokens or personal data.

## Known limitations

These are known and tracked. Reports that only restate them are welcome as pull requests rather than advisories:

| Area | Limitation |
|---|---|
| Sessions | Tokens never expire (revocation and logout only), and are stored in `localStorage` |
| OAuth | The session token is passed to the frontend in the redirect URL query string |
| Rate limiting | None on login, OTP and RAG routes (OTP codes do lock after 5 wrong attempts) |
| OTP state | Kept in process memory |
| Public AI routes | `/api/rag/*` and `/api/rlhf` do not require a login and can spend Gemini quota |
| Model files | `torch.load(..., weights_only=False)` is used on the bundled checkpoints. Only load checkpoints you trust |
| Transport | The Compose stack serves plain HTTP. Put TLS in front for any non-local use ([docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#production-notes)) |

## Hardening history

Before this repository was published:

- every `{email}` route and every route taking an `email` in the body now requires a session for that same user,
- `set-password` requires a freshly verified OTP or a matching session (previously anyone could reset any account's password),
- passwords are hashed with PBKDF2-SHA256 (previously stored in plain text), and legacy rows are rehashed on login,
- OTPs use `secrets`, are compared in constant time and lock after 5 failed attempts,
- hard-coded cloud URLs were removed, and CORS was narrowed to localhost plus `FRONTEND_URL`.

## Secrets

Never commit `.env` files. Use `.env.example` as the template. If you find a real secret anywhere in this repository's history, report it privately as described above.
