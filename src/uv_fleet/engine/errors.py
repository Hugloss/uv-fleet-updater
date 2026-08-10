class OperationCancelledError(RuntimeError):
    """Raised when a repository capability is cancelled before a canonical result commits."""
