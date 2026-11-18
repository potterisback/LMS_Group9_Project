"""Refusals defined by the use cases (exception flows).

The code is a message key in the language files, so the page shows the reason in the
reader's language (NFR-17). Pages only display the message; the rule lives in the service.
"""


class BusinessError(Exception):
    def __init__(self, code: str, **params):
        super().__init__(code)
        self.code = code
        self.params = params


class NotFound(BusinessError):
    pass


class AccessDenied(Exception):
    pass
