from rest_framework.exceptions import APIException


class Conflict(APIException):
    """409: the request is well formed but clashes with the current stored state.

    Raise it with a dict, for example Conflict({"location": ["B2 is already occupied."]}),
    and the dict becomes the response body.
    """

    status_code = 409
    default_detail = "The request conflicts with the current state."
    default_code = "conflict"
