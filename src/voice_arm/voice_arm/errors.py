class MotionError(Exception):
    """A request that is refused. The text is spoken to the user, so it must be plain English."""


class Stopped(Exception):
    """The user said stop."""
