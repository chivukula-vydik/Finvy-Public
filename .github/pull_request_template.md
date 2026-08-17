## What does this change?

<!-- One or two sentences. Link the issue: Closes #123 -->

## Type

- [ ] Bug fix
- [ ] Feature
- [ ] Docs
- [ ] Refactor / chore
- [ ] ML / model change

## How was it tested?

<!-- Commands you ran, screenshots for UI changes. -->

- [ ] `npm run lint && npm run build`
- [ ] Backend tests (`python -m pytest tests/test_auth_guard.py tests/test_sessions.py tests/test_settings.py tests/test_trading.py`)
- [ ] Manually in the app (Docker or local)

## Checklist

- [ ] New or changed routes that touch user data use `get_current_user` / `require_owner`
- [ ] No secrets, `.env` files, databases or datasets committed
- [ ] Docs, `.env.example` and README tables updated if behaviour or config changed
- [ ] No new TypeScript `any`
