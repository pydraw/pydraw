"""Client views of the world and the merged fields of each player."""

from typing import TYPE_CHECKING

from pydraw.errors import PydrawError

from .state import _TrackedDict, _readonly

if TYPE_CHECKING:
    from .client import Network


class _EntityKeyError(KeyError):
    """A KeyError whose message renders cleanly without extra repr quotes."""

    def __str__(self):
        return str(self.args[0])


class _State(dict):
    """The client's read-only view of neutral world state."""

    _REFUSAL = ("net.state is read-only -- the server owns the world. "
                "Ask it to change something with net.call('some_action', ...).")

    def __setitem__(self, key, value):
        raise PydrawError(self._REFUSAL)

    def __delitem__(self, key):
        raise PydrawError(self._REFUSAL)

    def update(self, *args, **kwargs):
        raise PydrawError(self._REFUSAL)

    def setdefault(self, key, default=None):
        raise PydrawError(self._REFUSAL)

    def pop(self, *args):
        raise PydrawError(self._REFUSAL)

    def popitem(self):
        raise PydrawError(self._REFUSAL)

    def clear(self):
        raise PydrawError(self._REFUSAL)

    def __ior__(self, other):
        raise PydrawError(self._REFUSAL)

    def _assign(self, key, value):
        # Freeze nested values too.
        dict.__setitem__(self, key, _readonly(value, self._REFUSAL))

    def _remove(self, key):
        dict.pop(self, key, None)


class _Entity:
    """A read-only merged view of one player's state."""

    _REFUSAL = "this player's state is read-only -- only its owner can move it."

    def __init__(self, net: 'Network', pid: int):
        self._net = net
        self._pid = pid

    def _sources(self):
        """Return player sources in precedence order."""
        return (self._net._server.get(self._pid) or {},
                self._net._interpolation.blend.get(self._pid) or {},
                self._net._owner.get(self._pid) or {})

    def _merged(self) -> dict:
        """Every field at once, for the reads that want the whole player."""
        server, blend, owner = self._sources()
        merged = {**owner, **server}
        for field, value in blend.items():
            if field not in server:
                merged[field] = value
        return merged

    def __getitem__(self, key):
        for source in self._sources():
            if key in source:
                return source[key]
        is_mine = isinstance(self, _Mine) or (
            self._pid is not None and self._pid == getattr(self._net, 'id', None)
        )
        fields = sorted(map(str, self._merged()))
        if is_mine:
            if fields:
                msg = (
                    f"net.mine has no field {key!r}. Available fields: {', '.join(fields)}. "
                    f"Set net.mine[{key!r}] = ... first (or initialize it in Room.join()), "
                    f"or use net.mine.get({key!r}, default)."
                )
            else:
                msg = (
                    f"net.mine has no field {key!r} (no fields have been set yet). "
                    f"Set net.mine[{key!r}] = ... first (or initialize it in Room.join()), "
                    f"or use net.mine.get({key!r}, default)."
                )
        else:
            if fields:
                msg = (
                    f"Player {self._pid} has no field {key!r} yet. "
                    f"Available fields: {', '.join(fields)}. "
                    f"Make sure every client sets net.mine[{key!r}] "
                    f"(or Room.join() initializes it), or use .get({key!r}, default)."
                )
            else:
                msg = (
                    f"Player {self._pid} has no field {key!r} "
                    f"(this player has not published any fields yet). "
                    f"Use .get({key!r}, default) or check {key!r} in player first."
                )
        raise _EntityKeyError(msg)

    def get(self, key, default=None):
        for source in self._sources():
            if key in source:
                return source[key]
        return default

    def __contains__(self, key):
        return any(key in source for source in self._sources())

    def __iter__(self):
        return iter(self._merged())

    def keys(self):
        return self._merged().keys()

    def values(self):
        return self._merged().values()

    def items(self):
        return self._merged().items()

    def __len__(self):
        return len(self._merged())

    def __setitem__(self, key, value):
        raise PydrawError(self._REFUSAL)

    def __delitem__(self, key):
        raise PydrawError(self._REFUSAL)

    def __repr__(self):
        return f'<entity {self._pid} {self._merged()}>'


class _Mine(_Entity):
    """Your own entity: owned fields are writable, server-managed fields are not."""

    def _owned(self):
        return self._net._owner.setdefault(self._pid, {})

    def _server_managed(self, key):
        if key in self._net._server.get(self._pid, {}):
            raise PydrawError(
                f"net.mine[{key!r}] is managed by the server -- you can't change it."
            )

    def __setitem__(self, key, value):
        self._server_managed(key)
        # Applied locally at once (no lag); _pump sends the slice this frame.
        owned = self._owned()
        owned[key] = value
        # Fallback for test doubles without tracked state.
        if not isinstance(owned, _TrackedDict):
            self._net._mine_dirty = True

    def __delitem__(self, key):
        self._server_managed(key)
        owned = self._owned()
        del owned[key]
        if not isinstance(owned, _TrackedDict):
            self._net._mine_dirty = True

    def update(self, *args, **kwargs):
        incoming = dict(*args, **kwargs)
        for key in incoming:
            self._server_managed(key)       # refuse before making a partial update
        self._owned().update(incoming)

    def setdefault(self, key, default=None):
        if key in self:
            return self[key]
        self[key] = default
        return self[key]

    def pop(self, key, *default):
        if len(default) > 1:
            raise TypeError(f'pop expected at most 2 arguments, got {len(default) + 1}')
        self._server_managed(key)
        owned = self._owned()
        if key not in owned:
            if default:
                return default[0]
            raise KeyError(key)
        value = owned[key]
        del self[key]
        return value

    def popitem(self):
        owned = self._owned()
        if not owned:
            if self._net._server.get(self._pid):
                raise PydrawError(
                    "net.mine only has server-managed fields, which you can't remove."
                )
            raise KeyError('popitem(): dictionary is empty')
        key = next(reversed(tuple(owned)))
        return key, self.pop(key)

    def clear(self):
        owned = self._owned()
        if isinstance(owned, _TrackedDict):
            owned.clear()
        else:
            owned.clear()
            self._net._mine_dirty = True

    def __ior__(self, other):
        self.update(other)
        return self
