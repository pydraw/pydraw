from pydraw.errors import *
from pydraw.serial import serializable
from pydraw.util import verify_keywords
from typing import Tuple, overload as _overload
import math


@serializable
class Location:
    """A two-dimensional coordinate.

    Locations can be constructed from two numbers, a ``Location``, a two-value
    tuple, or partial coordinate keywords such as ``Location(x=10)`` and
    ``Location(y=20)``. An omitted keyword coordinate defaults to zero.
    """

    __slots__ = ('_x', '_y', '_before_change')

    @classmethod
    def _raw(cls, x, y):
        """
        Fast internal constructor: build a Location from two numbers without any
        argument parsing. For hot paths (e.g. per-vertex construction in
        Renderable._update_coords) where the inputs are already known to be
        numbers. Not part of the public API.
        """
        location = cls.__new__(cls)
        location._before_change = None
        location._x = x
        location._y = y
        return location

    @_overload
    def __init__(self, x: float, y: float) -> None: ...

    @_overload
    def __init__(self, location: 'Location') -> None: ...

    @_overload
    def __init__(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def __init__(self, *, x: float) -> None: ...

    @_overload
    def __init__(self, *, y: float) -> None: ...

    @_overload
    def __init__(self, *, x: float, y: float) -> None: ...

    def __init__(self, *args, **kwargs):
        self._before_change = None
        # Fast path: Location(x, y) with two numbers is by far the most common
        # (and hottest) construction, so handle it before the general parsing.
        if len(args) == 2 and not kwargs:
            x, y = args
            if (type(x) is float or type(x) is int) and \
                    (type(y) is float or type(y) is int):
                self._x = x
                self._y = y
                return

        location = (0, 0)

        if len(args) > 0:
            if len(args) == 1 and type(args[0]) is tuple:
                if len(args[0]) != 2 or not all(type(value) in (int, float) for value in args[0]):
                    raise InvalidArgumentError(
                        'Location(): expected a tuple/Location or two numbers (x, y).'
                    )
                location = (args[0][0], args[0][1])
            elif len(args) == 1 and type(args[0]) is Location:
                location = (args[0][0], args[0][1])
            elif len(args) == 2 and all(type(arg) is float or type(arg) is int for arg in args):
                location = (args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Location(): expected a tuple/Location or two numbers (x, y).'
                )
        elif len(kwargs) == 0:
            raise InvalidArgumentError(
                'Location(): expected a tuple/Location or two numbers (x, y).'
            )

        verify_keywords(kwargs, ('x', 'y'), 'Location()', case_sensitive=False)
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Location(): expected a tuple/Location or two numbers (x, y).'
                )

            name = name.lower()
            if name == 'x':
                location = (value, location[1])
            elif name == 'y':
                location = (location[0], value)

        self._x = location[0]
        self._y = location[1]

    @_overload
    def move(self, dx: float, dy: float) -> 'Location': ...

    @_overload
    def move(self, location: 'Location') -> 'Location': ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> 'Location': ...

    @_overload
    def move(self, *, dx: float) -> 'Location': ...

    @_overload
    def move(self, *, dy: float) -> 'Location': ...

    @_overload
    def move(self, *, dx: float, dy: float) -> 'Location': ...

    def move(self, *args, **kwargs) -> 'Location':
        """
        Moves the location by a specified difference.

        Can take two numbers (dx, dy), a tuple, a Location, or at least one
        coordinate keyword (dx and/or dy).

        :param dx: the dx to move by
        :param dy: the dy to move by
        :return: the location (after change)
        """

        if self._before_change is not None:
            self._before_change()

        # Hot paths: avoid tuple construction, keyword verification, and the
        # general parser for the overwhelmingly common complete-coordinate
        # forms used by animation loops.
        if not kwargs:
            if len(args) == 2:
                dx, dy = args
                if ((type(dx) is float or type(dx) is int)
                        and (type(dy) is float or type(dy) is int)):
                    self._x += dx
                    self._y += dy
                    return self
            elif len(args) == 1:
                value = args[0]
                if type(value) is Location:
                    self._x += value._x
                    self._y += value._y
                    return self
                if (type(value) is tuple and len(value) == 2
                        and (type(value[0]) is float or type(value[0]) is int)
                        and (type(value[1]) is float or type(value[1]) is int)):
                    self._x += value[0]
                    self._y += value[1]
                    return self

        # Reuse constructor validation for mixed arguments and malformed
        # tuples before either coordinate can change.
        diff = Location(*args) if args or not kwargs else (0, 0)

        verify_keywords(kwargs, ('dx', 'dy'), 'Location#move()', case_sensitive=False)
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Location#move(): expected a tuple/Location or two numbers (dx, dy).'
                )

            name = name.lower()
            if name == 'dx':
                diff = (value, diff[1])
            elif name == 'dy':
                diff = (diff[0], value)

        self._x += diff[0]
        self._y += diff[1]

        return self

    @_overload
    def moveto(self, x: float, y: float) -> 'Location': ...

    @_overload
    def moveto(self, location: 'Location') -> 'Location': ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> 'Location': ...

    @_overload
    def moveto(self, *, x: float) -> 'Location': ...

    @_overload
    def moveto(self, *, y: float) -> 'Location': ...

    @_overload
    def moveto(self, *, x: float, y: float) -> 'Location': ...

    def moveto(self, *args, **kwargs) -> 'Location':
        """
        Moves the location to a new location!

        Can take two coordinates (x, y), a tuple, a Location, or at least one
        coordinate keyword (x and/or y).

        :param x: the x to move to
        :param y: the y to move to
        :return: the location (after change)
        """

        if self._before_change is not None:
            self._before_change()

        # See move(): complete positional forms dominate sprite placement and
        # can update the two slots directly without allocating an intermediate
        # tuple or running keyword validation.
        if not kwargs:
            if len(args) == 2:
                x, y = args
                if ((type(x) is float or type(x) is int)
                        and (type(y) is float or type(y) is int)):
                    self._x = x
                    self._y = y
                    return self
            elif len(args) == 1:
                value = args[0]
                if type(value) is Location:
                    self._x = value._x
                    self._y = value._y
                    return self
                if (type(value) is tuple and len(value) == 2
                        and (type(value[0]) is float or type(value[0]) is int)
                        and (type(value[1]) is float or type(value[1]) is int)):
                    self._x = value[0]
                    self._y = value[1]
                    return self

        # Reuse constructor validation for mixed arguments and malformed
        # tuples before either coordinate can change.
        location = Location(*args) if args or not kwargs else (self._x, self._y)

        verify_keywords(kwargs, ('x', 'y'), 'Location#moveto()', case_sensitive=False)
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Location#moveto(): expected a tuple/Location or two numbers (x, y).'
                )

            name = name.lower()
            if name == 'x':
                location = (value, location[1])
            elif name == 'y':
                location = (location[0], value)

        self._x = location[0]
        self._y = location[1]

        return self

    def x(self, new_x: float = None) -> float:
        """Get or set the horizontal coordinate."""
        if new_x is not None:
            if type(new_x) not in (int, float):
                raise InvalidArgumentError(f'Location.x(): expected a number, received {new_x!r}.')
            if self._before_change is not None:
                self._before_change()
            self._x = new_x

        return self._x

    def y(self, new_y: float = None) -> float:
        """Get or set the vertical coordinate."""
        if new_y is not None:
            if type(new_y) not in (int, float):
                raise InvalidArgumentError(f'Location.y(): expected a number, received {new_y!r}.')
            if self._before_change is not None:
                self._before_change()
            self._y = new_y

        return self._y

    def distance(self, location) -> float:
        """Return the straight-line distance to a point.

        :param location: a numeric ``(x, y)`` tuple or an object with
            ``x()`` and ``y()`` methods, such as a Location
        """
        if isinstance(location, tuple) and len(location) == 2 and all(
                type(value) in (int, float) for value in location):
            x, y = location
        elif callable(getattr(location, 'x', None)) and callable(getattr(location, 'y', None)):
            x, y = location.x(), location.y()
        else:
            raise InvalidArgumentError('Location.distance(): expected a Location or a numeric (x, y) tuple.')
        return math.sqrt((x - self.x()) ** 2 + (y - self.y()) ** 2)

    def clone(self):
        """
        Clone the Location

        :return: a new Location with the same x and y as this one.
        """

        return Location._raw(self._x, self._y)

    def __serialize__(self):
        return [self._x, self._y]

    @classmethod
    def __deserialize__(cls, data):
        # Checked rather than trusted. This is handed whatever arrived under a
        # Location tag, and a string would index just as happily as a pair --
        # 'no' would quietly become Location('n', 'o') instead of being refused.
        if not isinstance(data, (list, tuple)) or len(data) != 2:
            raise ValueError(f'a Location is a pair of numbers; received {data!r}')
        x, y = data
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            raise ValueError(f'a Location is a pair of numbers; received {data!r}')
        return cls._raw(x, y)

    def __str__(self):
        return f'(X: {self._x}, Y: {self._y})'

    def __repr__(self):
        return self.__str__()

    def __iter__(self):
        """
        Allows the location to be accessed as a tuple
        """
        yield self._x
        yield self._y

    def __getitem__(self, item):
        """
        Allows the location to be accessed as a tuple
        """

        if item == 0:
            return self._x
        elif item == 1:
            return self._y
        else:
            raise IndexError(f'Accessed index beyond x and y, index: {item}.')

    def __len__(self):
        return 2  # Always 2!

    def __eq__(self, other):
        if type(other) is not Location and type(other) is not tuple:
            return False

        if len(other) != 2:
            return False

        return self.x() == other[0] and self.y() == other[1]

    def __hash__(self):
        return hash((self._x, self._y))
