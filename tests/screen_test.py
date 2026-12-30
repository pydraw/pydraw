"""Integration tests for Screen state and its real Tk canvas."""

import unittest
from unittest import mock

from pydraw import Screen, Color, Location, Rectangle
from pydraw.backends.tk import TkBackend
from pydraw.errors import InvalidArgumentError, PydrawError
from pydraw.events import InputEvent
from pydraw.render import RenderBatch


class ScreenTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.screen = Screen(800, 600, 'Custom Name')

    def setUp(self) -> None:
        self.screen.reset()
        self.screen.color(Color('white'))
        self.screen.title('Custom Name')

    def test_live_tk_failures_keep_the_window_open_and_preserve_debug_details(self):
        backend = self.screen._backend
        for method, message in [('update', 'process window events'),
                                ('create_polygon', 'draw this frame')]:
            with self.subTest(method=method):
                box = Rectangle(self.screen, 0, 0, 20, 20)
                failure = backend.tk.TclError('internal detail')
                with mock.patch.object(backend.canvas, method, side_effect=failure):
                    with self.assertRaisesRegex(PydrawError, message) as raised:
                        self.screen.update()
                self.assertIs(raised.exception.__context__, failure)
                self.assertTrue(raised.exception.__suppress_context__)
                self.assertFalse(self.screen._updating)
                self.assertFalse(backend.closed)
                self.assertTrue(backend.root.winfo_exists())
                self.screen.update()
                self.assertIsNotNone(backend.item_for(box._render_id))

    def test_failed_canvas_removal_is_retried(self):
        backend = self.screen._backend
        box = Rectangle(self.screen, 0, 0, 20, 20)
        self.screen.update()
        item = backend.item_for(box._render_id)
        box.remove()
        with mock.patch.object(backend.canvas, 'delete', side_effect=backend.tk.TclError()):
            with self.assertRaises(PydrawError):
                self.screen.update()
        self.assertIn(item, backend.canvas.find_all())
        self.screen.update()
        self.assertNotIn(item, backend.canvas.find_all())

    def test_user_callback_errors_pass_through_the_tk_loop_unchanged(self):
        backend = self.screen._backend
        failure = backend.tk.TclError('from student code')

        def keydown(key):
            raise failure

        self.screen.registry['keydown'] = keydown
        backend.events.append(InputEvent('keydown', None, None, 'a'))
        timer = backend.root.after(1000, backend.root.quit)
        try:
            with self.assertRaises(backend.tk.TclError) as raised:
                self.screen.loop()
            self.assertIs(raised.exception, failure)
            self.assertFalse(backend.closed)
            self.assertIsNone(backend._scheduled_frame)
        finally:
            backend.root.after_cancel(timer)
            self.screen.registry.clear()

    def test_title_and_color_round_trip_to_tk(self):
        self.screen.title('Updated Name')
        self.screen.color(Color('red'))

        self.assertEqual(self.screen.title(), 'Updated Name')
        self.assertEqual(self.screen.color(), Color('red'))
        self.assertEqual(self.screen._backend.root.title(), 'Updated Name')
        self.assertEqual(
            self.screen._backend.canvas.winfo_rgb(
                self.screen._backend.canvas.cget('background')
            ),
            self.screen._backend.canvas.winfo_rgb('red'),
        )

    def test_platform_services_route_through_backend(self):
        with mock.patch.object(
                self.screen._backend, 'set_background_image') as picture, \
                mock.patch.object(self.screen._backend, 'resize') as resize, \
                mock.patch.object(
                    self.screen._backend, 'window_size', return_value=(810, 610)
                ) as window_size, \
                mock.patch.object(
                    self.screen._backend, 'canvas_size', return_value=(800, 600)
                ) as canvas_size, \
                mock.patch.object(
                    self.screen._backend, 'set_fullscreen', return_value=True
                ) as set_fullscreen:
            self.screen.picture('background.gif')
            self.screen.resize(640, 480)
            self.assertEqual(self.screen.size(), (810, 610))
            self.assertEqual(
                (self.screen.width(), self.screen.height()),
                (800, 600),
            )
            self.screen.fullscreen(True)
            self.assertTrue(self.screen.fullscreen())

        picture.assert_called_once_with('background.gif')
        resize.assert_called_once_with(640, 480)
        window_size.assert_called_once_with()
        self.assertEqual(canvas_size.call_count, 2)
        set_fullscreen.assert_called_once_with(True)

    def test_fullscreen_uses_backend_result(self):
        with mock.patch.object(
                self.screen._backend,
                'set_fullscreen',
                return_value=False,
        ):
            self.assertFalse(self.screen.fullscreen(True))

    def test_dialogs_and_screenshot_route_through_backend(self):
        with mock.patch.object(
                self.screen._backend, 'alert', return_value=True) as alert, \
                mock.patch.object(
                    self.screen._backend, 'prompt', return_value='Ada'
                ) as prompt, \
                mock.patch.object(self.screen._backend, 'listen') as listen, \
                mock.patch.object(
                    self.screen._backend, 'grab', return_value='frame.png'
                ) as grab:
            self.assertTrue(
                self.screen.alert('Continue?', 'Question', 'Yes', 'No')
            )
            self.assertEqual(self.screen.prompt('Name?', 'Student'), 'Ada')
            self.assertEqual(self.screen.grab('frame'), 'frame.png')

        alert.assert_called_once_with('Continue?', 'Question', 'Yes', 'No')
        prompt.assert_called_once_with('Name?', 'Student')
        listen.assert_called_once_with()
        grab.assert_called_once_with('frame.png')

    def test_uses_raw_tk_backend(self):
        self.assertIsInstance(self.screen._backend, TkBackend)

    def test_update_routes_through_backend(self):
        with mock.patch.object(
                self.screen._backend,
                'poll_events',
                wraps=self.screen._backend.poll_events) as poll_events, \
                mock.patch.object(
                    self.screen._backend,
                    'present',
                    wraps=self.screen._backend.present) as present:
            self.screen.update()

        poll_events.assert_called_once_with()
        self.assertIsInstance(present.call_args[0][0], RenderBatch)

    def test_geometry_helpers(self):
        self.assertEqual(self.screen.width(), 800)
        self.assertEqual(self.screen.height(), 600)
        self.assertEqual(self.screen.center(), Location(400, 300))
        self.assertEqual(self.screen.top_left(), Location(0, 0))
        self.assertEqual(self.screen.top_right(), Location(800, 0))
        self.assertEqual(self.screen.bottom_left(), Location(0, 600))
        self.assertEqual(self.screen.bottom_right(), Location(800, 600))

    def test_grid_divides_axes_into_exact_counts(self):
        self.screen.grid(rows=2, cols=7, helpers=False)
        lines = self.screen.gridlines()
        self.assertEqual(len(lines), 7)
        self.assertEqual(lines[0].location(), (Location(0, 300), Location(800, 300)))
        for i, line in enumerate(lines[1:], 1):
            self.assertAlmostEqual(line.pos1().x(), 800 * i / 7)
            self.assertEqual(line.pos2(), Location(line.pos1().x(), 600))
        self.screen.grid(rows=3, cellsize=(250, 50), helpers=False)
        self.assertEqual([line.pos1() for line in self.screen.gridlines()],
                         [Location(0, 200), Location(0, 400), Location(250, 0),
                          Location(500, 0), Location(750, 0)])

    def test_grid_toggle_remembers_visibility_and_empty_grid(self):
        self.screen.grid(rows=2, cols=2)
        items = self.screen.gridlines() + tuple(self.screen._helpers)
        for expected in (False, True, False):
            self.screen.toggle_grid()
            self.assertTrue(all(item.visible() == expected for item in items))
        self.screen.grid(rows=1, cols=1)
        self.screen.toggle_grid()
        self.screen.toggle_grid()
        self.assertEqual(self.screen.gridlines(), ())
        self.screen.reset()
        self.screen.toggle_grid()
        self.assertTrue(self.screen.gridlines())
        self.assertTrue(all(line.visible() for line in self.screen.gridlines()))

    def test_invalid_grid_preserves_previous_grid(self):
        self.screen.grid(rows=2, cols=2, helpers=False)
        original = self.screen.gridlines()
        for options in (dict(rows=0), dict(cols=-1), dict(rows=601), dict(cols=801),
                        dict(cellsize=(1,)), dict(cellsize=(0.5, 20)),
                        dict(cellsize=(0, 20)), dict(cellsize=(25, None)),
                        dict(cellsize=(float('inf'), 20))):
            with self.subTest(options=options):
                self.assertRaises(InvalidArgumentError, self.screen.grid, **options)
                self.assertEqual(self.screen.gridlines(), original)

    def test_grid_is_screen_decoration_not_user_object(self):
        rect = Rectangle(self.screen, 10, 10, 20, 20)
        self.screen.grid(rows=3, cols=4, helpers=False)

        self.assertGreater(len(self.screen.gridlines()), 0)
        self.assertEqual(self.screen.objects(), (rect,))

        self.screen.toggle_grid(False)
        self.assertTrue(all(not line.visible() for line in self.screen.gridlines()))
        self.screen.toggle_grid(True)
        self.assertTrue(all(line.visible() for line in self.screen.gridlines()))

        self.screen.reset()
        self.assertEqual(self.screen.gridlines(), ())
        self.assertEqual(self.screen.objects(), ())

    def test_clear_removes_only_registered_user_objects(self):
        Rectangle(self.screen, 10, 10, 20, 20)
        self.screen.grid(rows=2, cols=2, helpers=True)
        gridlines = self.screen.gridlines()
        helpers = tuple(self.screen._helpers)
        handler = lambda key: None
        self.screen.registry['keydown'] = handler

        self.screen.clear()

        self.assertEqual(self.screen.objects(), ())
        self.assertEqual(self.screen.gridlines(), gridlines)
        self.assertEqual(tuple(self.screen._helpers), helpers)
        self.assertIs(self.screen.registry['keydown'], handler)

    def test_object_lifecycle_updates_registry_and_canvas(self):
        rect = Rectangle(self.screen, self.screen.width() / 2 - 25, self.screen.height() / 2 - 25, 50, 50)

        self.assertEqual(rect.x(), 375)
        self.assertEqual(rect.y(), 275)
        self.assertIn(rect, self.screen)
        self.assertEqual(self.screen.objects(), (rect,))
        self.screen.update()
        self.assertNotEqual(
            self.screen._backend.canvas.type(
                self.screen._backend.item_for(rect._render_id)
            ),
            '',
        )

        self.screen.remove(rect)
        self.screen.update()
        self.assertNotIn(rect, self.screen)
        self.assertIsNone(self.screen._backend.item_for(rect._render_id))

        self.screen.add(rect)
        self.screen.update()
        self.assertIn(rect, self.screen)
        with self.assertRaises(PydrawError):
            self.screen.add(rect)

    def test_update_flushes_object_changes_to_canvas(self):
        rect = Rectangle(self.screen, 20, 30, 40, 50, Color('blue'))
        rect.move(15, 25)

        self.screen.update()

        self.assertEqual(rect.location(), Location(35, 55))
        item = self.screen._backend.item_for(rect._render_id)
        self.assertEqual(
            self.screen._backend.canvas.winfo_rgb(
                self.screen._backend.canvas.itemcget(item, 'fill')
            ),
            self.screen._backend.canvas.winfo_rgb('blue'),
        )

    def test_reset_disables_input_before_removing_objects(self):
        rect = Rectangle(self.screen, 10, 10, 20, 20)
        events = []
        self.screen.registry['keydown'] = lambda key: events.append(key)
        original_remove = rect.remove

        def remove_during_queued_input():
            self.screen._keydown('q')
            original_remove()

        rect.remove = remove_during_queued_input
        self.screen.reset()

        self.assertEqual(events, [])
        self.assertEqual(self.screen.registry, {})
        self.assertEqual(self.screen.objects(), ())

    def test_exit_disables_input_before_destroying_screen(self):
        events = []
        self.screen.registry['keydown'] = lambda key: events.append(key)

        def clear_during_queued_input():
            self.screen._keydown('q')

        with mock.patch.object(
                self.screen._backend, 'close',
                side_effect=clear_during_queued_input), \
                self.assertRaises(SystemExit):
            self.screen.exit()

        self.assertEqual(events, [])
        self.assertEqual(self.screen.registry, {})


if __name__ == '__main__':
    unittest.main()
