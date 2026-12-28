"""Problems worth showing to the person, in plain words."""


class AIError(Exception):
    pass


class RateLimited(AIError):
    """A company asked us to slow down. `wait` is how many seconds, if it said."""

    def __init__(self, message, wait=None):
        super().__init__(message)
        self.wait = wait
