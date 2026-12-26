# Testing pydraw

Run the complete suite from the repository root:

```sh
./venv/bin/python tests/run_tests.py
```

The runner separates the suite by purpose:

- `headless` covers value objects, timing, backend contracts and networking
  without opening a Tk window. Network tests need permission to bind local
  sockets and start the dedicated server in a subprocess.
- `gui`: API contracts exercised against a real Tk canvas.
- `e2e`: complete user workflows from Tk events through pydraw state and
  rendered canvas output.

Pass a category or module name to run a smaller set:

```sh
./venv/bin/python tests/run_tests.py headless
./venv/bin/python tests/run_tests.py network
./venv/bin/python tests/run_tests.py gui
./venv/bin/python tests/run_tests.py e2e
./venv/bin/python tests/run_tests.py line text -v
```

## Tk process rule

Always run Tk tests in the foreground. Never append `&`, detach them, or launch
them through a background worker. Each GUI module runs synchronously in its own
foreground subprocess because Tk keeps process-global root state. A plain
`python -m unittest discover` puts multiple Screen-owning modules in one
interpreter and is therefore unsupported.

The explicit module manifest in `run_tests.py` is the source of truth for
automated tests. Manual demos and scratch programs are not test coverage and
must not be added to the manifest.

## Window shutdown

Use Python with Tk and Pillow installed. From the repository root, run
`python tests/run_tests.py shutdown screen render runtime line`. On a Linux
machine without a display, prefix that command with `xvfb-run -a` after
installing Xvfb and xauth.

Each close scenario runs in a fresh interpreter with a 15-second timeout.
It must exit with status zero and empty output on both streams. A separate
case breaks a canvas command while the window is open and expects one
`PydrawError` traceback and a failing exit status. Set
`PYDRAW_SHUTDOWN_REPEATS` to repeat the close scenarios.

The [Tk shutdown workflow](../.github/workflows/tk-shutdown.yml) runs three
repetitions on Windows and Linux on pushes to `render-shutdown` and on pull
requests (macOS is verified locally).

The automated tests invoke the installed window close handler directly.
For a desktop smoke test, run the following program from a terminal and
click the window's close button while the rectangle moves.

```python
from pydraw import Rectangle, Scene, Screen

screen = Screen(400, 200)

class Drawing(Scene):
    def start(self):
        self.box = Rectangle(screen, 0, 80, 40, 40)

    def update(self):
        self.box.x((self.box.x() + 2) % 400)

screen.scene(Drawing())
screen.loop()
```

Repeat with the final line replaced by the following loop.

```python
while True:
    screen.update()
    screen.sleep(1 / 60)
```

In both cases the shell prompt should return quietly. Check for exit status
zero with `echo $?` in a POSIX shell or `$LASTEXITCODE` in PowerShell.
