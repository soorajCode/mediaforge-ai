from ulid import ULID


def new_id() -> str:
    """Return a new ULID string (26 chars, sortable by creation time)."""
    return str(ULID())
