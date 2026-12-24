"""Multiplayer state, events, and server Rooms for pydraw.

Clients write their own ``net.mine`` fields and read the rest. A Room owns shared
``state`` and each player's server-managed ``state``.
"""

from pydraw.screen import register_handler_names

from .client import Network
from .room import Player, Room, action, event
from .server import serve

register_handler_names('playerjoin', 'playerquit', 'networkevent', 'disconnected')

__all__ = ['Network', 'Room', 'Player', 'action', 'event', 'serve']
