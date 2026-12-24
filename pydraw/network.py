"""Public multiplayer API and entry point for python -m pydraw.network."""

from pydraw_network import Network, Player, Room, action, event, serve
from pydraw_network import __all__


if __name__ == '__main__':
    import sys
    from pydraw_network.loader import _main

    _main(sys.argv[1:])
