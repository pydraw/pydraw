# Multiplayer examples

Follow the [networking guide](../../network.md) for a step-by-step walkthrough.

From the repository root, run the same command in two terminals. The first
copy hosts. On a second computer, add the host's address to the command,
as in `python3 -m examples.network.net_cursors 192.168.1.20`. Close the host before
switching games because these examples share port 5005.

| Example | What to try | Run |
| --- | --- | --- |
| [Cursors](net_cursors.py) | Move the mouse and watch the orange dot in the other window. | `python3 -m examples.network.net_cursors` |
| [Tag](net_tag.py) | Use the arrow keys to pass “it” to another player. | `python3 -m examples.network.net_tag` |
| [Paint](net_paint.py) | Draw a stroke, then open a third window to see the replay. | `python3 -m examples.network.net_paint` |
| [Coin collector](net_collect.py) | Click the coin and compare your score with the team total. | `python3 -m examples.network.net_collect` |
| [Pong](net_pong.py) | Move a paddle with the mouse. The Room controls the ball. | `python3 -m examples.network.net_pong` |
| [Ships](net_ships.py) | Fly with the arrow keys and fire with Space. Each client tracks its own health. | `python3 -m examples.network.net_ships` |
| [Ships v2](net_ships_v2.py) | Compare how the Room handles hits, health, scoring and respawns. | `python3 -m examples.network.net_ships_v2` |
| [Starforge](net_starforge.py) | Full co-op wave defense & boss showcase with classes, abilities, revives, beacons, and Scenes. | `python3 -m examples.network.net_starforge` |

To run Ships v2 or Starforge on a separate server without a window, start
`python3 -m pydraw.network examples.network.net_ships_v2:Arena` (or
`python3 -m pydraw.network examples.network.net_starforge:StarforgeRoom 5005 starforge`)
before opening the clients.
