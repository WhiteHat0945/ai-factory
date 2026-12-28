"""Problems worth showing to the person, in plain words."""


class AIError(Exception):
    pass


class FileError(Exception):
    """A file that can't be used, and why. `status` is the HTTP answer that fits."""

    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


class RateLimited(AIError):
    """A company asked us to slow down. `wait` is how many seconds, if it said."""

    def __init__(self, message, wait=None):
        super().__init__(message)
        self.wait = wait
