"""Host a Room, manage connections and replicate authoritative state."""

from collections import deque
from difflib import get_close_matches
import json
import select
import socket
import threading
import time
import traceback
import zlib

from pydraw.errors import InvalidArgumentError, PydrawError
from pydraw.serial import encode as _encode_values, is_serializable

from .protocol import (
    CONNECTION_TIMEOUT, DEFAULT_PORT, HANDSHAKE_TIMEOUT, HEARTBEAT_INTERVAL,
    OWNER_PREFIX, RESYNC_COOLDOWN, SERVER_PREFIX, _Connection, _check_game, _encode,
)
from .room import (
    BYTE_LIMIT, MESSAGE_LIMIT, REPLAY_LIMIT, REPLICATION_RATE, RESERVED, TICK_RATE,
    Player, Room, _as_room,
)
from .state import _Changes, _check_keys, _readonly, _track

MAX_CATCHUP = 0.25      # largest dt passed to Room.tick()
WINDOW = 32 << 10       # how far back zlib can refer; see _Server._body
VERIFY = 1.0            # seconds between full re-checks of the room's state, in
                        # case a change slipped past the tracking in _Tracked


def serve(room, port: int = DEFAULT_PORT, *, game: str = None) -> None:
    """Run a Room until interrupted."""
    server = _Server(_as_room(room), port, game=game)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nserver stopped')


class _Server:
    def __init__(self, room: Room, port: int, host: str = '', *, game: str = None):
        _check_game(game)
        self._game = game
        self._room = room
        self._port = port
        self._host = host

        self._listener = None
        self._conns = {}          # socket -> _Connection
        self._ids = {}            # socket -> player id
        self._players = {}        # player id -> Player
        self._next_id = 1

        self._owner = {}          # id -> latest accepted owner slice
        self._generations = {}    # id -> current authoritative owner generation
        # Canonical JSON shadows avoid deep copies and false ordering changes.
        self._world_shadow = {}   # world key -> JSON of the value last sent
        self._server_shadow = {}  # id -> JSON of the server slice last sent
        self._replay = deque()    # immutable event bodies in delivery order
        self._replay_bytes = 0
        self._replay_limit = _byte_limit(
            'replay_limit', getattr(room, 'replay_limit', REPLAY_LIMIT))
        self._reported = set()    # Room failures already printed, so we say each once
        self._running = False
        self._stop_requested = threading.Event()
        self._room_started = False
        self._room_stopped = False
        self._finished = False
        self._startup_error = None
        self._last_tick = 0.0
        self._next_tick = 0.0
        self._next_verify = 0.0
        tick_rate = _rate('tick_rate', getattr(room, 'tick_rate', TICK_RATE))
        replication_rate = _rate(
            'replication_rate', getattr(room, 'replication_rate', REPLICATION_RATE))
        self._message_limit = _rate(
            'message_limit', getattr(room, 'message_limit', MESSAGE_LIMIT))
        self._byte_limit = _byte_limit(
            'byte_limit', getattr(room, 'byte_limit', BYTE_LIMIT))
        self._tick_interval = 1 / tick_rate
        self._replication_interval = 1 / replication_rate
        self._replication_rate = replication_rate
        self._next_replication = 0.0

    # -- lifecycle ----------------------------------------------------------

    def listen(self) -> None:
        """Claim the port, raising ``EADDRINUSE`` if it is taken."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((self._host, self._port))
            listener.listen()
        except OSError:
            listener.close()      # losing the race is routine; don't leak on it
            raise
        self._listener = listener

    def start_background(self) -> None:
        # Bind synchronously so the caller can handle a port race.
        self.listen()

        ready = threading.Event()
        self._startup_error = None

        def run():
            try:
                self.serve_forever(ready)
            except BaseException as error:                       # noqa: BLE001
                self._startup_error = error
                ready.set()

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        if not ready.wait(timeout=5):
            self.stop(wait=0)
            raise PydrawError('Network: the hosted server failed to start.')
        if self._startup_error is not None:
            self._thread.join(timeout=1)
            raise PydrawError(
                f'Network: the hosted Room failed to start '
                f'({self._startup_error}).'
            ) from self._startup_error

    def stop(self, wait: float = 1.0) -> None:
        """Ask the serve thread to stop and release its sockets."""
        self._stop_requested.set()
        self._running = False
        thread = getattr(self, '_thread', None)
        if wait and thread is not None and thread is not threading.current_thread():
            thread.join(timeout=wait)

    def serve_forever(self, ready: 'threading.Event' = None) -> None:
        try:
            if self._listener is None:
                self.listen()

            self._room._bind(self)
            self._room_started = True
            self._room.start()
            # Treat start() state as the initial published state.
            self._world_shadow = {key: _canonical(value)
                                  for key, value in self._room.state.items()}
            self._room._changes.take()

            self._running = not self._stop_requested.is_set()
            started = time.perf_counter()
            self._last_tick = started
            self._next_tick = started + self._tick_interval
            self._next_verify = started + VERIFY
            self._next_replication = started + self._replication_interval
            if ready is not None:
                ready.set()

            while self._running and not self._stop_requested.is_set():
                now = time.perf_counter()
                timeout = max(0.0, min(self._next_tick,
                                       self._next_replication) - now)
                readable, _, _ = select.select(
                    [self._listener] + list(self._conns), [], [], timeout)

                for sock in readable:
                    if sock is self._listener:
                        self._accept()
                    elif sock in self._conns:
                        self._receive(sock)

                now = time.perf_counter()
                if now >= self._next_tick:
                    # Skip catch-up bursts after an overrun.
                    self._guarded('tick()', self._room.tick,
                                  min(now - self._last_tick, MAX_CATCHUP))
                    self._last_tick = now
                    self._next_tick = now + self._tick_interval

                self._sync()
                self._maintain_connections(now)
                self._flush_all()
        finally:
            self._finish()

    def _finish(self) -> None:
        """Run the server's final lifecycle exactly once, on its serve thread."""
        if self._finished:
            return
        self._finished = True
        self._running = False

        # Pending handshakes have no Player lifecycle.
        for sock in list(self._conns):
            self._drop(sock, announce=False)

        if self._room_started and not self._room_stopped:
            self._room_stopped = True
            self._guarded('stop()', self._room.stop)

        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.close()
            except OSError:
                pass

    # -- connections --------------------------------------------------------

    def _accept(self) -> None:
        sock, _ = self._listener.accept()
        conn = _Connection(sock)
        conn.nonblocking()      # a slow client must never stall the serve loop
        conn.established = False
        conn.handshake_deadline = time.perf_counter() + HANDSHAKE_TIMEOUT
        player_id = self._next_id
        self._next_id += 1

        self._conns[sock] = conn
        self._ids[sock] = player_id
        conn.player_id = player_id

        # Reserve the id; `ready` creates the Player.
        players = list(self._owner)
        players.append(player_id)
        self._send_to(conn, {'t': 'hello', 'id': player_id,
                             'players': players,
                             'room': type(self._room).__name__,
                             'game': self._game,
                             'replication_rate': self._replication_rate})
        conn.send_queued(sent_at=time.perf_counter())

    def _establish(self, sock) -> None:
        """Commit a completed hello and begin exactly one Player lifecycle."""
        conn = self._conns.get(sock)
        if conn is None or conn.established:
            return

        conn.established = True
        conn.handshake_deadline = None
        conn.next_ping_at = time.perf_counter() + HEARTBEAT_INTERVAL
        player_id = self._ids[sock]
        player = Player(player_id, conn, self)
        self._players[player_id] = player
        self._generations[player_id] = 0
        self._room.players.append(player)

        # join() completes before snapshots and announcements.
        player._joining = True
        try:
            self._room.join(player)
        except Exception:
            self._report('join()')
            self._send_to(conn, {'t': 'rejected', 'reason': 'Room.join() failed'})
            conn.send_queued(sent_at=time.perf_counter())
            self._drop(sock, announce=False)
            return
        finally:
            player._joining = False
        if player_id in self._owner:
            self._publish_player(player, snapshot_follows=True)
        self._resync(conn, forced=True)
        for body in self._replay:
            conn.queue_body(body)
        connected = {'t': 'connected'}
        if player_id in self._owner:
            connected.update(slice=dict(self._owner[player_id]),
                             generation=self._generations[player_id])
        self._send_to(conn, connected)

        # The client blocks until this handshake batch arrives.
        conn.send_queued(sent_at=time.perf_counter())

    def _receive(self, sock) -> None:
        conn = self._conns[sock]
        now = time.perf_counter()
        if now - conn.counted_at >= 1.0:
            conn.counted_at = now
            conn.messages = 0
            conn.bytes_received = 0
        remaining = max(0, self._byte_limit - conn.bytes_received)
        try:
            messages = conn.poll(max_bytes=remaining)
            conn.bytes_received += conn.last_received
        except OSError:
            messages = None
        except (zlib.error, ValueError) as error:
            # Compressed streams cannot recover from corruption.
            self._complain(f'player {self._ids.get(sock)} sent something we could '
                           f'not read ({error}); dropping them')
            messages = None

        if messages is None or not conn.alive:
            self._drop(sock)
            return

        if conn.byte_limit_exceeded:
            self._complain(
                f'player {self._ids.get(sock)} sent more than '
                f'{self._byte_limit} compressed bytes in a second, so they were '
                f'dropped -- a game that really needs that much incoming traffic '
                f'can raise Room.byte_limit')
            self._drop(sock)
            return

        if self._flooding(conn, len(messages)):
            self._complain(
                f'player {self._ids.get(sock)} sent more than '
                f'{self._message_limit} messages in a second, so they were '
                f'dropped -- a game that really needs that many can raise '
                f'Room.message_limit')
            self._drop(sock)
            return

        for message in messages:
            # Isolate malformed messages to their sender.
            if sock not in self._conns:
                break
            self._guarded(f"a {message.get('t')!r} message from player "
                          f'{self._ids.get(sock)}', self._handle, sock, message)

    def _flooding(self, conn, arrived: int) -> bool:
        """Return whether this player exceeded its message rate."""
        conn.messages += arrived
        return conn.messages > self._message_limit

    def _maintain_connections(self, now: float) -> None:
        """Expire unfinished hellos and peers that no longer read the stream."""
        for sock, conn in list(self._conns.items()):
            if not conn.established:
                if now >= conn.handshake_deadline:
                    self._complain(
                        f'connection {self._ids.get(sock)} did not finish its '
                        f'hello in {HANDSHAKE_TIMEOUT:g} seconds; dropping it')
                    self._drop(sock)
                continue

            if (conn.awaiting_pong_at is not None
                    and now - conn.awaiting_pong_at >= CONNECTION_TIMEOUT):
                self._complain(
                    f'player {self._ids.get(sock)} stopped reading network data; '
                    f'dropping them')
                self._drop(sock)
                continue

            if conn.awaiting_pong_at is None and now >= conn.next_ping_at:
                self._send_to(conn, {'t': 'ping'})
                conn.awaiting_pong_at = now

    def _drop(self, sock, announce: bool = True) -> None:
        """Remove one pending socket or active Player. Repeated calls do nothing."""
        player_id = self._ids.pop(sock, None)
        conn = self._conns.pop(sock, None)
        player = self._players.pop(player_id, None)
        was_published = player_id in self._owner
        self._owner.pop(player_id, None)
        self._generations.pop(player_id, None)
        self._server_shadow.pop(player_id, None)
        if player is not None and player in self._room.players:
            self._room.players.remove(player)
        if player is not None:
            player._conn = None
        if conn is not None:
            conn.close()
        else:
            try:
                sock.close()
            except OSError:
                pass

        if player is not None:
            self._guarded('leave()', self._room.leave, player)
            if announce and was_published:
                # leave() finishes before other clients hear playerquit.
                self._broadcast({'t': 'del', 'key': f'{OWNER_PREFIX}{player_id}'})
                self._broadcast({'t': 'del', 'key': f'{SERVER_PREFIX}{player_id}'})
                self._broadcast({'t': 'leave', 'id': player_id})

    # -- message handling ---------------------------------------------------

    def _handle(self, sock, message: dict) -> None:
        kind = message.get('t')
        conn = self._conns.get(sock)
        if conn is None:
            return
        if not conn.established:
            if kind == 'ready':
                self._establish(sock)
            else:
                self._complain(
                    f'connection {self._ids.get(sock)} sent {kind!r} before it '
                    f'finished its hello; dropping it')
                self._drop(sock)
            return

        if kind == 'pong':
            conn.awaiting_pong_at = None
            conn.next_ping_at = time.perf_counter() + HEARTBEAT_INTERVAL
            return

        player = self._players.get(self._ids.get(sock))
        if player is None:
            return

        if kind == 'own':
            self._handle_own(sock, player, message.get('slice'),
                             message.get('generation', 0))
        elif player.id not in self._owner:
            return
        elif kind == 'call':
            self._run_action(sock, player, message.get('action'),
                             message.get('data', {}))
        elif kind == 'event':
            self._relay_event(sock, player, message)
        elif kind == 'resync':
            self._resync(conn)

    def _resync(self, conn, forced: bool = False) -> None:
        """Send one player a rate-limited full snapshot."""
        now = time.perf_counter()
        if not forced and now < conn.resync_at:
            return
        conn.resync_at = now + RESYNC_COOLDOWN
        player_id = getattr(conn, 'player_id', None)
        players = list(self._owner)
        if player_id is not None and player_id not in players:
            players.append(player_id)
        self._send_to(conn, {'t': 'snapshot',
                             'state': self._compose(include=player_id),
                             'players': players})
        if player_id in self._owner:
            self._send_to(conn, {
                't': 'reset',
                'slice': self._owner[player_id],
                'generation': self._generations[player_id],
            })

    def _relay_event(self, sock, player: Player, message: dict) -> None:
        """Review and relay a client's event."""
        name, data = message['name'], message['data']
        reviewer = self._room._reviewers.get(name)

        if reviewer is not None:
            try:
                verdict = reviewer(self._room, player, data)
            except Exception:
                self._report(f'@event({name!r})')
                return
            if verdict is False:
                return
            if isinstance(verdict, dict):
                data = verdict
            elif verdict is not None:
                self._complain(f'@event({name!r}) must return a dict, False or None. Event dropped.')
                return
            _check_keys(data)
            self._sync()

        out = {'t': 'event', 'player': player.id, 'name': name, 'data': data}
        body = self._broadcast(out, skip=sock)
        if message.get('keep') and body is not None:
            self._replay.append(body)
            self._replay_bytes += len(body)
            while self._replay_bytes > self._replay_limit:
                self._replay_bytes -= len(self._replay.popleft())
                self._complain('Room.replay_limit reached. Oldest kept events are being discarded.')

    def _handle_own(self, sock, player: Player, proposed: dict,
                    generation: int = 0) -> None:
        current = self._owner.get(player.id)

        # Validate client-owned data before the Room sees it.
        if not isinstance(proposed, dict):
            self._complain(
                f'player {player.id} sent {type(proposed).__name__} where its own '
                f'slice should be, so that write was ignored')
            return
        if (not isinstance(generation, int) or isinstance(generation, bool)
                or generation != self._generations.get(player.id)):
            return

        if current is None:
            current = self._readonly_owner({})

        # Only custom reviewers need mutation tracking. They may edit a nested
        # value in place and return the very same proposal.
        try:
            self._check_ownership(player, proposed)
            accepted = proposed
            correction = False
            review = self._room.accept
            if getattr(review, '__func__', None) is not Room.accept:
                edits = _Changes()
                candidate = _track(proposed, edits, None)
                accepted = review(player, candidate, current)
                if not isinstance(accepted, dict):
                    raise InvalidArgumentError(
                        'Room.accept() must return proposed, current or a corrected dictionary.')
                # Assigning an unchanged coordinate in a clamp should not reset
                # the sender's generation or interrupt remote interpolation.
                correction = accepted is not candidate or (
                    bool(edits.keys) and _canonical(accepted) != _canonical(proposed))
                if correction and accepted is not current:
                    self._validate_owner_replacement(player, accepted, 'reset')
                else:
                    self._check_ownership(player, accepted)
        except Exception:
            self._report('accept()')
            accepted = current

        # A reset inside accept() supersedes the proposal being reviewed.
        if generation != self._generations.get(player.id):
            return
        if accepted is current:
            # Rejecting a first proposal must not publish a phantom player.
            self._generations[player.id] += 1
            self._send_owner_reset(player)
            return
        if player.id not in self._owner:
            self._owner[player.id] = self._readonly_owner(accepted)
            if correction:
                self._generations[player.id] += 1
                self._send_owner_reset(player)
            self._publish_player(player)
        elif correction:
            self._reset_owner(player, accepted)
        else:
            self._owner[player.id] = self._readonly_owner(accepted)
            self._broadcast({'t': 'set', 'key': f'{OWNER_PREFIX}{player.id}',
                             'value': self._owner[player.id]}, skip=sock)

    def _readonly_owner(self, value: dict):
        return _readonly(
            value,
            'player.slice is read-only -- the connected player owns it.',
        )

    def _seed(self, player: Player, fields: dict) -> None:
        if player.id not in self._players or player._conn is None:
            raise PydrawError('Player.seed(): this player is no longer connected.')
        if player.id in self._owner:
            raise PydrawError(
                'Player.seed() must be called before the owner slice is published.'
            )
        self._validate_owner_replacement(player, fields, 'seed')
        self._owner[player.id] = self._readonly_owner(fields)
        if not player._joining:
            self._publish_player(player)

    def _reset_player(self, player: Player, fields: dict) -> None:
        if player.id not in self._owner or player._conn is None:
            raise PydrawError('Player.reset() needs a published, connected player.')
        if not fields:
            return
        updated = dict(self._owner[player.id])
        updated.update(fields)
        self._validate_owner_replacement(player, updated, 'reset')
        self._reset_owner(player, updated)

    def _reset_owner(self, player: Player, slice_: dict) -> None:
        self._generations[player.id] += 1
        self._owner[player.id] = self._readonly_owner(slice_)
        self._send_owner_reset(player)
        self._broadcast({'t': 'set', 'key': f'{OWNER_PREFIX}{player.id}',
                         'value': self._owner[player.id], 'reset': True},
                        skip=player._conn._sock)

    def _send_owner_reset(self, player: Player) -> None:
        self._send_to(player._conn, {
            't': 'reset',
            'slice': self._owner.get(player.id, {}),
            'published': player.id in self._owner,
            'generation': self._generations[player.id],
        })

    @staticmethod
    def _check_ownership(player: Player, value: dict) -> None:
        overlap = set(value) & set(player.state)
        if overlap:
            names = ', '.join(sorted(map(str, overlap)))
            raise InvalidArgumentError(
                f'Player {player.id}: {names} already belong to player.state.'
            )

    def _validate_owner_replacement(self, player: Player, value: dict,
                                    method: str) -> None:
        self._check_ownership(player, value)
        _check_keys(value)
        if _canonical(value) is None:
            raise InvalidArgumentError(
                f'Player.{method}(): owner fields must be network values.'
            )

    def _publish_player(self, player: Player, snapshot_follows=False) -> None:
        """Publish one player's initial state before announcing their arrival."""
        sock = player._conn._sock
        self._publish(player.id, dict(player.state), self._server_shadow,
                      f'player {player.id} state',
                      key=f'{SERVER_PREFIX}{player.id}', skip=sock if snapshot_follows else None)
        player._changes.take()
        self._broadcast({'t': 'set', 'key': f'{OWNER_PREFIX}{player.id}',
                         'value': self._owner[player.id]}, skip=sock)
        self._broadcast({'t': 'join', 'id': player.id}, skip=sock)

    def _guarded(self, what: str, function, *args, **kwargs):
        """Run one callback without taking down the serve loop."""
        try:
            return function(*args, **kwargs)
        except Exception:                                    # noqa: BLE001
            self._report(what)
            return None

    def _report(self, what: str) -> None:
        """Print each Room failure once."""
        report = traceback.format_exc()
        signature = (what, report)
        if signature in self._reported:
            return

        self._reported.add(signature)
        print(f'net: {what} raised, and the room kept going --\n{report}'
              f'net: (further identical failures in {what} will not be reported)',
              flush=True)

    def _complain(self, message: str, about=None) -> None:
        """Print a warning once, optionally deduplicated by ``about``."""
        signature = message if about is None else about
        if signature in self._reported:
            return
        self._reported.add(signature)
        print(f'net: {message}', flush=True)

    def _action_error(self, sock, message):
        """Send a diagnostic to the student who called the action."""
        conn = self._conns.get(sock)
        if conn is None:
            print(f'net: {message}', flush=True)
        else:
            self._send_to(conn, {'t': 'error', 'message': message})

    def _run_action(self, sock, player: Player, action, data: dict) -> None:
        if not isinstance(action, str):
            print(f'net: ignoring reserved/invalid action {action!r}', flush=True)
            return
        if action in RESERVED or action.startswith('_'):
            self._action_error(sock, f'{action!r} is reserved. Call a public @action method.')
            return

        exposed = self._room._actions.get(action)
        if exposed is None:
            # Avoid executing descriptors while diagnosing a hidden method.
            hidden = next(
                (base.__dict__[action] for base in type(self._room).__mro__
                 if action in base.__dict__),
                None,
            )
            if callable(hidden):
                self._action_error(sock, f'{action!r} is a Room method. To call it remotely, '
                                         f'add @action above {action}().')
            else:
                names = sorted(self._room._actions)
                message = f'{type(self._room).__name__} has no action {action!r}.'
                if names:
                    message += f" Available actions: {', '.join(names)}."
                    matches = get_close_matches(action, names, n=1, cutoff=0.65)
                    if matches:
                        message += f' Did you mean {matches[0]!r}?'
                else:
                    message += ' Define a method with @action in your Room to use net.call().'
                self._action_error(sock, message)
            return
        method = getattr(self._room, action)

        try:
            announcement = method(player, **data)
        except TypeError as error:
            if error.__traceback__.tb_next is None:
                self._action_error(sock, f'Action {action!r} rejected these arguments: {error}')
            else:
                self._report(f'action {action!r}')
            return
        except Exception:                                    # noqa: BLE001
            self._report(f'action {action!r}')
            return

        # Broadcast the Room's outcome, not the client's request.
        if isinstance(announcement, dict):
            _check_keys(announcement)
            self._sync()
            self._broadcast({'t': 'event', 'player': player.id,
                             'name': action, 'data': announcement}, skip=sock)
        elif announcement is not None:
            print(f'net: action {action!r} returned {type(announcement).__name__}; '
                  f'return a dict to tell the other players, or nothing to keep it '
                  f'private', flush=True)

    # -- state sync ---------------------------------------------------------

    def _sync(self) -> None:
        """Publish changes and periodically verify all replicated state."""
        now = time.perf_counter()
        sweep = now >= self._next_verify
        if sweep:
            self._next_verify = now + VERIFY

        world = self._room.state
        written = self._room._changes.take()
        live = world.keys()

        for key in (set(live) if sweep else written & live):
            self._publish(key, world[key], self._world_shadow,
                          f'net.state[{key!r}]')
        for key in ((self._world_shadow.keys() - live) if sweep
                    else (written - live)):
            if self._world_shadow.pop(key, None) is not None:
                self._broadcast({'t': 'del', 'key': key})

        for pid, player in self._players.items():
            if player._joining or pid not in self._owner:
                continue
            if player._changes.take() or sweep:
                self._publish(pid, dict(player.state), self._server_shadow,
                              f'player {pid} state',
                              key=f'{SERVER_PREFIX}{pid}')

    def _publish(self, shadow_key, value, shadow: dict, what: str,
                 key: str = None, skip=None) -> None:
        """Broadcast a value if it really is not what the clients already have."""
        text = _canonical(value)
        if text is None:
            # Name the first unsendable nested value in the warning.
            culprit = _unsendable(value)
            blame = (f'a {type(culprit).__name__} ({culprit!r})'
                     if culprit is not None else 'something that cannot be sent')
            self._complain(f'{what} holds {blame}, so the players cannot be told '
                           f'about it -- room state has to be numbers, strings, '
                           f'lists and dicts')
            return
        if shadow.get(shadow_key) == text:
            return
        shadow[shadow_key] = text
        self._broadcast({'t': 'set', 'key': key if key is not None else shadow_key,
                         'value': value}, skip=skip)

    def _compose(self, include: int = None) -> dict:
        """The whole replicated world, prefixed by owner, for a join snapshot."""
        snap = dict(self._room.state)
        for pid, slice in self._owner.items():
            snap[f'{OWNER_PREFIX}{pid}'] = slice
        published = set(self._owner)
        if include in self._players:
            published.add(include)
        for pid in published:
            snap[f'{SERVER_PREFIX}{pid}'] = dict(self._players[pid].state)
        return snap

    # -- sending ------------------------------------------------------------

    def _broadcast(self, message: dict, skip=None):
        # Encode once for the room; each connection adds its sequence number.
        body = self._body(message)
        if body is None:
            return
        coalesce_key = self._coalesce_key(message)
        for sock, conn in list(self._conns.items()):
            if sock is not skip and conn.established:
                conn.queue_body(body, coalesce_key)
        return body

    def _send_to(self, conn, message: dict) -> None:
        body = self._body(message)
        if body is not None:
            conn.queue_body(body, self._coalesce_key(message))

    @staticmethod
    def _coalesce_key(message: dict):
        """Identify state writes that can replace one another inside a batch."""
        if message.get('t') not in ('set', 'del') or message.get('reset'):
            return None
        key = message.get('key')
        try:
            hash(key)
        except TypeError:
            return None
        return 'state', key

    def _body(self, message: dict):
        """Encode a message, or say so once and drop it if it cannot be encoded."""
        try:
            raw = _encode(message)
        except (TypeError, ValueError):
            # Drop one bad message without ending the room.
            self._complain(f"a {message.get('t')!r} message could not be sent -- "
                           f"it holds something that is not a number, string, "
                           f"list or dict")
            return None

        # Warn when a value is too large for zlib's history window.
        if len(raw) > WINDOW and message.get('t') == 'set':
            self._complain(
                f"net.state[{message.get('key')!r}] is {len(raw) // 1024} KB, past "
                f"the {WINDOW // 1024} KB the compressor can look back through, so "
                f"every update sends all of it. Send the players less of it -- only "
                f"what is near them, or a seed they can build it from themselves.",
                about=('oversized', message.get('key')))
        return raw

    def _flush_all(self, force_batch: bool = False) -> None:
        """Push out buffered bytes, and drop anyone who has gone or fallen behind."""
        now = time.perf_counter()
        if force_batch or now >= self._next_replication:
            for conn in self._conns.values():
                conn.send_queued(sent_at=now)
            self._next_replication = now + self._replication_interval

        for sock, conn in list(self._conns.items()):
            conn.flush()
            if not conn.alive:
                self._drop(sock)


def _canonical(value) -> str:
    """Return canonical wire JSON, or ``None`` for an unsendable value."""
    try:
        return json.dumps(value, sort_keys=True, default=_encode_values)
    except (TypeError, ValueError):
        return None


def _unsendable(value, depth: int = 0):
    """Return the first value JSON cannot carry, if identifiable."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return None
    if is_serializable(value):                # a Color, a Location: these travel
        return None
    if depth > 20:                            # a loop; the caller says so instead
        return None
    if isinstance(value, dict):
        for key, inner in value.items():
            if not isinstance(key, (str, int, float, bool)) and key is not None:
                return key
            found = _unsendable(inner, depth + 1)
            if found is not None:
                return found
        return None
    if isinstance(value, (list, tuple)):
        for inner in value:
            found = _unsendable(inner, depth + 1)
            if found is not None:
                return found
        return None
    return value


def _rate(name: str, value):
    """Validate a positive Room rate."""
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or value <= 0):
        raise InvalidArgumentError(
            f'Room.{name} must be a positive number of times a second; '
            f'received {value!r}.'
        )
    return value


def _byte_limit(name: str, value):
    """Validate a positive whole-byte limit."""
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise InvalidArgumentError(
            f'Room.{name} must be a positive whole number of bytes a second; '
            f'received {value!r}.'
        )
    return value
