# Multiplayer frame sizes

Protocol 2 keeps the public game API and changes the representation of state
on the connection. These measurements compare the original unversioned
protocol at `3a7f43d` with protocol 2 using Python 3.13.13 and zlib 1.2.12.

## Gameplay

Numbers are mean bytes per application frame for **one receiving client**.
JSON includes the timestamp and batch envelope when present. The compressed
size includes the eight-byte sequence and length header. TCP can split or
combine frames, so physical packet sizes and TCP/IP headers are outside
this measurement. Percentages use the full byte totals before rounding.

| Traffic | JSON before → after | Compressed before → after | Change | Extra bytes per second at 60 Hz |
| --- | ---: | ---: | ---: | ---: |
| 2 players moving | 128.55 → 134.55 | 31.70 → 31.88 | +0.57% | +10.9 |
| 8 players moving | 528.85 → 570.85 | 112.15 → 112.62 | +0.42% | +28.1 |
| 8 players, mixed | 584.15 → 642.85 | 119.32 → 118.55 | −0.65% | −46.5 |
| 24 players moving | 1604.88 → 1742.88 | 295.45 → 291.59 | −1.31% | −231.9 |
| One client uploading movement | 63.39 → 63.39 | 25.66 → 25.66 | −0.01% | −0.1 |

Each run covers 600 frames over ten simulated seconds. For downloads,
every player except the observer publishes integer x, y and angle each
frame. The mixed run also updates a shared timer every frame and changes
health and broadcasts a hit every tenth frame. The upload test measures
one client's outgoing stream independently.

An owner update adds six JSON bytes per player. Putting repeated fields
first and the player ID last helps the streaming compressor reuse the common
prefix. Client movement messages are unchanged. The versioned handshake
changes the compressor's history, accounting for a one-byte difference
across all 600 upload frames. Results depend on the game data and batching.

## Joining and leaving

These are compressed bytes for one occurrence. Joining sums the host's
`hello`, the client's `ready` and the host's initial batch, including the
snapshot and the seeded player's state. Departure measures the message
received by one remaining player after the movement run.

| Players including observer | Join before → after | Departure before → after |
| --- | ---: | ---: |
| 2 | 334 → 357 | 74 → 37 |
| 8 | 452 → 473 | 71 → 40 |
| 24 | 729 → 745 | 72 → 40 |

The two handshake messages now include protocol versions. One `leave`
message clears both sets of player fields, saving two deletion messages.

## Reproduce

Run from the repository root. The benchmark uses the real server queue,
JSON encoder, streaming compressor and frame headers with a deterministic
clock. An in-memory socket counts the bytes passed to `send`.

```sh
baseline=$(mktemp -d)
git archive 3a7f43d pydraw pydraw_network | tar -x -C "$baseline"
PYTHONPATH="$baseline" python3 benchmarks/network_benchmark.py
python3 -m benchmarks.network_benchmark
```
