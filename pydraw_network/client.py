"""Screen-driven client, local hosting and state publication."""

from collections.abc import Mapping
import errno
import time
import zlib

from pydraw.errors import InvalidArgumentError, PydrawError
from pydraw.util import verify

from .entities import _Entity, _Mine, _State
from .interpolation import SMOOTH_SNAPSHOTS, _Interpolation
from .protocol import (
    CONNECTION_TIMEOUT, DEFAULT_PORT, HANDSHAKE_TIMEOUT, RESYNC_COOLDOWN,
    _Connection, _ProtocolError, _check_game, _read_snapshot, _ready,
    _state_target, _version_error,
)
from .room import Room, _as_room
from .server import _Server
from .state import _Changes, _check_keys, _readonly, _track

OWN_RATE = 60           # client updates per second
_AUTO_ROOM = object()   # explicit room=None means connect only


class Network:
    """Connect a Screen to a multiplayer game.

    Network(screen) hosts on the first copy and joins on later copies.
    Network(screen, '192.168.1.20') joins a game on another computer.
    Network(screen, room=Arena) uses your own Room for the game rules.

    Only 'localhost' can start a host. Pass room=None to only connect.
    Set game to the same name on each client to distinguish games.
    """

    def __init__(self, screen, host: str = 'localhost',
                 port: int = DEFAULT_PORT, room=_AUTO_ROOM, rate: int = OWN_RATE,
                 precision: dict = None, *, game: str = None):
        verify(host, str, port, int)
        _check_game(game)
        self._game = game
        if rate is not None and (not isinstance(rate, (int, float)) or rate <= 0):
            raise InvalidArgumentError(
                f'Network: rate must be how many times a second to send your own '
                f'position, or None to send every frame; received {rate!r}.')
        if precision is not None and not isinstance(precision, Mapping):
            raise InvalidArgumentError(
                'Network: precision must map owned field names to non-negative '
                f'decimal places, or be None; received {precision!r}.'
            )
        precision = {} if precision is None else dict(precision)
        for field, places in precision.items():
            if (not isinstance(field, str)
                    or not isinstance(places, int)
                    or isinstance(places, bool)
                    or places < 0):
                raise InvalidArgumentError(
                    'Network: precision must map owned field names to '
                    'non-negative decimal places; '
                    f'received {field!r}: {places!r}.'
                )

        self._screen = screen
        self._conn = None
        self._host_server = None

        #: Neutral world state (asteroids, score). Read like a dict; read-only.
        self.state = _State()

        # Per-player slices, keyed by player id, for everyone including us.
        self._owner = {}        # id -> the slice that player owns and writes
        self._server = {}       # id -> that player's server-managed fields
        self._mine_dirty = False
        self._mine_published = False
        self._generation = 0
        self._pending_sends = []

        # How often your own position goes out, whatever the frame rate. See _pump.
        self._rate = rate
        self._next_own = 0.0
        # Quantize only the wire copy; local state stays exact.
        self._precision = precision
        self._interpolation = _Interpolation(rate or OWN_RATE)

        # A sequence gap triggers a full resync.
        self._seq = None
        self._resyncing = False
        self._asked_at = None

        #: Your id, plus every other player whose owner slice is published.
        self.players = []

        #: Your own player number, assigned by the server.
        self.id = None

        # An omitted room can join an existing custom server without knowing
        # its class. Only an explicit Room requests a class-name check.
        auto = room is _AUTO_ROOM
        room = None if auto or room is None else _as_room(room)
        self._expected = type(room).__name__ if room is not None else None

        if host == 'localhost' and (auto or room is not None):
            server = _Server(Room() if auto else room, port, game=game)
            try:
                server.start_background()
                self._host_server = server
            except OSError as error:
                if error.errno != errno.EADDRINUSE:
                    raise
                # Somebody beat us to the port: they host, we join.

        try:
            self._connect(host, port)
        except Exception:
            # Do not leak a hosted Room after a failed handshake.
            server, self._host_server = self._host_server, None
            if server is not None:
                server.stop()
            raise

        # Even an empty initial slice needs publishing unless join() seeded it.
        self._mine_dirty = not self._mine_published
        # Nested writes mark the owned slice dirty.
        self._mine_changes = _Changes(
            lambda: setattr(self, '_mine_dirty', True)
        )
        self._owner[self.id] = _track(
            self._owner.get(self.id, {}), self._mine_changes, None
        )
        #: Your writable slice merged with read-only server-managed fields.
        self.mine = _Mine(self, self.id)

        # Pumped once per frame from inside screen.update(); see Screen.on_frame.
        try:
            screen.on_frame(self._pump)
            on_close = getattr(screen, 'on_close', None)
            if on_close is not None:
                on_close(self.close)
        except Exception:
            self.close()
            raise

    # -- what a game calls --------------------------------------------------

    def others(self):
        """Iterate over published ``(id, entity)`` pairs for other players."""
        for pid in self.players:
            if pid != self.id and pid in self._owner:
                yield pid, _Entity(self, pid)

    def call(self, action: str, **data) -> None:
        """
        Call an exposed Room action. Results arrive later through events or state;
        use ``net.mine`` for player-owned movement.
        """
        verify(action, str)
        _check_keys(data)
        # Actions depend on the caller's latest pose, even between rate ticks.
        if self._mine_published and self._mine_dirty and self.connected():
            self._publish(time.perf_counter())
        self._send({'t': 'call', 'action': action, 'data': data}, after_publish=True)

    def send(self, name: str, keep: bool = False, **data) -> None:
        """
        Send an event to every other player. ``keep=True`` replays it to late
        joiners while the event remains in the Room's replay history.
        """
        verify(name, str, keep, bool)
        _check_keys(data)
        self._send({'t': 'event', 'name': name, 'data': data, 'keep': keep},
                   after_publish=True)

    def smooth(self, *fields: str) -> None:
        """
        Interpolate numeric fields of other players between updates.

            net.smooth('x', 'y')

        Calls add fields; they do not replace earlier ones. Use ``smooth_angle``
        for headings, and do not smooth gameplay state such as health.
        """
        for field in fields:
            verify(field, str)
        self._interpolation.configure(self._remote_ids(), smooth=fields)

    def smooth_angle(self, *fields: str) -> None:
        """
        Interpolate degree fields along the shortest path.

            net.smooth_angle('a')

        Values are normalized to [0, 360). A field cannot use both smoothing
        modes.
        """
        for field in fields:
            verify(field, str)
        self._interpolation.configure(self._remote_ids(), angles=fields)

    def _remote_ids(self):
        return (pid for pid in self.players if pid != self.id)

    def clear_smoothing(self, player: int = None) -> None:
        """
        Reset interpolation after a remote player teleports.

            net.clear_smoothing(player_id)

        Omit ``player`` to reset every remote player.
        """
        if player is None:
            self._interpolation.clear(self._remote_ids())
            return
        verify(player, int)
        self._interpolation.rebase(player)

    def connected(self) -> bool:
        return self._conn is not None and self._conn.alive

    def close(self) -> None:
        """End this client and any Room it hosts. Safe to call more than once."""
        conn, self._conn = self._conn, None
        server, self._host_server = self._host_server, None
        remove_frame = getattr(self._screen, 'remove_frame_hook', None)
        if remove_frame is not None:
            remove_frame(self._pump)
        remove_close = getattr(self._screen, 'remove_close_hook', None)
        if remove_close is not None:
            remove_close(self.close)
        if conn is not None:
            conn.close()
        self._pending_sends.clear()
        if server is not None:
            server.stop()

    # -- internals ----------------------------------------------------------

    def _connect(self, host: str, port: int) -> None:
        try:
            conn = _Connection.connect(host, port)
        except OSError:
            raise PydrawError(
                f"Network: couldn't find a game at {host}:{port} -- "
                f"is the server running?"
            )

        try:
            # The server creates a Player only after `ready`.
            conn.timeout(HANDSHAKE_TIMEOUT)
            hello = conn.read_until(lambda m: m.get('t') == 'hello')

            error = _version_error(hello)
            if error:
                raise PydrawError(f'{error}.')
            game = hello.get('game')
            if game != self._game:
                raise PydrawError(
                    f'Network: game mismatch at {host}:{port}. The host uses '
                    f'game={game!r} and this client uses game={self._game!r}.')
            serving = hello.get('room')
            if self._expected is not None and serving is not None \
                    and serving != self._expected:
                raise PydrawError(
                    f'Network: {host}:{port} is running {serving}, but this game is '
                    f'{self._expected}. Two different games cannot share a port -- '
                    f'give one of them its own, or point this at the right address.'
                )

            self.id = hello['id']
            self.players = list(hello.get('players', []))
            self._seq = hello.get('n')
            replication_rate = hello.get('replication_rate')
            if (isinstance(replication_rate, (int, float))
                    and not isinstance(replication_rate, bool)
                    and replication_rate > 0):
                cadence = min(replication_rate, self._rate or OWN_RATE)
                self._interpolation.delay = SMOOTH_SNAPSHOTS / cadence

            # Commit the handshake and trigger join().
            conn.send(_ready())
            # Leave events queued for the first frame, when listen() has run.
            while True:
                message = conn.read_until(
                    lambda m: m.get('t') in ('snapshot', 'connected', 'rejected'))
                if message['t'] == 'rejected':
                    raise PydrawError(f"Network: could not join. {message['reason']}.")
                if message['t'] == 'connected':
                    connected = message
                    break
                self._dispatch(message)
            seeded = connected.get('slice')
            if seeded is not None:
                if not isinstance(seeded, dict):
                    raise ValueError('the initial owner slice is not a dict')
                generation = connected.get('generation', 0)
                if (not isinstance(generation, int) or isinstance(generation, bool)
                        or generation < 0):
                    raise ValueError('the owner generation is invalid')
                self._owner[self.id] = seeded
                self._generation = generation
                self._mine_published = True
            conn.nonblocking()
        except PydrawError:
            conn.close()
            raise
        except (OSError, ConnectionError, zlib.error, ValueError, KeyError) as error:
            conn.close()
            raise PydrawError(
                f'Network: {host}:{port} accepted a connection but did not '
                f'complete the hello ({error}).'
            ) from error

        self._conn = conn

    def _send(self, message: dict, after_publish: bool = False) -> None:
        if self._conn is None or not self._conn.alive:
            raise PydrawError('Network: not connected.')
        if after_publish and not self._mine_published:
            self._pending_sends.append(message)
            return
        self._conn.send(message)

    def _publish(self, now):
        """Send the current owner state before any queued actions and events."""
        slice_ = dict(self._owner[self.id])
        for key, places in self._precision.items():
            value = slice_.get(key)
            if isinstance(value, float):
                slice_[key] = round(value, places)
        self._conn.send({'t': 'own', 'slice': slice_,
                         'generation': self._generation})
        self._mine_changes.keys.clear()
        self._mine_dirty = False
        self._mine_published = True
        if self._rate is not None:
            self._next_own = now + 1 / self._rate
        for message in self._pending_sends:
            self._conn.send(message)
        self._pending_sends.clear()

    def _pump(self) -> None:
        """Once per frame: send my latest slice, then apply what has arrived."""
        if self._conn is None:
            return

        now = time.perf_counter()
        if self._mine_dirty and (self._rate is None or now >= self._next_own):
            self._publish(now)

        try:
            arrived = self._conn.poll()
        except (zlib.error, ValueError, OSError) as error:
            self._disconnect(f'connection error ({error})')
            return

        if not self._conn.alive:
            self._disconnect('connection closed')
            return

        smoothing = self._interpolation.enabled
        if smoothing:
            self._interpolation.begin_frame(arrived)
        for message in arrived:
            try:
                self._dispatch(message)
            except _ProtocolError as error:
                self._disconnect(f'invalid server update ({error})')
                return
            if self._conn is None:  # a game callback closed the connection
                return
        if smoothing:
            self._interpolation.finish_frame()

        if self._resyncing:
            self._ask_to_resync()     # still nothing back -- ask again when due

        if time.perf_counter() - self._conn.last_received_at > CONNECTION_TIMEOUT:
            self._disconnect('server stopped responding')

    def _disconnect(self, reason: str) -> None:
        """Notify the game once, after releasing the connection and frame hook."""
        self.close()
        if 'disconnected' in self._screen.registry:
            self._handler('disconnected', reason)
        else:
            print(f'net: {reason}. Disconnected.', flush=True)

    def _dispatch(self, message: dict) -> None:
        kind = message.get('t')
        frame_at = getattr(message, '_frame_time', None)
        frame_number = getattr(message, '_frame_number', None)

        # Apply the current message even when its sequence gap requests a resync.
        number = message.get('n')
        if number is not None:
            if self._seq is not None and number != self._seq + 1:
                self._ask_to_resync()
            self._seq = number

        if kind == 'ping':
            self._send({'t': 'pong'})
        elif kind == 'error':
            print(f"Network: {message['message']}", flush=True)
        elif kind in ('set', 'del'):
            scope, target = _state_target(message)
            if kind == 'del':
                self.state._remove(target)
            else:
                self._apply(scope, target, message['value'], frame_at, frame_number,
                            reset=message.get('reset', False))
        elif kind == 'snapshot':
            self._snapshot(message, frame_at, frame_number)
        elif kind == 'reset':
            self._reset_mine(message)
        elif kind == 'event':
            # Room events have no player id.
            self._handler('networkevent', message['name'], message['data'],
                          message.get('player'))
        elif kind == 'join':
            if message['id'] not in self.players:
                self.players.append(message['id'])
            self._handler('playerjoin', message['id'])
        elif kind == 'leave':
            pid = message['id']
            if pid in self.players:
                self.players.remove(pid)
            self._owner.pop(pid, None)
            self._server.pop(pid, None)
            self._interpolation.forget(pid)
            self._handler('playerquit', pid)

    def _ask_to_resync(self) -> None:
        """Request a rate-limited full snapshot until one arrives."""
        now = time.perf_counter()
        if self._conn is None:
            return
        if self._asked_at is not None and now < self._asked_at + RESYNC_COOLDOWN:
            return
        self._asked_at = now
        self._resyncing = True
        self._send({'t': 'resync'})

    def _snapshot(self, message: dict, frame_at=None, frame_number=None) -> None:
        """Replace replicated state, preserving the local owner slice."""
        world, owners, server, self.players = _read_snapshot(message)
        for key in self.state.keys() - world.keys():
            self.state._remove(key)
        for pid in self._owner.keys() - owners.keys():
            if pid != self.id:
                self._owner.pop(pid)
                self._interpolation.forget(pid)
        for pid in self._server.keys() - server.keys():
            self._server.pop(pid)

        for scope, values in (('world', world), ('owner', owners), ('server', server)):
            for target, value in values.items():
                self._apply(scope, target, value, frame_at, frame_number)
        self._resyncing = False

    def _apply(self, scope, target, value, frame_at=None, frame_number=None,
               reset: bool = False) -> None:
        if scope == 'world':
            self.state._assign(target, value)
        elif scope == 'server':
            self._server[target] = _readonly(value, _Entity._REFUSAL)
        elif target != self.id:
            # Only an authoritative reset may overwrite our local movement.
            if reset:
                self.clear_smoothing(target)
            value = _readonly(value, _Entity._REFUSAL)
            if self._interpolation.enabled:
                self._interpolation.stage(target, value, frame_at, frame_number)
            self._owner[target] = value

    def _reset_mine(self, message: dict) -> None:
        """Apply an authoritative owner-slice correction."""
        generation = message.get('generation')
        slice_ = message.get('slice')
        if (not isinstance(generation, int) or isinstance(generation, bool)
                or generation <= self._generation or not isinstance(slice_, dict)):
            return
        self._generation = generation
        self._owner[self.id] = _track(
            slice_, self._mine_changes, None
        )
        self._mine_changes.keys.clear()
        self._mine_dirty = False
        self._mine_published = message.get('published', True)

    def _handler(self, name: str, *args) -> None:
        handler = self._screen.registry.get(name)
        if handler is not None:
            handler(*args)
