# Multiplayer with pyDraw

Each computer draws its own picture. Players share the data that tells them
what to draw. Start with a mouse position, then add messages, shared rules
and a score that everyone agrees on.

| Level | Learn | Try |
| --- | --- | --- |
| [1. Shared movement](#level-1-shared-movement) | Share a position with `net.mine` | [Cursors](examples/network/net_cursors.py) |
| [2. Events](#level-2-events) | Send a message when something happens | [Tag](examples/network/net_tag.py) and [Paint](examples/network/net_paint.py) |
| [3. Shared rules](#level-3-shared-rules) | Give one Room control of shared data | [Coin collector](examples/network/net_collect.py) |
| [4. Server authority](#level-4-server-authority) | Check each request before awarding points | [Coin collector](examples/network/net_collect.py) and [Pong](examples/network/net_pong.py) |
| [5. Advanced multiplayer](#level-5-advanced-multiplayer) | Smooth movement and correct mistakes | [Ships](examples/network/net_ships.py) and [Ships v2](examples/network/net_ships_v2.py) |

Already building a game? Jump to the [API reference](#api-reference) or
[troubleshooting](#troubleshooting).

## Installing multiplayer

The core and multiplayer extension are separate distributions. While the
alpha builds are local, install them together from the repository root
in a virtual environment.

```sh
python3 -m pip install . ./pydraw_network
```

For installation from local wheels, see the [packaging guide](docs/network-packaging.md).
Use the same imports with either installation. The single-file drawing
download does not support multiplayer.

## Level 1. Shared movement

Save this program as `cursors.py` in the repository root. Run
`python3 cursors.py` in two terminals on the same computer. Move the mouse
in one window. Your blue dot appears as an orange dot in the other window.

```python
from pydraw import Color, Location, Oval, Screen
from pydraw.network import Network

screen = Screen(640, 400, 'Shared cursors')
net = Network(screen)
net.mine['cursor'] = Location(320, 200)

me = Oval(screen, 0, 0, 16, 16, Color('blue'))
others = {}


def mousemove(location):
    net.mine['cursor'] = location


def playerquit(player_id):
    if player_id in others:
        others.pop(player_id).remove()


screen.listen()
while net.connected():
    me.center(net.mine['cursor'])
    for player_id, player in net.others():
        if player_id not in others:
            others[player_id] = Oval(screen, 0, 0, 16, 16, Color('orange'))
        others[player_id].center(player['cursor'])

    screen.update()
    screen.sleep(1 / 60)

net.close()
screen.exit()
```

The first copy of `Network(screen)` hosts the game. Later copies join it.
`net.mine` holds the values you control. Each `screen.update()` exchanges
changes with the host. The loop uses each player's ID to reuse the same
oval across frames. Closing the game window automatically closes `Network`
and stops any locally hosted `Room`, so looping with `while net.connected():`
exits cleanly if the window closes, the host quits, or the connection drops.
Close the second window and its dot disappears from the first. Closing the
host ends the game for everyone.

**Try it.** Change the orange dots to green in one copy. The players still
agree on the positions because each copy chooses its own colors.

### Connecting from another computer

On a trusted local network, keep the first copy running. In the second
copy, replace `Network(screen)` with `Network(screen, '192.168.1.20')`,
using the host computer's address. The host listens on TCP port 5005 by
default. A client given an address only tries to join.

The [example file](examples/network/net_cursors.py) accepts the address on the
command line and gives the game a name. From this repository, run
`python3 -m examples.network.net_cursors` on the host and
`python3 -m examples.network.net_cursors 192.168.1.20` on the other
computer. Use the same version on both computers so the names match.

## Level 2. Events

A position is **state**. A wave is an **event**. A player joining later
needs your current position, but probably doesn't need yesterday's wave.
Add these functions above `screen.listen()` in the cursors program.

```python
def keydown(key):
    if key == 'space':
        net.send('wave', message='Hello!')


def networkevent(name, data, sender):
    if name == 'wave':
        print(f"Player {sender}: {data['message']}")
```

**Try it.** Press Space in one window. The message appears in the other
copy's terminal. In [Tag](examples/network/net_tag.py), a similar event passes
the role of “it” to another player.

### Remembering events for new players

[Paint](examples/network/net_paint.py) keeps drawing events so a new player can
rebuild the canvas. Use `keep=True` to include an event in that history.

```python
net.send('line', keep=True, x=100, y=80)
```

The Room keeps up to 2 MiB of encoded events by default. When the history
fills up, the Room warns and discards the oldest events. Use shared state
for information every new player needs. The paint example calls
`self.clear_kept_events()` when someone clears the canvas.

## Level 3. Shared rules

Close the cursors game to free its port. Run `python3 -m examples.network.net_collect`
twice from the repository root.
Click the gold coin in either window. Each player has a personal score,
and both see the same team total and the same next coin.

A `Room` is a Python class that runs the game rules on the host. In
[Coin collector](examples/network/net_collect.py), `start()` sets up the board
and `join()` gives each new player a score. `SPOTS` is a list of locations.

```python
from pydraw.network import Network, Room, action

class Collect(Room):
    def start(self):
        self.state['total'] = 0
        self.state['coin'] = SPOTS[0]

    def join(self, player):
        player.state['score'] = 0
```

Use `net = Network(screen, room=Collect)` to run a game with these rules.
The drawing code reads `net.state['coin']`, `net.state['total']` and
`net.mine['score']`. The host initializes all three before `Network` returns.

**Try it.** Collect two coins and open a third window. The new player
starts with zero points and sees the existing team total.

### Who can change a value?

Each field has one writer. A single player can have fields from both sources.

| Value | Written by | Read by clients |
| --- | --- | --- |
| Client fields such as `cursor` | This client via `net.mine` | Through `net.mine` and `net.others()` |
| `player.state` | The Room | Merged into that player's entity |
| `Room.state` | The Room | As `net.state` |

A client might own `x`, `y`, and `angle`, while the Room owns `health`. Client
code reads all four fields from the same entity. Remote and server-managed fields
are read-only, including nested dictionaries, lists and `Location` objects.
Fields set in `join()` (through `player.state` or `player.reset()`) are
available as soon as `Network(...)` returns. The Room can also call
`player.reset()` later to teleport or correct client-owned fields.

When you assign a `Location`, `list`, or `dict` into `net.mine`, `self.state`,
or `player.state`, pyDraw stores its own tracked copy inside the network state.
Changing an old local variable afterward does **not** send an update — mutate
the stored value directly or reassign the field.

```python
# Wrong: `pos` is a separate local object, so moving it does not update net.mine.
pos = Location(10, 15)
net.mine['pos'] = pos
pos.move(5, 0)

# Right: mutate the stored copy or reassign the field.
net.mine['pos'].move(5, 0)
# or: net.mine['pos'] = pos
```

The same rule applies to `list` and `dict` values: edit the stored container
(for example, `net.mine['items'].append('key')` or `self.state['scores']['1'] = 5`)
or reassign the whole field.

Use string keys in network dictionaries, even inside lists. For example,
write `scores[str(player.id)] = 10`. Names like `'player:1'` and
`'server:status'` are ordinary world keys. Only the Room can write them.

## Level 4. Server authority

What happens if two players click the same coin? Both can ask for it.
Only the Room awards the point. The click handler sends the mouse
position and the total the player saw when they clicked.

```python
def mousedown(location, button):
    if button == 1:
        net.call('collect', at=location, total=net.state['total'])
```

Put this method inside `Collect`. The `@action` decorator lets clients call it by name.
The Room supplies `player` from the connection. The remaining arguments
come from `net.call()`.

```python
    @action
    def collect(self, player, at, total):
        # Another player may have taken the coin while this click was in flight.
        if total != self.state['total']:
            return
        if not isinstance(at, Location) or at.distance(self.state['coin']) > RADIUS:
            return

        player.state['score'] += 1
        self.state['total'] += 1
        self.state['coin'] = SPOTS[self.state['total'] % len(SPOTS)]
```

After the first hit, the total changes. A second request carrying the old
total is now too late, even if the coin has returned to the same spot.
A miss leaves the score unchanged.

**Try it.** Click outside the coin, then on its edge. Change `RADIUS`
in both copies and predict which clicks will count. In
[Pong](examples/network/net_pong.py), look for the action that moves a paddle
and the Room code that decides when someone scores.

An action runs later on the server. Returning a dictionary sends a private
`networkevent` (with `sender=None`) **only back to the calling client** — useful
for confirmations, rejections, or personal results. Returning nothing (`None`)
sends no event. When every player needs to hear about what happened (for
example, drawing another player's shot), call `self.broadcast('event_name', ...)`
inside the action.

For responsive controls, you can either wait for the server's broadcast to draw
everyone's shot, or — as an optional client-side prediction optimization — draw
your own shot immediately on keypress and skip your own broadcast in
`networkevent` with `if data['shooter'] != net.id:`.

Calls and events send as soon as you are connected. If you write to `net.mine`
and call `net.call('fire')` in the same frame, the client flushes your movement
first, even between scheduled updates. The Room sends state changes before any
action reply or broadcast. Check the calling client's terminal for an unknown
action, a missing `@action` decorator or incorrect arguments.

## Level 5. Advanced multiplayer

Compare [Ships](examples/network/net_ships.py) with [Ships v2](examples/network/net_ships_v2.py).
In the first game each player manages their own health. In the second,
the Room decides who was hit, changes health and chooses a new spawn.
Players still steer their own ships immediately.

**Try it.** Run two copies of Ships, then comment out `net.smooth('x', 'y')`
in one. Watch the other ship turn and move. Smoothing changes how remote
motion looks on that screen. The Room still receives the same coordinates.

### Smoothing

Keep local movement immediate and interpolate remote positions between updates.
`net.smooth()` interpolates both numeric fields (`x`, `y`) and `Location`
fields (such as `net.smooth('cursor')`), while `net.smooth_angle()` handles
degrees.

```python
net.smooth('x', 'y')       # or net.smooth('cursor') for a Location field
net.smooth_angle('angle')
```

Do not smooth health, score, inventory, or other gameplay state. Use
`net.clear_smoothing(player_id)` after drawing a teleport yourself. Resets from the
server clear remote smoothing automatically.

### An authoritative Room

This Room chooses spawns, owns health and score, keeps movement on-screen, reviews
chat, and handles respawning.

```python
from pydraw.network import *

WIDTH, HEIGHT = 800, 600
SPAWNS = ((100, 100), (700, 500), (700, 100), (100, 500))


class Arena(Room):
    tick_rate = 30

    def start(self):
        self.state['time_left'] = 60

    def join(self, player):
        player.state['health'] = 100
        player.state['score'] = 0
        x, y = SPAWNS[(player.id - 1) % len(SPAWNS)]
        player.reset(x=x, y=y)

    def leave(self, player):
        print('left:', player.id)

    def tick(self, dt):
        self.state['time_left'] = max(0, self.state['time_left'] - dt)

    def accept(self, player, proposed, current):
        x = max(0, min(WIDTH, proposed.get('x', WIDTH / 2)))
        y = max(0, min(HEIGHT, proposed.get('y', HEIGHT / 2)))
        if x == proposed.get('x') and y == proposed.get('y'):
            return proposed
        return {**proposed, 'x': x, 'y': y}

    @action
    def respawn(self, player):
        x, y = SPAWNS[(player.id - 1) % len(SPAWNS)]
        player.state['health'] = 100
        player.reset(x=x, y=y)
        self.broadcast('respawn', player=player.id)

    @event('chat')
    def review_chat(self, player, data):
        message = str(data.get('message', ''))[:100]
        if not message:
            return False
        return {'message': message}
```

Select the Room when connecting and call its exposed action by name.

```python
net = Network(screen, room=Arena)
net.call('respawn')
```

### `Room.accept()`

`accept()` reviews every state proposed by a client. This example rejects excessive speed.

```python
def accept(self, player, proposed, current):
    if proposed.get('speed', 0) > 10:
        return current
    return proposed
```

- Return `proposed` to accept it.
- Return `current` to reject it.
- Return another dictionary to correct it.

You can also edit `proposed` in place and return it. For example,
`proposed['x'] = max(0, proposed['x'])` corrects the sender and every observer.
If the reviewer raises an exception or returns an invalid value, the Room
keeps the last accepted state. After a rejected first update, the player stays
connected in `net.players`, but stays out of `net.others()` (unless they have
`player.state` fields) until the client writes again and the Room accepts the
update.

### `player.reset()`

`player.reset()` sets or overwrites client-owned fields from the Room. Only the
supplied fields change. It has two uses:

- **In `join(player)`:** sets initial client-owned fields (such as spawn
  coordinates) so they are already in `net.mine` when `Network(...)` returns.
  The client owns and updates those fields normally afterward.
- **Mid-game (in an `@action` or `tick()`):** authoritatively overwrites the
  supplied client-owned fields for respawns, teleports, or corrections. Older
  client movement cannot undo it, and remote smoothing resets automatically.

```python
player.reset(x=400, y=300)
```

### Server-owned state

`player.state` holds server-managed fields for one player. Clients read those fields
beside client-owned fields through `net.mine` and `net.others()`.

`self.state` holds shared world state. Clients read it through `net.state`.

```python
timer.text(f"{net.state['time_left']:.1f}")
health.text(str(net.mine['health']))
```

The Room can send an event to everyone or to one player.

```python
self.broadcast('round_started', number=2)
player.send('warning', message='Return to the arena')
```

An `@event` reviewer returns a dictionary to replace the event, `False` to block
it, or nothing to relay it unchanged. An exception or an invalid return value
drops the event. If `join()` raises an exception, the Room refuses the connection.

### Running a separate server

Start the Room before the clients to run the game without a host window.
For Ships v2, run this from the repository root.

```sh
python3 -m pydraw.network examples.network.net_ships_v2:Arena
```

Now run `python3 -m examples.network.net_ships_v2` in another terminal to play.
For a named game, pass the port and name after the Room, as in
`python3 -m pydraw.network my_game:Arena 5005 arena`. In Python, use
`serve(Arena, port=5005, game='arena')` and connect with `game='arena'`.

In a one-file game, the Room and anything it uses must appear above the first
`Screen` or `Network`. A Room can also live in its own module.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| `Multiplayer requires the optional pydraw-network package` | Install the extension in the same Python environment as the game. See [Installing multiplayer](#installing-multiplayer). |
| `couldn't find a game` | Start the host first. Check the address and port. The TCP connection attempt has a five-second timeout. |
| `game mismatch` | Use the same `game=` value in both programs. Close any previous game on that port or give the new game its own port. |
| `protocol mismatch` | Update the host and all clients to compatible networking versions, then restart the game. The previous unversioned protocol cannot join a protocol 2 game. |
| `has no action` | Check the spelling in `net.call()` and the list of available actions in the calling client's terminal. |
| A method needs `@action` | Decorate the method only if players should be able to call it. |
| A field is read-only | Ask the Room to change its field through an action. Write your own movement into `net.mine`. |
| `KeyError` on `net.mine[...]` or `player[...]` | Initialize all fields before the game loop (or in `Room.join()`), or use `.get('field', default)` / `'field' in player`. The error lists the fields that are currently present. |
| `sent more than ... messages in a second` | Calling `net.call()` or `net.send()` inside `mousemove` on a high-polling-rate mouse can exceed `Room.message_limit` (600/s). Store movement in `net.mine` (automatically rate-limited) or sample the mouse once per frame in your main loop and send only when the value changed (for example, `if y != last_y:`). |
| Mouse or network callbacks never run | Define the handlers above `screen.listen()` and keep calling `screen.update()` or use `screen.loop()`. |

For example, `net.call('colect')` in Coin collector prints this hint.

```text
Network: Collect has no action 'colect'. Available actions: collect. Did you mean 'collect'?
```

The hint never runs the suggested action. Correct the spelling and supply
the expected arguments.

## API reference

### Choosing a connection

| Call | Behavior |
| --- | --- |
| `Network(screen)` | Host a default Room on `localhost` if the port is free, otherwise join. |
| `Network(screen, '192.168.1.20')` | Connect to that host without starting a server. |
| `Network(screen, room=Collect)` | Host or join a local game using the Collect Room. |
| `Network(screen, room=None)` | Only connect, even on `localhost`. Use this for the previous connect-only behavior. |
| `Network(screen, port=5006, game='tag')` | Use a separate port and require a matching game name. |

Only the literal host `'localhost'` enables automatic hosting. A hosted game
accepts connections from other computers on the network. Use a trusted
network. Omitting `room` lets you join an existing custom Room without
importing its class. Passing a Room class or instance checks its class name.
If you specify `game`, every copy must use that same name.

### Client API

| API | Purpose |
| --- | --- |
| `net.id` | This player's numeric id |
| `net.mine` | Your player data, with writable client-owned fields |
| `net.state` | Read-only shared Room state |
| `net.players` | All connected player ids (including yours) |
| `net.others()` | Iterate over read-only remote entities that have at least one field |
| `net.send(name, **data)` | Send an event to other clients |
| `net.call(action, **data)` | Call an `@action` on the Room |
| `net.smooth(*fields)` | Interpolate remote numeric and `Location` fields |
| `net.smooth_angle(*fields)` | Interpolate remote degree fields |
| `net.clear_smoothing(player=None)` | Reset remote interpolation after a teleport |
| `net.connected()` | Check whether the connection is alive |
| `net.close()` | Close the client and any Room it hosts |

### Room and Player API

| API | Purpose |
| --- | --- |
| `self.state` | Writable shared world state |
| `self.players` | Every connected `Player` |
| `self.player(id)` | Find a connected player |
| `self.broadcast(name, **data)` | Send an event to everyone |
| `player.state` | Writable server-managed fields for one player |
| `player.slice` | Last accepted, read-only client-owned state |
| `player.reset(**fields)` | Set initial client-owned fields in `join()`, or reset them mid-game |
| `player.send(name, **data)` | Send an event to one player |
| `player.resync()` | Send one player a fresh snapshot |

### Configuration

```python
class Game(Room):
    tick_rate = 30
    replication_rate = 60
    message_limit = 600
    byte_limit = 4 << 20
    replay_limit = 2 << 20

net = Network(screen, room=Game, rate=30,
              precision={'x': 2, 'y': 2, 'angle': 1})
```

`precision` rounds values for transmission. Local values remain exact.

### Player callbacks

`net.players`, `playerjoin`, and `playerquit` track every connected player as
soon as `Room.join()` succeeds — even in event-only games that never write to
`net.mine`.

```python
def playerjoin(player_id):
    print('joined:', player_id)


def playerquit(player_id):
    print('left:', player_id)


def disconnected(reason):
    print('Lost connection:', reason)
```

`net.others()` yields only remote players that have at least one owner
(`net.mine`) or server (`player.state`) field, so event-only or
not-yet-initialized players do not show up as empty entities. Reading a missing
field from `net.mine` or a remote entity raises a `KeyError` that lists the
available fields and reminds you to initialize it or use `.get()`.

`disconnected` runs once if your own connection fails. Without this handler,
the reason appears in the terminal. Calling `net.close()` yourself is safe
inside a callback and skips this notification.

### Room lifecycle

1. `start()` runs when the Room opens.
2. `join(player)` runs after a client completes its handshake.
3. `tick(dt)` runs while the Room is active.
4. `leave(player)` runs once when that player disconnects.
5. `stop()` runs after the remaining players leave during shutdown.

Once `join(player)` succeeds, the player joins `net.players` and other clients
receive `playerjoin`, even if the player never writes to `net.mine`. A remote
player appears in `net.others()` once it has at least one client-owned or
`player.state` field.

## Technical overview

`screen.update()` pumps the client connection after input and before the active
Scene updates. The same frame hook runs in `screen.loop()`. Closing the window
automatically closes `Network` and stops any locally hosted `Room`, so loops
guarded by `while net.connected():` exit cleanly. Local writes take
effect immediately, and the latest complete owner state is sent at the
configured `rate`.

The server batches changes at `Room.replication_rate`. Repeated writes to the same
state key collapse to the latest value, while events remain ordered. Snapshots
initialize late joiners and repair missed frames. Resets carry generation numbers so
stale movement is ignored.

Connections use TCP with framed JSON and streaming compression. Handshake timeouts,
heartbeats, traffic limits, and bounded outgoing buffers prevent one bad connection
from stalling the Room.

Protocol 2 separates world state, player-owned fields and server-managed player
fields in each snapshot. Updates identify their scope and carry either a world
key or a numeric player ID. A single departure removes both sets of player
fields. The host and client check protocol compatibility before `Room.join()`.
The protocol number is independent of the package version.

See the [frame size comparison](benchmarks/network_protocol.md) for measurements
and instructions to repeat them.

Physics, collision detection, lag compensation, persistence, matchmaking, and
hostile-internet security remain game or application concerns.

## Implementation guide

Games import [`pydraw.network`](pydraw/network.py). That module forwards the
six public names and the dedicated server command to [`pydraw_network`](pydraw_network/).
The core distribution owns the wrapper. The optional `pydraw-network`
distribution owns the implementation. Importing `pydraw` alone leaves
networking unloaded.

| Module | Responsibility |
| --- | --- |
| [client](pydraw_network/client.py) | Connect or host, publish local changes and dispatch incoming messages |
| [entities](pydraw_network/entities.py) | Expose the shared world and merged player views |
| [interpolation](pydraw_network/interpolation.py) | Align clocks and smooth remote movement |
| [room](pydraw_network/room.py) | Define Room, Player, actions and event reviewers |
| [server](pydraw_network/server.py) | Manage connections, run Room callbacks and replicate state |
| [protocol](pydraw_network/protocol.py) | Define the handshake and state messages, validate updates, frame and compress traffic |
| [state](pydraw_network/state.py) | Track nested changes and enforce read-only containers |
| [loader](pydraw_network/loader.py) | Load a Room without running the graphical client |

The core provides frame hooks and handler discovery in [screen.py](pydraw/screen.py)
and registers Color and Location with [serial.py](pydraw/serial.py). The extension
registers its callbacks on import. Backends only receive platform input names.
