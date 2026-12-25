from typing import Optional, Tuple, overload as _overload
from weakref import WeakSet

from pydraw import Object, Renderable, verify
from pydraw import Location, Color
from pydraw.objects import CustomPolygon, Text, Rectangle, RoundedRectangle, Oval, Triangle, Polygon, Image, Line
from pydraw.errors import *

import math


class CompoundObject(Object):
    """
    A compound group of objects that can be moved or modified together.
    """

    _PEN_SUPPORTED = False

    def __init__(self, *args: Object, **kwargs: Object):
        """
        Pass in the shapes/objects to be used to create the CompoundObject

        :param args: the shapes/objects to use
        :param kwargs: shapes/objects to use that along with identifiers
        """
        self._objects = {}

        for arg in args:
            if not isinstance(arg, Object):
                raise InvalidArgumentError(
                    f'CompoundObject(): expected Object values; received {type(arg)} ({arg!r}).'
                )

            self._objects[str(arg)] = arg

        for (name, arg) in kwargs.items():
            if not isinstance(arg, Object):
                raise InvalidArgumentError(
                    f'CompoundObject(): expected Object values; received {type(arg)} ({arg!r}).'
                )

            self._objects[name] = arg

        if len(self._objects) == 0:
            raise InvalidArgumentError('CompoundObject(): expected at least one Object.')

        self._location, self._end = self._calculate_bounds()

        self._bounds_dirty = False
        self._angle = 0
        self._parents = WeakSet()
        for child in self._objects.values():
            self._attach(child)

    def _attach(self, child):
        if child._parents is None:
            child._parents = WeakSet()
        child._parents.add(self)

    def _invalidate_bounds(self):
        if not self._bounds_dirty:
            self._bounds_dirty = True
            self._invalidate_compounds()

    def _ensure_bounds(self):
        if self._bounds_dirty:
            self.update()

    def location(self) -> Location:
        """Return the top-left corner of the group's bounding box."""
        self._ensure_bounds()
        return self._location

    def x(self, x: float = None) -> float:
        """
        Get the x coordinate of the compound system.

        :param x: a new x, if provided
        :return: a float
        """

        self._ensure_bounds()
        if x is not None:
            dx = x - self._location.x()
            self.move(dx=dx)

        return self._location.x()

    def y(self, y: float = None) -> float:
        """
        Get the y coordinate of the compound system.

        :param y: a new y, if provided
        :return: a float
        """

        self._ensure_bounds()
        if y is not None:
            dy = y - self._location.y()
            self.move(dy=dy)

        return self._location.y()

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs) -> None:
        """
        Move the compound shape by a certain distance (dx, dy)

        :return: None
        """

        if not kwargs and len(args) == 2 and all(type(value) in (int, float) for value in args):
            dx, dy = args
        else:
            delta = Location._raw(0, 0)
            delta.move(*args, **kwargs)
            dx, dy = delta._x, delta._y

        if dx == 0 and dy == 0:
            return

        self._ensure_bounds()
        leaves, compounds = self._transform_members()
        if all(self._batchable(obj) and obj._screen._backend.supports_group_translation()
               for obj in leaves):
            groups = {}
            for obj in leaves:
                groups.setdefault(obj._screen, []).append(obj._render_id)
                self._move_child_cached(obj, dx, dy)
            for screen, render_ids in groups.items():
                screen._translate_render_group(self, render_ids, dx, dy)
        else:
            for obj in leaves:
                obj.move(dx, dy)

        for group in compounds:
            group._shift_bounds(dx, dy)

    @_overload
    def moveto(self, x: float, y: float) -> None: ...

    @_overload
    def moveto(self, location: Location) -> None: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> None: ...

    def moveto(self, *args, **kwargs) -> None:
        """
        Move the compound shape to a new location (x, y)

        :return: None
        """

        self._ensure_bounds()
        current_x = self._location._x
        current_y = self._location._y

        if not kwargs and len(args) == 2 \
                and all(type(value) is int or type(value) is float for value in args):
            target_x, target_y = args
        else:
            target = Location._raw(current_x, current_y)
            target.moveto(*args, **kwargs)
            target_x, target_y = target._x, target._y

        dx = target_x - current_x
        dy = target_y - current_y
        if dx == 0 and dy == 0:
            return
        self.move(dx, dy)

    def width(self, width: float = None) -> float:
        """
        Return the compound object's bounding width.

        This is a getter only; setting the width is unsupported.

        :param width: unsupported legacy argument; omit it when reading width
        :return: a float
        """

        if width is not None:
            raise UnsupportedError('CompoundObject#width(): setting width is unsupported.')

        self._ensure_bounds()
        return self._end.x() - self._location.x()

    def height(self, height: float = None) -> float:
        """
        Return the compound object's bounding height.

        This is a getter only; setting the height is unsupported.

        :param height: unsupported legacy argument; omit it when reading height
        :return: a float
        """

        if height is not None:
            raise UnsupportedError('CompoundObject#height(): setting height is unsupported.')

        self._ensure_bounds()
        return self._end.y() - self._location.y()

    def rotate(self, angle_diff: float, pivot: Location = None) -> None:
        """
        Rotate the angle of the compound object by a difference, around a pivot point, in degrees

        :param angle_diff: the angle difference to rotate by
        :param pivot: the pivot point to rotate around
        :return: None
        """

        verify(angle_diff, (float, int), pivot, Location)

        if angle_diff == 0:
            return

        pivot = self.center(centroid=True) if pivot is None else pivot
        pivot_x, pivot_y = pivot._x, pivot._y

        # Convert the angle_diff to radians
        angle_diff_rad = math.radians(angle_diff)
        cosine = math.cos(angle_diff_rad)
        sine = math.sin(angle_diff_rad)

        leaves, compounds = self._transform_members()
        for obj in leaves:
            if self._rotation_batchable(obj):
                if isinstance(obj, CustomPolygon):
                    center_x, center_y = obj._rotation_center()
                else:
                    center_x = obj._location._x + obj._width / 2
                    center_y = obj._location._y + obj._height / 2
                dx = center_x - pivot_x
                dy = center_y - pivot_y
                obj._location._x += dx * cosine - dy * sine - dx
                obj._location._y += dx * sine + dy * cosine - dy
                obj.rotate(angle_diff)
                obj._sync_pen()
                continue

            # An object's location is its unrotated top-left anchor, but
            # Object#rotate() spins it around its center.  Revolving that anchor
            # and then spinning around the center applies two incompatible
            # transforms: differently sized children drift apart and the
            # compound no longer behaves as a rigid body.
            #
            # Revolve the same point that the child uses for its own rotation,
            # then translate the rotated child until that point reaches its
            # destination.  Calculating the translation after obj.rotate()
            # also accommodates child implementations whose reported center
            # changes slightly while rebuilding their rotated geometry.
            center = obj.center()
            dx = center.x() - pivot.x()
            dy = center.y() - pivot.y()

            new_center_x = (dx * cosine) - (dy * sine) + pivot.x()
            new_center_y = (dx * sine) + (dy * cosine) + pivot.y()

            obj.rotate(angle_diff)
            rotated_center = obj.center()
            obj.move(new_center_x - rotated_center.x(), new_center_y - rotated_center.y())

        for group in compounds:
            group._angle += angle_diff
            group.update()

    def rotation(self, angle: float = None) -> float:
        """
        Get the rotation of the compound object

        :param angle: a new rotation, if provided
        :return: a float
        """

        if angle is not None:
            self.rotate(angle - self._angle)

        return self._angle

    def center(self, centroid: bool = True) -> Location:
        """
        Calculate the center point of the CompoundObject.

        By default the group rotates around the average of its children's
        rotation centers. A line contributes its :meth:`midpoint
        <pydraw.objects.Line.center>` and a custom polygon contributes the
        average of its vertices. Empty subgroups are ignored.

        :param centroid: Pass ``False`` to use the midpoint of the group's
            axis-aligned bounding box.
        :return: The center as a new Location.
        """

        self._ensure_bounds()
        if not centroid or not self._has_geometry:
            return Location((self._location.x() + self._end.x()) / 2, (self._location.y() + self._end.y()) / 2)

        centers = [obj._rotation_center() if isinstance(obj, CustomPolygon) else obj.center()
                   for obj in self._objects.values()
                   if not isinstance(obj, CompoundObject) or obj._has_geometry]
        center_x = sum(center.x() for center in centers) / len(centers)
        center_y = sum(center.y() for center in centers) / len(centers)

        return Location(center_x, center_y)

    @_overload
    def contains(self, __x: float, __y: float) -> bool: ...

    @_overload
    def contains(self, __location: Location) -> bool: ...

    @_overload
    def contains(self, __xy: Tuple[float, float]) -> bool: ...

    def contains(self, *args) -> bool:
        """
        Check if the CompoundObject contains a certain Location

        :param args: the Location to check
        :return: True if the CompoundObject contains the Location, False otherwise
        """

        point = Location(*args)
        return any(obj.contains(point) for obj in self._leaf_objects()
                   if isinstance(obj, Renderable))

    def overlaps(self, other: 'Renderable') -> bool:
        """
        Returns if this compound object is overlapping with the passed object.

        :param other: another Renderable instance.
        :return: true if they are overlapping, false if not.
        """

        if not isinstance(other, Renderable):
            raise InvalidArgumentError(
                f'CompoundObject.overlaps(): expected a Renderable, received {type(other).__name__}.'
            )

        return any(obj.overlaps(other) for obj in self._leaf_objects()
                   if isinstance(obj, Renderable))

    def front(self) -> None:
        """
        Brings the compound object to the front of the Screen
        (Imagine moving forward on the Z axis)

        :return: None
        """

        for obj in self._objects.values():
            obj.front()

    def back(self) -> None:
        """Send the group behind other objects, preserving its current stacking order."""
        leaves, _ = self._transform_members()
        groups = {}
        for obj in leaves:
            if type(obj).back is Object.back:
                groups.setdefault(obj._screen, []).append(obj._render_id)
            else:
                obj.back()
        for screen, render_ids in groups.items():
            screen._render_queue.back_group(render_ids)

    def add(self, obj: Object, name=None) -> None:
        """
        Add another Object to the CompoundObject

        :param obj: the Object to add
        :param name: optional registry key; when omitted, ``str(obj)`` is used
        :return: None
        """

        if not isinstance(obj, Object):
            raise InvalidArgumentError(
                f'CompoundObject#add(): expected an Object; received {type(obj)} ({obj!r}).'
            )

        if name is None:
            name = str(obj)

        if isinstance(obj, CompoundObject) and self._has_ancestor(obj):
            raise InvalidArgumentError('CompoundObject#add(): groups cannot contain themselves.')

        self._attach(obj)
        previous = self._objects.get(name)
        self._objects[name] = obj
        self._membership_changed(previous)

    def remove(self, obj: Object = None, name=None) -> Optional[Object]:
        """Remove by name or object identity and return the removed child, if any.

        Removing the last child leaves a zero-sized group at its last position.
        """
        if name is None:
            name = next((key for key, child in self._objects.items() if child is obj), None)
        self._ensure_bounds()
        removed = self._objects.pop(name, None)
        if removed is not None:
            self._membership_changed(removed)
        return removed

    def _has_ancestor(self, group):
        return self is group or any(parent._has_ancestor(group) for parent in self._parents)

    def _membership_changed(self, previous=None):
        if previous is not None and all(obj is not previous for obj in self._objects.values()):
            previous._parents.discard(self)
        self.update()

    def object(self, name) -> Object:
        """
        Retrieve a specific object

        :param name: the registry key. Positional constructor objects and
            unnamed additions are keyed by ``str(obj)``; keyword constructor
            arguments and named additions use the supplied name.
        :return: the registered Object, or ``None`` when the key is absent
        """

        return self._objects.get(name)

    def objects(self) -> tuple:
        """
        Retrieve a tuple of all objects in the compound shape.

        :return: a tuple
        """

        return tuple(self._objects.values())

    def visible(self, visible: bool) -> None:
        """Set the visibility of every child in the compound."""
        if visible is None:
            raise InvalidArgumentError(
                'CompoundObject#visible(): supply True or False; query children individually.'
            )
        for obj in self._objects.values():
            obj.visible(visible)

    def color(self, color: Color):
        """Change the color of all the objects in the compound object."""

        for obj in self._objects.values():
            if not hasattr(obj, 'color'):
                continue

            obj.color(color)

    def update(self):
        """Recalculate the bounding box. Child edits refresh bounds automatically on the next read."""
        self._location, self._end = self._calculate_bounds()
        self._bounds_dirty = False
        self._invalidate_compounds()

    def _leaf_objects(self):
        for obj in self._objects.values():
            if isinstance(obj, CompoundObject):
                yield from obj._leaf_objects()
            else:
                yield obj

    @staticmethod
    def _batchable(obj) -> bool:
        return (
            type(obj) in (Renderable, CustomPolygon, Text, Rectangle, RoundedRectangle,
                          Oval, Triangle, Polygon, Image)
            and type(obj).move in (Renderable.move, CustomPolygon.move, Text.move)
            and hasattr(obj, '_render_id')
            and hasattr(obj, '_location')
            and (hasattr(obj, '_vertices') or isinstance(obj, Text))
        )

    @staticmethod
    def _rotation_batchable(obj) -> bool:
        return (
            type(obj) in (Renderable, CustomPolygon, Rectangle, RoundedRectangle,
                          Oval, Triangle, Polygon)
            and hasattr(obj, '_location')
            and hasattr(obj, '_width')
            and hasattr(obj, '_height')
        )

    @staticmethod
    def _move_child_cached(obj, dx, dy):
        obj._location._x += dx
        obj._location._y += dy
        if hasattr(obj, '_vertex_offset'):
            obj._vertex_offset[0] += dx
            obj._vertex_offset[1] += dy
        else:
            for vertex in getattr(obj, '_vertices', ()):
                vertex._x += dx
                vertex._y += dy
        obj._sync_pen()
        # The moving group shifts its own bounds in bulk. Other groups
        # sharing this child may have moved only part of their geometry.
        if len(obj._parents) > 1:
            obj._invalidate_compounds()

    def _transform_members(self):
        """Transform shared objects once and refresh nested bounds from the inside out."""
        leaves = {}
        compounds = {}
        self._collect_members(leaves, compounds)
        return leaves.values(), compounds.values()

    def _collect_members(self, leaves, compounds):
        for obj in self._objects.values():
            if isinstance(obj, CompoundObject):
                if id(obj) not in compounds:
                    obj._collect_members(leaves, compounds)
            else:
                leaves[id(obj)] = obj
        compounds[id(self)] = self

    def _shift_bounds(self, dx, dy):
        self._location._x += dx
        self._location._y += dy
        self._end._x += dx
        self._end._y += dy
        self._bounds_dirty = False
        self._invalidate_compounds()

    def _calculate_bounds(self) -> Tuple[Location, Location]:
        """Return the axis-aligned bounds of the children's live geometry."""

        bounds = []
        for obj in self._objects.values():
            if isinstance(obj, CompoundObject):
                obj._ensure_bounds()
                if not obj._has_geometry:
                    continue
            if isinstance(obj, (Renderable, Line)):
                vertices = obj.location() if isinstance(obj, Line) else obj.vertices()
                if vertices:
                    xs = [vertex.x() for vertex in vertices]
                    ys = [vertex.y() for vertex in vertices]
                    bounds.append((min(xs), min(ys), max(xs), max(ys)))
                    continue

            # CompoundObject and other dimensioned Object implementations do
            # not necessarily expose vertices. Their own location/dimensions
            # are the best available bounds.
            x = obj.x()
            y = obj.y()
            bounds.append((x, y, x + obj.width(), y + obj.height()))

        self._has_geometry = bool(bounds)
        if not bounds:
            anchor = getattr(self, '_location', Location(0, 0))
            return anchor, anchor.clone()

        return (
            Location(min(bound[0] for bound in bounds), min(bound[1] for bound in bounds)),
            Location(max(bound[2] for bound in bounds), max(bound[3] for bound in bounds)),
        )
