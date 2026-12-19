# MediaForge mock client

A deliberately separate client that talks to MediaForge only through the public `/api/v1` HTTP contract.
It never imports server code (enforced by `tests/unit/test_architecture_rules.py`). It proves that the
engine is not coupled to the Studio UI (BR §11) and is the template for the future mobile client.

```bash
PYTHONPATH=clients/mock_client/src python -m mediaforge_mock_client --base-url http://127.0.0.1:8000 --token "$MF_TOKEN"
```
