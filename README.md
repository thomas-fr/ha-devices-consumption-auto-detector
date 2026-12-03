# ha-watt-detective
Watt Detective: NILM for Home Assistant (signature detection from activation indicators + unknown appliance discovery)

## Structure

- `core/` : noyau Python `watt-detective-core`, indépendant de Home Assistant (numpy seul).
- `docs/` : état de l'art, architecture, plan d'implémentation.

## Développement du noyau

```bash
cd core
uv sync
uv run ruff check && uv run ruff format --check
uv run mypy
uv run pytest
```

Licence : Apache-2.0.
