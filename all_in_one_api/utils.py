def escape_like(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters (\\, %, _) for literal matching."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
