"""Run twice and move the mouse. Your dot is blue, other players are orange.

From the repository root, run python3 -m examples.network.net_cursors in two terminals.
"""

import sys

from pydraw import Color, Location, Oval, Screen
from pydraw.network import Network

HOST = sys.argv[1] if len(sys.argv) > 1 else 'localhost'
screen = Screen(640, 400, 'Shared cursors')
net = Network(screen, HOST, game='cursors')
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
