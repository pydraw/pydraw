"""Public multiplayer API and entry point for python -m pydraw.network."""

try:
    from pydraw_network import Network, Player, Room, action, event, serve
    from pydraw_network import __all__
except ModuleNotFoundError as error:
    if error.name != 'pydraw_network':
        raise
    hint = ('Multiplayer requires the optional pydraw-network package. '
            'Install it with python -m pip install "pydraw[network]".')
    if __name__ == '__main__':
        raise SystemExit(hint) from None
    raise ModuleNotFoundError(hint, name=error.name) from None


if __name__ == '__main__':
    import sys
    from pydraw_network.loader import _main

    _main(sys.argv[1:])
