"""Exercise real Tk shutdown in fresh foreground interpreters."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ShutdownTest(unittest.TestCase):
    def run_child(self, name):
        return subprocess.run(
            [sys.executable, '-m', 'tests.shutdown_test', name],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        )

    def run_case(self, name):
        for attempt in range(max(1, int(os.environ.get('PYDRAW_SHUTDOWN_REPEATS', '1')))):
            with self.subTest(case=name, attempt=attempt + 1):
                result = self.run_child(name)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (0, '', ''), result.stdout + result.stderr)

    def test_manual_loop(self):
        self.run_case('manual')

    def test_scheduled_loop(self):
        self.run_case('loop')
        self.run_case('destroy')

    def test_close_while_presenting(self):
        self.run_case('present')

    def test_pending_click_before_close(self):
        self.run_case('queued')

    def test_close_during_input_discards_pending_scene(self):
        self.run_case('transition')

    def test_close_during_scene_update(self):
        self.run_case('scene')

    def test_explicit_exit_in_loop(self):
        self.run_case('exit')

    def test_repeat_cleanup(self):
        self.run_case('repeat')

    def test_close_during_dialog(self):
        self.run_case('alert')
        self.run_case('prompt')

    def test_gif_and_live_drawing(self):
        self.run_case('animation')

    def test_live_render_error_is_reported_once(self):
        result = self.run_child('failure')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertEqual(result.stderr.count('Traceback (most recent call last)'), 1, result.stderr)
        self.assertIn('PydrawError: pyDraw could not draw this frame.', result.stderr)
        self.assertNotIn('TclError', result.stderr)
        self.assertNotIn('Exception in Tkinter callback', result.stderr)


def exercise(case):
    from pydraw import Color, Image, Rectangle, Scene, Screen
    from pydraw.events import InputEvent

    screen = Screen(240, 160, 'Shutdown test')
    backend = screen._backend
    root = backend.root
    screen.update()
    if case == 'failure':
        # An invalid canvas command with a live root produces a real TclError.
        Rectangle(screen, 0, 0, 40, 40)
        backend.canvas.destroy()
        screen.loop()
        raise AssertionError('returned from the failed loop')
    protocol = root.protocol('WM_DELETE_WINDOW')
    canvas_size = screen.width(), screen.height()
    stops = []

    def close_window():
        # Invoke the handler installed for the title-bar close button.
        root.tk.call(protocol)

    class Next(Scene):
        def start(self):
            raise AssertionError('started a pending scene after closure')

    class Drawing(Scene):
        def start(self):
            self.box = Rectangle(screen, 0, 0, 40, 40)
            self.box.pen()
            if case == 'animation':
                self.image = Image(screen, str(ROOT / 'images' / 'pacman.gif'))
                self.image.load()

        def mousedown(self, location):
            if case == 'transition' and not backend.closed:
                self.goto(Next())
                close_window()
                return
            screen.color(Color('blue'))
            raise AssertionError('dispatched stale input')

        def update(self, dt):
            if backend.closed:
                raise AssertionError('advanced a scene after closure')
            self.box.move(1, 1)
            if case == 'scene':
                self.goto(Next())
                close_window()
            elif case == 'present':
                # Tk runs idle handlers while flushing the new drawing.
                root.after_idle(close_window)
            elif case == 'exit':
                screen.exit()
            elif case == 'animation':
                self.image.next()

        def stop(self):
            size = screen.width(), screen.height()
            self.box.remove()
            stops.append((self, size))

    scene = Drawing()
    screen.scene(scene)
    click = InputEvent('mousedown', (10, 20), 1, None)
    try:
        if case == 'loop':
            root.after(40, close_window)
            screen.loop()
        elif case == 'destroy':
            root.after(40, root.destroy)
            screen.loop()
        elif case == 'present':
            screen.update()
        elif case == 'exit':
            screen.loop()
        elif case in ('alert', 'prompt'):
            root.after(50, close_window)
            getattr(screen, case)('Closing automatically')
        elif case == 'repeat':
            # A resize can invalidate the cache just before shutdown.
            backend._canvas_size = None
            backend.close()
            backend.close()
            screen.update()
        else:
            if case == 'animation':
                for _ in range(4):
                    screen.update()
            if case in ('queued', 'transition'):
                backend.events.extend([click, click])
            if case in ('manual', 'queued', 'animation'):
                root.after(0, close_window)
            while True:
                screen.update()
    except SystemExit as error:
        if error.code != 0 or not backend.closed or stops != [(scene, canvas_size)]:
            raise AssertionError((case, error.code, backend.closed, stops))
        if screen.scene() or scene.screen() or screen._pending_scene or screen.registry:
            raise AssertionError('shutdown left an active scene or handlers')
        if backend._scheduled_frame is not None or backend.events:
            raise AssertionError('shutdown left a pending timer or event')
        if case == 'repeat':
            for call in (screen.exit, screen.update, screen.loop, screen.listen,
                         lambda: screen.color(Color('red')), lambda: screen.prompt('Closed')):
                try:
                    call()
                except SystemExit as repeated:
                    if repeated.code != 0:
                        raise
                else:
                    raise AssertionError('closed screen resumed execution')
        raise
    raise AssertionError('continued after window closure')


if __name__ == '__main__':
    exercise(sys.argv[1])
