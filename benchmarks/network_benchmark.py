"""Measure pyDraw replication frames. Run with python3 -m benchmarks.network_benchmark.

Exercise the actual server, batching, timestamps, and streaming compressor with
a deterministic clock. Count bytes at socket.send, excluding TCP/IP overhead.
Each scenario starts with fresh connections. The last player is the observer.
"""

import sys
import zlib
from types import SimpleNamespace
from unittest.mock import patch

from pydraw_network import Room, protocol
from pydraw_network.server import _Server

FRAMES = 600
RATE = 60


class Capture:
    """A socket that accepts a complete frame on each write."""

    def __init__(self):
        self.frames = []
        self.stream = zlib.decompressobj()

    def close(self):
        pass

    def setblocking(self, blocking):
        pass

    def send(self, data):
        body = data[protocol.HEADER:]
        assert len(body) == int.from_bytes(data[4:8], 'big')
        self.frames.append((len(self.stream.decompress(body)), len(data)))
        return len(data)


class Arena(Room):
    def start(self):
        self.state.update(round=1, time_left=60)

    def join(self, player):
        player.state.update(health=100, score=0)
        player.seed(**pose(player.id, 0))


def pose(pid, tick):
    return {'x': (pid * 31 + tick * 3) % 800, 'y': (pid * 67 + tick * 2) % 600,
            'angle': (pid * 47 + tick) % 360}


def report(name, frames):
    raw, wire = zip(*frames)
    print(f'{name:30} {len(raw):6} {sum(raw)/len(raw):10.2f} '
          f'{sum(wire)/len(wire):10.2f} {sum(wire):10}')


def ready_message():
    # Run this exact benchmark against the unversioned implementation as well.
    return protocol._ready() if hasattr(protocol, '_ready') else {'t': 'ready'}


def client_upload():
    sock = Capture()
    connection = protocol._Connection(sock)
    connection.send(ready_message())
    report('Client / ready', sock.frames)
    sock.frames.clear()
    for tick in range(1, FRAMES + 1):
        connection.send({'t': 'own', 'slice': pose(1, tick), 'generation': 0})
    report('Client / movement', sock.frames)


def run(count, mixed, clock):
    room = Arena()
    server = _Server(room, 5005)
    room._bind(server)
    room.start()
    server._sync()
    sockets = [Capture() for _ in range(count)]
    incoming = iter(sockets)
    server._listener = SimpleNamespace(accept=lambda: (next(incoming), None))
    for sock in sockets:
        server._accept()
        server._handle(sock, ready_message())
        server._flush_all(force_batch=True)

    observer = sockets[-1]
    assert len(observer.frames) == 2
    if not mixed:
        report(f'{count} players / hello', observer.frames[:1])
        report(f'{count} players / join batch', observer.frames[1:])
    observer.frames.clear()
    for tick in range(1, FRAMES + 1):
        clock.now = 1000 + tick / RATE
        for pid, sock in enumerate(sockets[:-1], 1):
            server._handle(sock, {'t': 'own', 'slice': pose(pid, tick), 'generation': 0})
        if mixed:
            room.state['time_left'] = round(60 - tick / RATE, 3)
            if tick % 10 == 0:
                room.players[0].state['health'] -= 1
                room.broadcast('hit', target=1)
        server._sync()
        server._flush_all(force_batch=True)
    assert len(observer.frames) == FRAMES
    mode = 'mixed' if mixed else 'movement'
    report(f'{count} players / {mode}', observer.frames)
    if not mixed:
        observer.frames.clear()
        clock.now += 1 / RATE
        server._drop(sockets[0])
        server._flush_all(force_batch=True)
        report(f'{count} players / departure', observer.frames)


if __name__ == '__main__':
    print('Python', sys.version.split()[0], 'zlib', zlib.ZLIB_RUNTIME_VERSION,
          'protocol', getattr(protocol, 'PROTOCOL_VERSION', 1))
    print(f'{"Scenario":30} frames  JSON B/fr  wire B/fr  wire total')
    client_upload()
    for count, mixed in [(2, False), (8, False), (8, True), (24, False)]:
        clock = SimpleNamespace(now=1000.0)
        with patch('time.perf_counter', lambda: clock.now):
            run(count, mixed, clock)
