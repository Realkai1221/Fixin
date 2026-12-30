"""Messages safe to return to an inspection client. Never interpolate upload content."""


class InvalidInput(ValueError):
    """The user can fix the file or column selection."""


class Unavailable(RuntimeError):
    """A local capability is missing or temporarily unavailable."""
