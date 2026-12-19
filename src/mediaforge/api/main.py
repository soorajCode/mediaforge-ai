"""ASGI entry point: ``uvicorn mediaforge.api.main:app``."""

from mediaforge.api.app import create_app

app = create_app()
