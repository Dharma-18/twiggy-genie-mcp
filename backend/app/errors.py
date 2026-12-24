class ServiceError(Exception):
    """A rule said no. REST turns it into JSON, MCP into a tool error.

    `code` is stable and meant for programs, `message` is for people.
    """

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
