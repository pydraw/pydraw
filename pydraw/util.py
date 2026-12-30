from pydraw.errors import *


def verify_type(obj, required_type):
    """
    Verify that an object's exact type matches ``required_type``.

    ``None`` is rejected unless ``None`` (or ``type(None)``) is explicitly
    included in ``required_type``, e.g. ``(int, None)``.

    :param obj: the object to check
    :param required_type: the expected type or tuple of allowed types
    :return: True if the object matches ``required_type``, else False
    """

    if type(required_type) is tuple and len(required_type) > 0:
        for allowed_type in required_type:
            if allowed_type is None:
                if obj is None:
                    return True
            elif type(obj) is allowed_type:
                return True
        return False

    if required_type is None:
        return obj is None
    return type(obj) is required_type


def verify(*args):
    """
    Validate a list of values against expected types.

    :param args: a list of objects and types, ex: (some_number, float, some_location, Location)
    :return: None when every object meets its expected type.
    :raises InvalidArgumentError: if the arguments are not object/type pairs or
        an object does not meet its expected type.
    """
    if len(args) % 2 != 0:
        raise InvalidArgumentError(
            'verify(): arguments must be provided as object/type pairs.'
        )

    for i in range(0, len(args), 2):
        obj = args[i]
        expected_type = args[i+1]
        # print(f'Obj: {obj}, Expected Type: {expected_type}, Meets: {verify_type(obj, expected_type)}')

        if not verify_type(obj, expected_type):
            raise InvalidArgumentError(
                f'verify(): expected {expected_type}; received {type(obj)} ({obj!r}).'
            )


def verify_keywords(kwargs, allowed, method: str, case_sensitive: bool = True):
    """
    Reject keywords that are not recognized by a manually parsed API.

    :param kwargs: the keyword mapping passed to the method
    :param allowed: the supported keyword names
    :param method: the method name to include in an error
    :param case_sensitive: whether keyword-name matching is case-sensitive
    """

    allowed = set(allowed)
    for keyword in kwargs:
        comparison = keyword if case_sensitive else keyword.lower()
        if comparison not in allowed:
            raise InvalidArgumentError(f"{method}: unknown keyword '{keyword}'.")
