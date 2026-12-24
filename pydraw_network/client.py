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
    CONNECTION_TIMEOUT, DEFAULT_PORT, HANDSHAKE_TIMEOUT, OWNER_PREFIX,
    RESYNC_COOLDOWN, SERVER_PREFIX, _Connection,
)
from .room import _as_room
from .server import _Server
from .state import _Changes, _readonly, _track

OWN_RATE = 60           # client updates per second


class Network:
    """A player's Screen-driven connection to a game."""

    def __init__(self, screen, host: str = 'localhost',
                 port: int = DEFAULT_PORT, room=None, rate: int = OWN_RATE,
                 precision: dict = None):
        verify(host, str, port, int)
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

        # A local Room hosts only when this process wins the port.
        room = _as_room(room) if room is not None else None
        self._expected = type(room).__name__ if room is not None else None

        if room is not None and host == 'localhost':
            server = _Server(room, port)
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
        screen.on_frame(self._pump)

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
        self._send({'t': 'call', 'action': action, 'data': data}, after_publish=True)

    def send(self, name: str, keep: bool = False, **data) -> None:
        """
        Send an event to every other player. ``keep=True`` replays it to late
        joiners until the Room clears its kept events.
        """
        verify(name, str, keep, bool)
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
        if conn is not None:
            conn.close()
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
            conn.send({'t': 'ready'})
            connected = conn.read_until(lambda m: m.get('t') == 'connected')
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

    def _pump(self) -> None:
        """Once per frame: send my latest slice, then apply what has arrived."""
        if self._conn is None:
            return

        # Send the latest complete owned slice at the configured rate.
        now = time.perf_counter()
        if ((not self._mine_published or self._mine_dirty)
                and (self._rate is None or now >= self._next_own)):
            slice_ = dict(self._owner[self.id])
            for key, places in self._precision.items():
                value = slice_.get(key)
                if isinstance(value, float):
                    slice_[key] = round(value, places)
            self._conn.send({'t': 'own', 'slice': slice_,
                             'generation': self._generation})
            self._mine_dirty = False
            self._mine_published = True
            if self._rate is not None:
                self._next_own = now + 1 / self._rate
            for message in self._pending_sends:
                self._conn.send(message)
            self._pending_sends.clear()

        try:
            arrived = self._conn.poll()
        except (zlib.error, ValueError, ConnectionError) as error:
            # A corrupt compressed stream cannot be recovered.
            print(f'net: the connection stopped making sense ({error}); '
                  f'disconnected', flush=True)
            self._disconnect()
            return

        if not self._conn.alive:
            self._disconnect()
            return

        smoothing = self._interpolation.enabled
        if smoothing:
            self._interpolation.begin_frame(arrived)
        for message in arrived:
            self._dispatch(message)
        if smoothing:
            self._interpolation.finish_frame()

        if self._resyncing:
            self._ask_to_resync()     # still nothing back -- ask again when due

        if time.perf_counter() - self._conn.last_received_at > CONNECTION_TIMEOUT:
            print('net: the server stopped responding; disconnected', flush=True)
            self._disconnect()

    def _disconnect(self) -> None:
        """Forget and close the current transport once."""
        conn, self._conn = self._conn, None
        if conn is not None:
            conn.close()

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
        elif kind == 'set':
            self._apply(message['key'], message['value'], frame_at, frame_number,
                        reset=bool(message.get('reset')))
        elif kind == 'del':
            self._remove(message['key'])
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
        state = message['state']
        if 'players' in message:
            self.players = list(message['players'])

        for key in list(self.state):
            if key not in state:
                self.state._remove(key)
        for pid in list(self._owner):
            if pid != self.id and f'{OWNER_PREFIX}{pid}' not in state:
                self._owner.pop(pid)
                self._interpolation.forget(pid)
        for pid in list(self._server):
            if f'{SERVER_PREFIX}{pid}' not in state:
                self._server.pop(pid)

        for key, value in state.items():
            self._apply(key, value, frame_at, frame_number)

        self._resyncing = False

    def _apply(self, key: str, value, frame_at=None, frame_number=None,
               reset: bool = False) -> None:
        if key.startswith(OWNER_PREFIX):
            pid = int(key[len(OWNER_PREFIX):])
            # Never overwrite the locally authored owner slice.
            if pid != self.id:
                if reset:
                    self.clear_smoothing(pid)
                value = _readonly(value, _Entity._REFUSAL)
                if self._interpolation.enabled:
                    self._interpolation.stage(pid, value, frame_at, frame_number)
                self._owner[pid] = value
        elif key.startswith(SERVER_PREFIX):
            self._server[int(key[len(SERVER_PREFIX):])] = \
                _readonly(value, _Entity._REFUSAL)
        else:
            self.state._assign(key, value)          # neutral world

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
        self._mine_dirty = False
        self._mine_published = True

    def _remove(self, key: str) -> None:
        if key.startswith(OWNER_PREFIX):
            self._interpolation.forget(int(key[len(OWNER_PREFIX):]))
            self._owner.pop(int(key[len(OWNER_PREFIX):]), None)
        elif key.startswith(SERVER_PREFIX):
            self._server.pop(int(key[len(SERVER_PREFIX):]), None)
        else:
            self.state._remove(key)

    def _handler(self, name: str, *args) -> None:
        handler = self._screen.registry.get(name)
        if handler is not None:
            handler(*args)
