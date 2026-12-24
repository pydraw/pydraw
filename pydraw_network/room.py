"""Room and Player APIs, including action and event registration."""

from pydraw.errors import InvalidArgumentError, PydrawError
from pydraw.util import verify

from .protocol import OWNER_PREFIX, SERVER_PREFIX
from .state import _Changes, _TrackedDict, _check_keys, _readonly

TICK_RATE = 30          # Room ticks per second
REPLICATION_RATE = 60   # replication frames per second
MESSAGE_LIMIT = 600     # incoming messages per player per second
BYTE_LIMIT = 4 << 20    # incoming compressed bytes per player per second
REPLAY_LIMIT = 2 << 20  # maximum encoded bytes of retained events per room
_EMPTY_SLICE = _readonly({}, 'player.slice is read-only -- the connected player owns it.')


def _world_key(key):
    if key.startswith((OWNER_PREFIX, SERVER_PREFIX)):
        raise InvalidArgumentError(
            f'Room.state key {key!r} uses a reserved player: or server: prefix.')

# Room methods unavailable to net.call().
RESERVED = {'start', 'stop', 'join', 'leave', 'tick', 'accept',
            'broadcast', 'state', 'players', 'player', 'clear_kept_events'}


def action(method):
    """Expose a Room method through ``net.call``."""
    if not callable(method):
        raise InvalidArgumentError(
            f'Room: @action must decorate a method; received {method!r}.'
        )
    method._pydraw_action = True
    return method


def event(name: str):
    """
    Register a Room method to review one ``net.send`` event.

    Return ``None`` to relay it, a dict to replace its data, or ``False`` to drop
    it.
    """
    verify(name, str)

    def mark(method):
        method._pydraw_event = name
        return method

    return mark


class Room:
    """
    Server authority for a game.

    Override lifecycle hooks and actions here. ``self.state`` and
    ``player.state`` are server-owned and read-only on clients.
    """

    #: Calls to tick() per second.
    tick_rate = TICK_RATE

    #: Replication frames per second.
    replication_rate = REPLICATION_RATE

    #: Incoming messages allowed per player per second.
    message_limit = MESSAGE_LIMIT

    #: Incoming compressed bytes allowed per player per second.
    byte_limit = BYTE_LIMIT

    #: Encoded bytes of event history available to late joiners.
    replay_limit = REPLAY_LIMIT

    def __init__(self):
        self._changes = _Changes()
        self._state = _TrackedDict(self._changes, None, validate=_world_key)
        self.players = []
        self._server = None

    @property
    def state(self) -> dict:
        """Writable neutral world state, exposed to clients as ``net.state``."""
        return self._state

    @state.setter
    def state(self, value: dict) -> None:
        # Preserve tracking and publish removed keys.
        if not isinstance(value, dict):
            raise InvalidArgumentError('Room.state must be a dictionary.')
        replacement = _TrackedDict(self._changes, None, validate=_world_key)
        replacement.update(value)
        self._changes.keys.update(self._state)
        self._state = replacement

    def __init_subclass__(cls, **kwargs):
        """Collect decorated actions and event reviewers."""
        super().__init_subclass__(**kwargs)

        actions = dict(getattr(cls, '_actions', {}))
        for name, attribute in vars(cls).items():
            # Overrides must opt in again.
            actions.pop(name, None)
            if not getattr(attribute, '_pydraw_action', False):
                continue
            if name in RESERVED or name.startswith('_'):
                raise InvalidArgumentError(
                    f'Room: {name!r} is reserved by pydraw.network and cannot be '
                    f'an @action.'
                )
            actions[name] = attribute
        cls._actions = actions

        reviewers = dict(getattr(cls, '_reviewers', {}))
        for attribute in vars(cls).values():
            name = getattr(attribute, '_pydraw_event', None)
            if name is None:
                continue
            if name in reviewers and reviewers[name].__name__ != attribute.__name__:
                raise InvalidArgumentError(
                    f'Room: {cls.__name__} has two @event({name!r}) reviewers -- '
                    f'{reviewers[name].__name__}() and {attribute.__name__}(). One '
                    f'event, one reviewer; call a shared method from both if they '
                    f'need the same logic.'
                )
            reviewers[name] = attribute
        cls._reviewers = reviewers

    #: event name -> the method reviewing it, filled in by __init_subclass__
    _reviewers = {}
    #: action name -> exposed method, filled in by __init_subclass__
    _actions = {}

    # override these
    def start(self) -> None:
        """Called once when the room opens. Seed self.state."""

    def stop(self) -> None:
        """Called after every Player leaves when the room closes."""

    def join(self, player) -> None:
        """Called on connect. Set player.state and optionally player.seed()."""

    def leave(self, player) -> None:
        """Called when a player disconnects. Prune any world data you keyed by id."""

    def tick(self, dt: float) -> None:
        """Advance the room by elapsed time ``dt`` at ``tick_rate``."""

    def accept(self, player, proposed: dict, current: dict) -> dict:
        """
        Return proposed to accept, current to reject, or a new dict to correct.
        In-place edits to proposed also correct the sending client.
        """
        return proposed

    # call these
    def player(self, player_id: int):
        """The Player for an id (or None)."""
        return self._server._players.get(player_id)

    def broadcast(self, name: str, **data) -> None:
        """Send a transient event to every connected player."""
        verify(name, str)
        _check_keys(data)
        self._server._sync()
        self._server._broadcast({'t': 'event', 'name': name, 'data': data})

    def clear_kept_events(self) -> int:
        """Discard kept events and return how many were removed."""
        replay = self._server._replay
        dropped = len(replay)
        replay.clear()
        self._server._replay_bytes = 0
        return dropped

    def _bind(self, server) -> None:
        self._server = server


class Player:
    """A connected player, as seen by the Room."""

    def __init__(self, player_id: int, conn, server):
        self.id = player_id
        self._changes = _Changes()
        self._state = _TrackedDict(self._changes, None, validate=self._server_key)
        self._conn = conn
        self._server = server
        self._joining = False

    def _server_key(self, key):
        if key in self.slice:
            raise InvalidArgumentError(
                f"player.state[{key!r}] belongs to the client. Use player.reset() to change it.")

    @property
    def state(self) -> dict:
        """This player's writable, server-managed fields."""
        return self._state

    @state.setter
    def state(self, value: dict) -> None:
        if not isinstance(value, dict):
            raise InvalidArgumentError('Player.state must be a dictionary.')
        replacement = _TrackedDict(self._changes, None, validate=self._server_key)
        replacement.update(value)
        self._changes.keys.update(self._state)
        self._state = replacement

    @property
    def slice(self) -> dict:
        """The player's last accepted, read-only owner slice."""
        return self._server._owner.get(self.id, _EMPTY_SLICE)

    def seed(self, **fields) -> None:
        """Publish the player's initial owner slice."""
        self._server._seed(self, fields)

    def reset(self, **fields) -> None:
        """Authoritatively reset fields in the player's owner slice."""
        self._server._reset_player(self, fields)

    def send(self, name: str, **data) -> None:
        """Send a transient event to this player if still connected."""
        verify(name, str)
        _check_keys(data)
        if self._conn is not None and self._conn.alive:
            self._server._sync()
            self._server._send_to(self._conn,
                                  {'t': 'event', 'name': name, 'data': data})

    def resync(self) -> None:
        """Send this player a full snapshot."""
        if self._conn is not None and self._conn.alive:
            self._server._resync(self._conn, forced=True)

    def __repr__(self):
        return f'Player({self.id})'


def _as_room(room) -> Room:
    """Accept either a Room subclass or an already-made instance."""
    if isinstance(room, Room):
        return room
    if isinstance(room, type) and issubclass(room, Room):
        return room()
    raise InvalidArgumentError(
        f'Network: room must be a Room subclass or instance; received {room!r}.'
    )
