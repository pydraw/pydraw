# Examples

These examples are here to show you how to maximize pyDraw's potential in certain areas such as:
- Screen manipulation (width and height)
- Shape creation
- User input
- CustomPolygons
- Text creation
- And more...

The examples are listed in order of complexity and categorized by subject.

See the [networking guide](../network.md) for a complete multiplayer
walkthrough and API overview.

### Bouncy Window

Just a basic window with two boxes that bounce around, and when they overlap they change color!
![screenshot](https://i.ibb.co/tH8xHD7/bouncy-window.png)

### Clock

Using the vertices of our shape we can orbit around with lines!
![screenshot](https://i.ibb.co/Yhr8LCX/clock.png)

### Painter

Creating CustomPolygons, Text, and Lines all in one! This example also displays collection
of keyboard and mouse input in a fairly complex and functional fashion.

![screenshot](https://i.ibb.co/mq1k9V9/painter.png)

## Multiplayer examples

From the repository root, run the same command in two terminals. The first
copy hosts. On a second computer, add the host's address to the command,
as in `python3 -m examples.net_cursors 192.168.1.20`. Close the host before
switching games because these examples share port 5005.

| Example | What to try | Run |
| --- | --- | --- |
| [Cursors](net_cursors.py) | Move the mouse and watch the orange dot in the other window. | `python3 -m examples.net_cursors` |
| [Tag](net_tag.py) | Use the arrow keys to pass “it” to another player. | `python3 -m examples.net_tag` |
| [Paint](net_paint.py) | Draw a stroke, then open a third window to see the replay. | `python3 -m examples.net_paint` |
| [Coin collector](net_collect.py) | Click the coin and compare your score with the team total. | `python3 -m examples.net_collect` |
| [Pong](net_pong.py) | Move a paddle with the mouse. The Room controls the ball. | `python3 -m examples.net_pong` |
| [Ships](net_ships.py) | Fly with the arrow keys and fire with Space. Each client tracks its own health. | `python3 -m examples.net_ships` |
| [Ships v2](net_ships_v2.py) | Compare how the Room handles hits, health, scoring and respawns. | `python3 -m examples.net_ships_v2` |

To run Ships v2 on a separate server without a window, start
`python3 -m pydraw.network examples.net_ships_v2:Arena` before opening the clients.
