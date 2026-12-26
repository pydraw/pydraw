"""Platform-neutral retained rendering data."""

from collections import OrderedDict
from typing import Callable, NamedTuple, Tuple


class PolylineNode(NamedTuple):
    id: int
    points: Tuple[Tuple[float, float], ...]
    color: Tuple[int, int, int]
    width: float
    dash: object
    visible: bool
    cap: str
    top: bool


class PolygonNode(NamedTuple):
    id: int
    points: Tuple[Tuple[float, float], ...]
    fill: object
    outline: object
    width: float
    visible: bool


class EllipseNode(NamedTuple):
    id: int
    center: Tuple[float, float]
    radius_x: float
    radius_y: float
    rotation: float
    points: Tuple[Tuple[float, float], ...]
    render_as_polygon: bool
    fill: object
    outline: object
    width: float
    visible: bool


class TextNode(NamedTuple):
    id: int
    position: Tuple[float, float]
    text: str
    color: Tuple[int, int, int]
    font: str
    size: int
    align: str
    bold: bool
    italic: bool
    underline: bool
    strikethrough: bool
    rotation: float
    visible: bool


class ImageNode(NamedTuple):
    id: int
    source: str
    position: Tuple[float, float]
    width: float
    height: float
    rotation: float
    tint: object
    tint_alpha: int
    border: object
    smooth: bool
    flip_x: bool
    flip_y: bool
    frame: int
    visible: bool


class RenderBatch(NamedTuple):
    upserts: tuple
    removals: tuple
    fronts: tuple
    backs: tuple
    translations: tuple = ()

    def empty(self):
        return not any(self)


class RenderQueue:

    def __init__(self):
        self._next_id = 1
        self._sources = {}
        self._stack = OrderedDict()
        self._dirty = OrderedDict()
        self._removals = OrderedDict()
        self._fronts = OrderedDict()
        self._backs = OrderedDict()
        self._translations = []

    def allocate(self) -> int:
        render_id = self._next_id
        self._next_id += 1
        return render_id

    def register(self, source: Callable, render_id: int = None) -> int:
        if render_id is None:
            render_id = self.allocate()
        elif render_id >= self._next_id:
            self._next_id = render_id + 1

        self._sources[render_id] = source
        self._removals.pop(render_id, None)
        self._dirty[render_id] = None
        return render_id

    def invalidate(self, render_id: int) -> None:
        if render_id in self._sources:
            self._dirty[render_id] = None

    def remove(self, render_id: int) -> None:
        self._sources.pop(render_id, None)
        self._dirty.pop(render_id, None)
        self._fronts.pop(render_id, None)
        self._backs.pop(render_id, None)
        self._removals[render_id] = None

    def front(self, render_id: int) -> None:
        if render_id in self._sources:
            self._backs.pop(render_id, None)
            self._fronts[render_id] = None
            self._fronts.move_to_end(render_id)

    def back(self, render_id: int) -> None:
        if render_id in self._sources:
            self._fronts.pop(render_id, None)
            self._backs[render_id] = None
            self._backs.move_to_end(render_id)

    def _apply_stacking(self, stack):
        # Match the order of operations in present(), including the creation
        # order of new items and remove/add pairs cancelled within this frame.
        for key in self._removals:
            stack.pop(key, None)
        if len(stack) < len(self._sources):
            for key in self._dirty:
                stack.setdefault(key, None)
        for key in self._backs:
            stack.move_to_end(key, last=False)
        for key in self._fronts:
            stack.move_to_end(key)

    def _preview_stack(self):
        # Preview pending changes without committing them before take().
        stack = self._stack
        if self._fronts or self._backs or self._removals or len(stack) != len(self._sources):
            stack = stack.copy()
            self._apply_stacking(stack)
        return stack

    def front_group(self, render_ids) -> None:
        """Raise the bottommost member first so each member keeps its relative position."""
        members = set(render_ids)
        for render_id in self._preview_stack():
            if render_id in members:
                self.front(render_id)

    def back_group(self, render_ids) -> None:
        """Lower the topmost member first so each member keeps its relative position."""
        members = set(render_ids)
        for render_id in reversed(self._preview_stack()):
            if render_id in members:
                self.back(render_id)

    def translate_group(self, owner, render_ids, dx: float, dy: float) -> None:
        """Queue a relative move for already presented render nodes."""
        self._translations.append((owner, tuple(render_ids), dx, dy))

    def retry(self, batch: RenderBatch) -> None:
        """Rebuild a partially presented frame from current object state."""
        for render_id in batch.removals:
            if render_id not in self._sources:
                self.remove(render_id)
        for node in batch.upserts:
            self.invalidate(node.id)
        # A move might already have succeeded. Redraw at the absolute position
        # so retrying the frame cannot move the same objects twice.
        for _, ids, _, _ in batch.translations:
            for render_id in ids:
                self.invalidate(render_id)
        for render_id in batch.backs:
            self.back(render_id)
        for render_id in batch.fronts:
            self.front(render_id)

    def take(self) -> RenderBatch:
        upserts = []
        for render_id in self._dirty:
            source = self._sources.get(render_id)
            if source is None:
                continue
            node = source()
            if node.id != render_id:
                raise ValueError('render source returned the wrong ID')
            upserts.append(node)

        translations = []
        for owner, ids, dx, dy in self._translations:
            active = tuple(render_id for render_id in ids
                           if render_id in self._sources and render_id not in self._dirty)
            if active:
                translations.append((owner, active, dx, dy))

        batch = RenderBatch(
            tuple(upserts),
            tuple(self._removals),
            tuple(self._fronts),
            tuple(self._backs),
            tuple(translations),
        )
        self._apply_stacking(self._stack)
        self._dirty.clear()
        self._removals.clear()
        self._fronts.clear()
        self._backs.clear()
        self._translations.clear()
        return batch


__all__ = [
    'EllipseNode',
    'ImageNode',
    'PolygonNode',
    'PolylineNode',
    'RenderBatch',
    'RenderQueue',
    'TextNode',
]
