# pyDraw Network

Add multiplayer to a pyDraw game using Python dictionaries, events and
shared rules. Each computer draws its own window. A Room runs on the host
and can manage scores, turns, movement limits and other game rules.

## Installation

Install `pydraw-network` for multiplayer. It requires Python 3.8 or newer
and installs a compatible pyDraw 3.x core. The `network` extra on pyDraw
installs the same extension. Desktop clients need Tk.

## Try two players

Save the following as `wave.py` and run `python wave.py` in two terminals
on the same computer. Press Space in one window to see the other window
greet you.

```python
from pydraw import Screen
from pydraw.network import Network

screen = Screen(480, 240, 'Press Space to wave')
net = Network(screen, game='wave')


def keydown(key):
    if key == 'space':
        net.send('wave')


def networkevent(name, data, sender):
    if name == 'wave':
        screen.title(f'Player {sender} waved!')


screen.listen()
screen.loop()
```

The first copy hosts and the next one joins. For another computer, pass
the host address as the second argument to `Network`. Play on a trusted
local network. Both copies must use compatible networking protocols.

To host a custom Room without opening a window, put your Room class in a
module and run `python -m pydraw.network my_game:Arena`, replacing
`my_game` and `Arena` with your module and class names.
