class ProcessingError(Exception):
    """A user-facing error while inspecting or processing media."""


class DependencyError(ProcessingError):
    """A required external media-processing program is unavailable."""


class InvalidMediaError(ProcessingError):
    """The input is not a supported video file."""


class UploadTooLargeError(ProcessingError):
    """The uploaded file exceeds the configured size limit."""
