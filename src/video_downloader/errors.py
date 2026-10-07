class VideoError(Exception):
    def __init__(self, message: str, details: str = ''):
        super().__init__(message)
        self.details = details
