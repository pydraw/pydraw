"""Click the gold coin. Only the first hit on each coin earns a point.

From the repository root, run python3 -m examples.network.net_collect in two terminals.
"""

import sys

from pydraw import Color, Location, Oval, Screen, Text
from pydraw.network import Network, Room, action

RADIUS = 24
SPOTS = [Location(320, 200), Location(110, 310), Location(500, 110),
         Location(140, 120), Location(530, 300)]


class Collect(Room):
    def start(self):
        self.state['total'] = 0
        self.state['coin'] = SPOTS[0]

    def join(self, player):
        player.state['score'] = 0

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


HOST = sys.argv[1] if len(sys.argv) > 1 else 'localhost'
screen = Screen(640, 400, 'Coin collector')
net = Network(screen, HOST, room=Collect)
coin = Oval(screen, 0, 0, 2 * RADIUS, 2 * RADIUS, Color('gold'))
score = Text(screen, '', 20, 16, Color('black'), size=18)


def mousedown(location, button):
    if button == 1:
        net.call('collect', at=location, total=net.state['total'])


screen.listen()
while net.connected():
    coin.center(net.state['coin'])
    score.text(f"Your coins: {net.mine['score']}    Team total: {net.state['total']}")
    screen.update()
    screen.sleep(1 / 60)

net.close()
screen.exit()
