import unittest
from unittest import mock
from itertools import count

from pydraw import (Color, CompoundObject, CustomPolygon, Image, InvalidArgumentError, Line, Location,
                    Oval, Pen, Polygon, PydrawError, Rectangle, RoundedRectangle, Scene, Screen,
                    Text, Triangle)
from pydraw.backends.recording import RecordingBackend, RecordingRuntime
from pydraw.backends.tk import TkBackend
from pydraw.events import InputEvent
from pydraw.render import (EllipseNode, ImageNode, PolygonNode, PolylineNode,
                           RenderBatch, RenderQueue, TextNode)
from pydraw.runtime import ScreenConfig


def node(render_id, x=0):
    return PolylineNode(
        render_id,
        ((x, 0), (x + 10, 10)),
        (0, 0, 0),
        1,
        None,
        True,
        'butt',
        False,
    )


class RenderQueueTest(unittest.TestCase):

    def test_retry_rebuilds_moves_and_preserves_stacking_and_later_edits(self):
        queue = RenderQueue()
        state = {1: 0, 2: 0, 3: 0}
        ids = tuple(queue.register(lambda i=i: node(i, state[i])) for i in state)
        queue.take()
        state[1] = 5
        queue.translate_group(object(), ids[:1], 5, 0)
        queue.front(1)
        queue.back(2)
        queue.remove(3)
        queue.retry(queue.take())
        state[1] = 10
        retry = queue.take()
        self.assertEqual(retry, RenderBatch((node(1, 10),), (3,), (1,), (2,)))
        self.assertTrue(queue.take().empty())

    def test_multiple_invalidations_produce_one_latest_node(self):
        queue = RenderQueue()
        state = {'x': 0}
        source = mock.Mock(side_effect=lambda: node(render_id, state['x']))
        render_id = queue.register(source)

        state['x'] = 20
        queue.invalidate(render_id)
        queue.invalidate(render_id)
        batch = queue.take()

        source.assert_called_once_with()
        self.assertEqual(batch.upserts, (node(render_id, 20),))
        self.assertTrue(queue.take().empty())

    def test_remove_cancels_pending_upsert(self):
        queue = RenderQueue()
        source = mock.Mock()
        render_id = queue.register(source)

        queue.remove(render_id)
        batch = queue.take()

        source.assert_not_called()
        self.assertEqual(batch.upserts, ())
        self.assertEqual(batch.removals, (render_id,))

    def test_group_translation_skips_dirty_and_removed_nodes(self):
        queue = RenderQueue()
        state = {1: 0, 2: 0, 3: 0}
        ids = tuple(queue.register(lambda render_id=render_id: node(render_id, state[render_id]))
                    for render_id in state)
        queue.take()
        owner = object()
        queue.translate_group(owner, ids, 5, 0)
        state[2] = 5
        queue.invalidate(2)
        queue.remove(3)

        batch = queue.take()

        self.assertEqual(batch.translations, ((owner, (1,), 5, 0),))
        self.assertEqual(batch.upserts, (node(2, 5),))
        self.assertEqual(batch.removals, (3,))


class RecordingBackendTest(unittest.TestCase):

    def test_collects_and_drains_neutral_input_events(self):
        backend = RecordingBackend(ScreenConfig(320, 200, 'recording'))
        event = InputEvent('mousedown', (20, 30), 1, None)

        backend.listen()
        backend.events.append(event)

        self.assertTrue(backend.listening)
        self.assertEqual(backend.poll_events(), (event,))
        self.assertEqual(backend.poll_events(), ())

    def test_records_platform_services(self):
        backend = RecordingBackend(ScreenConfig(320, 200, 'recording'))

        backend.set_background_image('background.png')
        backend.resize(640, 480)
        backend.set_fullscreen(True)

        self.assertEqual(backend.background_image, 'background.png')
        self.assertEqual(backend.canvas_size(), (640, 480))
        self.assertEqual(backend.window_size(), (640, 480))
        self.assertTrue(backend.fullscreen)
        self.assertTrue(backend.alert('text', 'title', 'yes', 'no'))
        self.assertIsNone(backend.prompt('text', 'title'))
        self.assertEqual(backend.grab('frame.png'), 'frame.png')

    def test_applies_updates_removals_and_ordering(self):
        backend = RecordingBackend(ScreenConfig(320, 200, 'recording'))
        first = node(1)
        second = node(2, 20)
        backend.present(RenderBatch((first, second), (), (), ()))
        backend.present(RenderBatch((node(1, 40),), (), (1,), ()))

        self.assertEqual(tuple(backend.nodes), (2, 1))
        self.assertEqual(backend.nodes[1], node(1, 40))

        backend.present(RenderBatch((), (2,), (), ()))
        self.assertEqual(tuple(backend.nodes), (1,))

    def test_records_polygon_and_semantic_ellipse_nodes(self):
        backend = RecordingBackend(ScreenConfig(320, 200, 'recording'))
        polygon = PolygonNode(
            1,
            ((10, 10), (30, 10), (20, 30)),
            (255, 0, 0),
            None,
            1,
            True,
        )
        ellipse = EllipseNode(
            2,
            (80, 60),
            20,
            10,
            45,
            ((80, 50), (90, 60), (80, 70), (70, 60)),
            False,
            (0, 0, 255),
            (0, 0, 0),
            2,
            True,
        )

        backend.present(RenderBatch((polygon, ellipse), (), (), ()))

        self.assertEqual(backend.nodes[1], polygon)
        self.assertEqual(backend.nodes[2], ellipse)

    def test_records_text_and_screen_configuration(self):
        backend = RecordingBackend(ScreenConfig(320, 200, 'recording'))
        node = TextNode(
            1,
            (10, 20),
            'hello',
            (0, 0, 0),
            'Arial',
            16,
            'left',
            False,
            False,
            False,
            False,
            0,
            True,
        )

        backend.set_title('updated')
        backend.set_background((20, 30, 40))
        backend.present(RenderBatch((node,), (), (), ()))

        self.assertEqual(backend.title, 'updated')
        self.assertEqual(backend.background, (20, 30, 40))
        self.assertEqual(backend.nodes[1], node)
        self.assertEqual(
            backend.measure_text('abc\nde', 'Arial', 10, False, False),
            (18.0, 10),
        )

    def test_records_semantic_image_node(self):
        backend = RecordingBackend(ScreenConfig(320, 200, 'recording'))
        node = ImageNode(
            1,
            'sprite.png',
            (20, 30),
            40,
            50,
            15,
            (255, 0, 0),
            100,
            None,
            False,
            True,
            False,
            2,
            True,
        )

        backend.present(RenderBatch((node,), (), (), ()))

        self.assertEqual(backend.nodes[1], node)


class ScreenRenderingTest(unittest.TestCase):

    def setUp(self):
        with mock.patch('pydraw.screen._default_runtime', return_value=RecordingRuntime()):
            self.screen = Screen(320, 200)
        self.backend = self.screen._backend

    def test_signed_rectangle_keeps_anchor_and_encloses_the_drawn_area(self):
        box = Rectangle(self.screen, 10, 10, -50, -50)
        self.screen.update()
        self.assertEqual(self.backend.nodes[box._render_id].points,
                         ((10, 10), (-40, 10), (-40, -40), (10, -40)))
        self.assertEqual(box.location(), (10, 10))
        self.assertEqual(box.transform(), (-50, -50, 0))
        self.assertEqual(box.bounds(), (Location(-40, -40), 50, 50))
        self.assertTrue(box.contains(-10, -10))
        self.assertFalse(box.contains(20, 20))
        box.center(100, 80)
        self.assertEqual(box.location(), (125, 105))
        self.assertEqual(box.bounds(), (Location(75, 55), 50, 50))

    def test_location_distance_to_shape_uses_its_position(self):
        shape = Rectangle(self.screen, 3, 4, 10, 20)
        self.assertEqual(Location(0, 0).distance(shape), 5)

    def test_signed_shapes_support_hits_collisions_and_group_bounds(self):
        s = self.screen
        for w, h in ((-80, 60), (80, -60), (-80, -60)):
            x, y = 110 - w / 2, 100 - h / 2
            inside = Rectangle(s, 109, 99, 2, 2)
            outside = Rectangle(s, 200, 180, 5, 5)
            line = Line(s, 107, 101, 113, 101)
            custom = CustomPolygon(s, [(x, y), (x + 80, y), (x + 80, y + 60), (x, y + 60)])
            custom.transform((w, h, 0))
            for shape in (Rectangle(s, x, y, w, h), Triangle(s, x, y, w, h),
                          Oval(s, x, y, w, h), RoundedRectangle(s, x, y, w, h),
                          Polygon(s, 5, x, y, w, h), custom, Image(s, 'box.png', x, y, w, h)):
                group = CompoundObject(shape)
                for angle in (0, 37):
                    with self.subTest(shape=type(shape), width=w, height=h, angle=angle):
                        shape.rotation(angle)
                        self.assertEqual(shape.center(), (110, 100))
                        self.assertTrue(shape.contains((110, 100)))
                        self.assertTrue(group.contains(Location(110, 100)))
                        self.assertFalse(shape.contains(200, 180))
                        self.assertTrue(shape.overlaps(inside))
                        self.assertTrue(inside.overlaps(shape))
                        self.assertFalse(shape.overlaps(outside))
                        self.assertTrue(line.intersects(shape))
                        self.assertEqual(shape.bounds(), (group.location(), group.width(), group.height()))
                        self.assertEqual(shape.clone().transform(), (w, h, angle))

    def test_drag_through_zero_and_reflect_asymmetric_geometry(self):
        s = self.screen
        triangle = Triangle(s, 100, 100, 80, 60)
        group = CompoundObject(triangle)
        self.assertFalse(triangle.contains(110, 110))
        triangle.width(0)
        triangle.height(0)
        self.assertEqual(group.width(), 0)
        self.assertFalse(triangle.contains(110, 110))
        triangle.width(-80)
        triangle.height(-60)
        self.assertTrue(triangle.contains(90, 50))
        self.assertFalse(triangle.contains(90, 90))
        self.assertEqual(group.location(), (20, 40))
        s.update()
        group.move(15, 10)
        s.update()
        self.assertTrue(triangle.contains(105, 60))
        self.assertEqual(self.backend.nodes[triangle._render_id].points,
                         tuple(map(tuple, triangle.vertices())))

    def test_signed_rounding_keeps_corners_inside_the_rectangle(self):
        s = self.screen
        for w, h in ((-80, 60), (80, -60), (-80, -60)):
            x, y = 110 - w / 2, 100 - h / 2
            shape = RoundedRectangle(s, x, y, w, h, radius=100)
            self.assertEqual(shape.bounds(), (Location(70, 70), 80, 60))
            self.assertFalse(shape.contains(71, 71))
            self.assertTrue(shape.contains(71, 100))
            shape.radius(0)
            self.assertTrue(shape.contains(71, 71))

    def test_automatic_oval_wedges_grow_with_longest_dimension_up_to_cap(self):
        for size, count in ((0, 20), (300, 20), (301, 24), (600, 32), (800, 36),
                            (1920, 52), (4000, 76), (10000, 96), (24000, 96)):
            with self.subTest(size=size):
                oval = Oval(self.screen, Location(0, 0), 80, -size)
                self.assertEqual(oval.wedges(), count)
                self.screen.update()
                node = self.backend.nodes[oval._render_id]
                self.assertFalse(node.render_as_polygon)
                self.assertEqual(len(node.points), count)
                for (x, y), (u, v) in zip(node.points[::count // 4],
                                          ((80, -size / 2), (40, 0), (0, -size / 2), (40, -size))):
                    self.assertAlmostEqual(x, u)
                    self.assertAlmostEqual(y, v)

    def test_oval_resizing_adjusts_only_automatic_wedges(self):
        oval = Oval(self.screen, 0, 0, 300, 300)
        oval.width(301)
        self.assertEqual(oval.wedges(), 24)
        oval.height(-10000)
        self.assertEqual(len(oval.slices()), 96)
        oval.transform((100, 50, 30))
        self.assertEqual(oval.wedges(), 20)
        oval.wedges(137)
        oval.width(-4000)
        clone = oval.clone()
        clone.transform((50, 50, 0))
        for shape in (oval, clone):
            self.assertEqual(shape.wedges(), 137)
            self.assertEqual(len(shape.vertices()), 137)
            self.assertTrue(shape._render_node().render_as_polygon)

    def test_mirrored_ovals_use_the_same_default_wedges(self):
        self.assertEqual(Oval(self.screen, 0, 0, -80, 60).wedges(), 20)
        original = Oval(self.screen, 0, 0, 800, 200)
        for sx, sy in ((-1, 1), (1, -1), (-1, -1)):
            with self.subTest(sx=sx, sy=sy):
                oval = Oval(self.screen, 0, 0, sx * 800, sy * 200)
                self.assertEqual(oval.wedges(), original.wedges())
                self.assertEqual(len(oval.slices()), original.wedges())
                self.assertTrue(oval.contains(sx * 400, sy * 100))
                for point, reflected in zip(original.vertices(), oval.vertices()):
                    self.assertAlmostEqual(reflected.x(), sx * point.x())
                    self.assertAlmostEqual(reflected.y(), sy * point.y())

    def test_signed_oval_keeps_custom_slices(self):
        oval = Oval(self.screen, 0, 0, -800, 200)
        oval.wedges(31)
        oval.transform((800, -200, 30))
        self.assertEqual(len(oval.slices()), 31)

    def test_shape_clones_preserve_style_and_geometry(self):
        s = self.screen
        shapes = (Rectangle(s, 0, 0, 30, 40), Triangle(s, 0, 0, 30, 40),
                  Oval(s, 0, 0, 30, 40), Polygon(s, 5, 0, 0, 30, 40),
                  CustomPolygon(s, [(0, 0), (30, 0), (30, 40)]),
                  RoundedRectangle(s, 0, 0, 30, 40, radius=7))
        for shape in shapes:
            with self.subTest(shape=type(shape)):
                shape.border(Color('blue'), width=4.5, fill=False)
                shape.rotation(12.5)
                shape.visible(False)
                if isinstance(shape, Oval):
                    shape.wedges(37)
                clone = shape.clone()
                s.update()
                original = self.backend.nodes[shape._render_id]
                copy = self.backend.nodes[clone._render_id]
                self.assertEqual(original, copy._replace(id=original.id))
                self.assertEqual(clone.border_width(), 4.5)
                clone.border_width(2)
                self.assertEqual(shape.border_width(), 4.5)
                if isinstance(shape, Oval):
                    self.assertEqual(clone.wedges(), 37)
                    clone.wedges(21)
                    self.assertEqual(shape.wedges(), 37)

    def test_resized_oval_clone_keeps_automatic_sampling(self):
        oval = Oval(self.screen, 0, 0, 30, 40)
        oval.width(800)
        clone = oval.clone()
        self.assertEqual(clone.wedges(), oval.wedges())
        self.assertFalse(clone._render_node().render_as_polygon)
        self.assertEqual(clone.vertices(), oval.vertices())

    def test_single_dimension_image_handles_zero_intrinsic_size(self):
        by_width = Image(self.screen, 'sprite.png', width=50)
        self.assertEqual((by_width.width(), by_width.height()), (50, 0))
        by_height = Image(self.screen, 'sprite.png', height=40)
        self.assertEqual((by_height.width(), by_height.height()), (0, 40))

    def test_frame_validation_precedes_mutation_and_rendering(self):
        image = Image(self.screen, 'animation.gif', 0, 0, 40, 30)
        with self.assertRaisesRegex(PydrawError, 'load'):
            image.frame(0)
        self.assertEqual(image.frame(), -1)
        with mock.patch.object(self.backend, 'image_frames', return_value=3):
            image.load()
        self.assertEqual(image.frame(2), 2)
        self.screen.update()
        for index in (-1, 3, 99, 1.0, True, '1'):
            with self.subTest(index=index):
                with self.assertRaises(InvalidArgumentError):
                    image.frame(index)
                self.assertEqual(image.frame(), 2)
                self.screen.update()
                self.assertTrue(self.backend.batches[-1].empty())
        image.next()
        self.assertEqual(image.frame(), 0)

    def test_only_explicit_background_changes_replace_a_picture(self):
        s = self.screen
        s.color(Color('red'))
        s.picture('example.png')
        s.clear()
        s.reset()
        s.scene(Scene())
        self.assertEqual(s.color(), Color('red'))
        self.assertEqual(self.backend.background_image, 'example.png')
        with self.assertRaises(InvalidArgumentError):
            s.color(Color.NONE)
        self.assertEqual(self.backend.background_image, 'example.png')
        s.color(s.color())
        self.assertIsNone(self.backend.background_image)
        self.assertEqual(self.backend.background, (255, 0, 0))

    def test_required_colors_reject_none_before_registration_or_mutation(self):
        s = self.screen
        for create in (lambda: Text(s, 'test', 0, 0, Color.NONE),
                       lambda: Line(s, (0, 0), (1, 1), Color.NONE),
                       lambda: Pen(s, 0, 0, Color.NONE)):
            with self.assertRaisesRegex(InvalidArgumentError, 'Color.NONE'):
                create()
        self.assertEqual(s.objects(), ())
        box = Rectangle(s, 0, 0, 10, 10, Color.NONE)
        with self.assertRaises(InvalidArgumentError):
            box.pen(Color.NONE)
        self.assertIsNone(box._pen)
        pen = box.pen()
        box.move(5, 5)
        for obj in (s, pen, Line(s, 0, 0, 10, 10), Text(s, 'test', 0, 0)):
            previous = obj.color()
            with self.subTest(obj=type(obj)), self.assertRaises(InvalidArgumentError):
                obj.color(Color.NONE.clone())
            self.assertEqual(obj.color(), previous)
        s.update()
        self.assertIsNone(self.backend.nodes[box._render_id].fill)
        self.assertEqual(len(self.backend.nodes), 4)

    def test_failed_background_change_preserves_color(self):
        self.screen.color(Color('blue'))
        with mock.patch.object(self.backend, 'set_background', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.screen.color(Color('red'))
        self.assertEqual(self.screen.color(), Color('blue'))
        self.screen.reset()
        self.assertEqual(self.backend.background, (0, 0, 255))

    def test_failed_title_change_preserves_previous_title(self):
        self.screen.title('Original')
        with mock.patch.object(self.backend, 'set_title', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.screen.title('Broken')
        self.assertEqual(self.screen.title(), 'Original')

    def test_key_normalizes_case_and_preserves_transitive_equality(self):
        upper = Screen.Key('Left')
        lower = Screen.Key('left')
        self.assertEqual(str(upper), 'left')
        self.assertEqual(upper.key(), 'left')
        self.assertEqual(upper, lower)
        self.assertEqual(upper, 'LEFT')
        self.assertEqual('Left', upper)
        self.assertNotEqual(upper, 'right')
        with self.assertRaises(TypeError):
            hash(upper)
        for bad in (None, 1, ['left']):
            with self.subTest(bad=bad), self.assertRaises(InvalidArgumentError):
                Screen.Key(bad)

    def test_pointer_dispatch_caches_signature_until_handler_changes(self):
        import inspect

        received = []

        class UnhashableHandler:
            __hash__ = None

            def __call__(self, location, button):
                received.append((location, button))

        handler = UnhashableHandler()
        self.screen.registry['mousedrag'] = handler
        with mock.patch('pydraw.screen.inspect.signature', wraps=inspect.signature) as sig:
            for x in (10, 20, 30):
                self.screen._mousedrag(1, Location(x, 5))
            self.assertEqual(sig.call_count, 1)

            # Replacing the handler invalidates the cached dispatch mode.
            self.screen.registry['mousedrag'] = lambda location: received.append(location)
            self.screen._mousedrag(1, Location(40, 5))
            self.screen._mousedrag(1, Location(50, 5))
            self.assertEqual(sig.call_count, 2)

        self.assertEqual(received, [
            (Location(10, 5), 1), (Location(20, 5), 1), (Location(30, 5), 1),
            Location(40, 5), Location(50, 5),
        ])
        self.screen.reset()
        self.assertEqual(self.screen._pointer_cache, {})

    def test_line_rotate_and_rotation_reject_invalid_angles_and_bool_point(self):
        line = Line(self.screen, 0, 0, 10, 0)
        before = line.location()
        for bad_angle in ('90', True, None, (45,)):
            with self.subTest(bad_angle=bad_angle):
                with self.assertRaises(InvalidArgumentError):
                    line.rotate(bad_angle)
                if bad_angle is not None:
                    with self.assertRaises(InvalidArgumentError):
                        line.rotation(bad_angle)
                self.assertEqual(line.location(), before)
        for bad_point in (True, False, 1.0, '1', 0, 3):
            with self.subTest(bad_point=bad_point):
                with self.assertRaises(InvalidArgumentError):
                    line.rotate(90, point=bad_point)
                self.assertEqual(line.location(), before)

    def test_center_rejects_extra_positional_arguments(self):
        shapes = (
            Rectangle(self.screen, 10, 20, 40, 30),
            Image(self.screen, 'sprite.png', 10, 20, 40, 30),
            Text(self.screen, 'hello', 10, 20),
        )
        for shape in shapes:
            before = shape.location().clone()
            for args in ((Location(50, 60), 99), ((50, 60), (70, 80)), (10, 20, 30)):
                with self.subTest(shape=type(shape).__name__, args=args):
                    with self.assertRaises(InvalidArgumentError):
                        shape.center(*args)
                    self.assertEqual(shape.location(), before)

    def test_custom_polygon_and_text_wrap_rotation_consistently(self):
        poly = CustomPolygon(self.screen, [(0, 0), (20, 0), (10, 20)])
        text = Text(self.screen, 'hello', 10, 20)
        for obj in (poly, text):
            with self.subTest(obj=type(obj).__name__):
                self.assertEqual(obj.rotation(-10), 350)
                self.assertEqual(obj.rotation(), 350)
                obj.rotate(25)
                self.assertEqual(obj.rotation(), 15)
                self.assertEqual(obj.rotation(735), 15)
                self.assertEqual(obj.transform()[2], 15)

    def test_screen_add_rejects_non_objects_and_foreign_screen_objects(self):
        with mock.patch('pydraw.screen._default_runtime', return_value=RecordingRuntime()):
            other = Screen(320, 200)
        foreign = Rectangle(other, 0, 0, 10, 10)
        foreign.remove()
        group = CompoundObject(Rectangle(self.screen, 0, 0, 10, 10))
        before = self.screen.objects()

        for candidate in (None, 42, 'box', foreign, group):
            with self.subTest(candidate=candidate):
                with self.assertRaises(InvalidArgumentError):
                    self.screen.add(candidate)
                self.assertEqual(self.screen.objects(), before)

    def test_brush_input_draws_separate_strokes_from_each_click(self):
        brush = Pen(self.screen, 0, 0, Color('blue'), width=5)

        def mousedown(location, button):
            if button == 1:
                brush.moveto(location)
                brush.start()

        def mousedrag(location, button):
            if button == 1:
                brush.moveto(location)

        def mouseup(location, button):
            if button == 1:
                brush.stop()

        self.screen.registry.update(mousedown=mousedown, mousedrag=mousedrag, mouseup=mouseup)
        for x in (10, 90):
            self.backend.events.extend([
                InputEvent('mousedown', (x, 20), 1, None),
                InputEvent('mousedrag', (x, 50), 1, None),
                InputEvent('mouseup', (x, 50), 1, None),
            ])
            self.screen.update()
        self.assertEqual([n.points for n in self.backend.nodes.values()],
                         [((10, 20), (10, 50)), ((90, 20), (90, 50))])

    def test_paused_pen_moves_without_creating_or_changing_strokes(self):
        pen = Pen(self.screen, 1, 2)
        self.assertEqual(pen.move(3, 4), Location(4, 6))
        self.assertEqual(pen.moveto(y=9), Location(4, 9))
        self.screen.update()
        self.assertFalse(self.backend.nodes)
        pen.start()
        pen.move(1, 1)
        pen.stop()
        self.screen.update()
        pen.moveto(20, 30)
        self.screen.update()
        self.assertTrue(self.backend.batches[-1].empty())
        pen.clear()
        self.assertEqual(pen.move(dx=5), Location(25, 30))
        pen.moveto((40, 50))
        pen.start()
        pen.move(1, 1)
        self.screen.update()
        self.assertEqual([n.points for n in self.backend.nodes.values()], [((40, 50), (41, 51))])

    def test_resuming_object_pen_after_moving_starts_at_current_position(self):
        box = Rectangle(self.screen, 0, 0, 20, 20)
        pen = box.pen()
        box.move(50, 0)
        box.pen_stop()
        box.move(50, 0)
        box.pen()
        box.move(10, 0)
        self.screen.update()
        self.assertEqual([n.points for n in self.backend.nodes.values() if isinstance(n, PolylineNode)],
                         [((10, 10), (60, 10)), ((110, 10), (120, 10))])
        self.assertEqual(pen.coordinates(), [Location(110, 10), Location(120, 10)])

        # Removing an object stops and clears its trail; re-adding after a move
        # must also resume from the object's new position.
        box.remove()
        box.moveto(200, 100)
        self.screen.add(box)
        box.pen()
        box.move(0, 15)
        self.screen.update()
        self.assertEqual([n.points for n in self.backend.nodes.values() if isinstance(n, PolylineNode)],
                         [((210, 110), (210, 125))])

    def test_cleanup_removes_active_and_completed_strokes(self):
        s = self.screen
        for action in (s.clear, s.reset, lambda: s.scene(Scene())):
            with self.subTest(action=action):
                s.scene(Scene())
                obj = Rectangle(s, 0, 0, 10, 10)
                pens = (obj.pen(), Pen(s, 0, 0))
                for pen in pens:
                    pen.start()
                    pen.move(5, 5)
                    pen.stop()
                    pen.start()
                    pen.move(10, 10)
                s.update()
                self.assertEqual(len(self.backend.nodes), 5)
                action()
                s.update()
                self.assertFalse(self.backend.nodes)
                self.assertFalse(s._render_queue._sources)
                self.assertFalse(s._pens)
                for pen in pens:
                    self.assertFalse(pen.drawing())
                    self.assertEqual(pen.coordinates(), [])

    def test_failed_scene_start_cancels_pending_strokes(self):
        class Broken(Scene):
            def start(self):
                pen = Pen(self.screen(), 0, 0)
                pen.start()
                pen.move(10, 10)
                raise RuntimeError('startup failed')

        with self.assertRaisesRegex(RuntimeError, 'startup failed'):
            self.screen.scene(Broken())
        self.screen.update()
        self.assertFalse(self.backend.nodes)
        self.assertFalse(self.screen._render_queue._sources)

    def test_on_close_validates_deduplicates_and_removes_hooks(self):
        for bad in (None, 42, 'close'):
            with self.subTest(bad=bad), self.assertRaises(InvalidArgumentError):
                self.screen.on_close(bad)

        calls = []
        keep = lambda: calls.append('keep')
        removed = lambda: calls.append('removed')
        unregistered = lambda: calls.append('unregistered')

        self.screen.on_close(keep)
        self.screen.on_close(keep)
        self.screen.on_close(removed)
        self.screen.remove_close_hook(removed)
        self.screen.remove_close_hook(unregistered)

        with self.assertRaises(SystemExit) as exited:
            self.screen.exit()
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(calls, ['keep'])

    def test_close_hooks_run_on_backend_close_during_update_and_loop(self):
        from pydraw.runtime import BackendTerminated

        # Closing during update() via a frame hook.
        update_calls = []
        self.screen.on_close(lambda: update_calls.append('update'))
        self.screen.on_frame(lambda: setattr(self.backend, 'closed', True))
        with self.assertRaises(SystemExit) as exited:
            self.screen.update()
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(update_calls, ['update'])

        # Closing during loop() via BackendTerminated.
        with mock.patch('pydraw.screen._default_runtime', return_value=RecordingRuntime()):
            loop_screen = Screen(320, 200)
        loop_calls = []
        loop_screen.on_close(lambda: loop_calls.append('loop'))
        with mock.patch.object(loop_screen._backend, 'run', side_effect=BackendTerminated):
            with self.assertRaises(SystemExit) as exited:
                loop_screen.loop()
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(loop_calls, ['loop'])
        self.assertTrue(loop_screen._backend.closed)

    def test_exit_orders_scene_stop_before_close_hooks_and_backend_close(self):
        events = []

        class TrackedScene(Scene):
            def stop(self):
                events.append('scene.stop')

        self.screen.scene(TrackedScene())
        self.screen.on_close(lambda: events.append('hook1'))
        self.screen.on_close(lambda: events.append('hook2'))
        original_close = self.backend.close

        def tracked_close():
            events.append('backend.close')
            original_close()

        with mock.patch.object(self.backend, 'close', side_effect=tracked_close):
            with self.assertRaises(SystemExit) as exited:
                self.screen.exit()
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(events, ['scene.stop', 'hook1', 'hook2', 'backend.close'])
        self.assertTrue(self.backend.closed)

    def test_close_hooks_and_backend_close_still_run_when_hook_or_scene_stop_raises(self):
        events = []

        def first():
            events.append('first')
            raise RuntimeError('first hook failed')

        def second():
            events.append('second')

        def third():
            events.append('third')
            raise ValueError('third hook failed')

        self.screen.on_close(first)
        self.screen.on_close(second)
        self.screen.on_close(third)
        original_close = self.backend.close

        def tracked_close():
            events.append('backend.close')
            original_close()

        with mock.patch.object(self.backend, 'close', side_effect=tracked_close):
            with self.assertRaisesRegex(RuntimeError, 'first hook failed'):
                self.screen.exit()
        self.assertEqual(events, ['first', 'second', 'third', 'backend.close'])
        self.assertTrue(self.backend.closed)

        # Scene.stop() failure still runs close hooks and closes the backend.
        with mock.patch('pydraw.screen._default_runtime', return_value=RecordingRuntime()):
            screen = Screen(320, 200)
        stop_events = []

        class FailingStopScene(Scene):
            def stop(self):
                stop_events.append('scene.stop')
                raise RuntimeError('stop failed')

        screen.scene(FailingStopScene())
        screen.on_close(lambda: stop_events.append('hook'))
        orig = screen._backend.close
        with mock.patch.object(screen._backend, 'close', side_effect=lambda: (stop_events.append('backend.close'), orig())):
            with self.assertRaisesRegex(RuntimeError, 'stop failed'):
                screen.exit()
        self.assertEqual(stop_events, ['scene.stop', 'hook', 'backend.close'])
        self.assertTrue(screen._backend.closed)

    def test_close_hook_removing_hook_during_exit_and_running_at_most_once(self):
        events = []

        def first():
            events.append('first')
            self.screen.remove_close_hook(first)
            self.screen.remove_close_hook(second)

        def second():
            events.append('second')

        self.screen.on_close(first)
        self.screen.on_close(second)

        with self.assertRaises(SystemExit) as exited:
            self.screen.exit()
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(events, ['first', 'second'])

        # Calling exit() again does not re-run previously registered hooks.
        with self.assertRaises(SystemExit) as exited:
            self.screen.exit()
        self.assertEqual(exited.exception.code, 0)
        self.assertEqual(events, ['first', 'second'])


class TkGroupTranslationTest(unittest.TestCase):

    def test_reuses_tag_and_refreshes_membership(self):
        class Group:
            pass

        backend = object.__new__(TkBackend)
        backend.canvas = mock.Mock()
        backend.items = {1: 11, 2: 22}
        backend._group_tags = {}
        backend._expired_groups = []
        backend._next_group_tag = count()
        owner = Group()

        backend._translate_group(owner, (1, 2), 5, 0)
        backend._translate_group(owner, (1, 2), -5, 0)
        self.assertEqual(backend.canvas.addtag_withtag.call_count, 2)
        self.assertEqual(backend.canvas.move.call_count, 2)
        backend.canvas.move.assert_called_with('pydraw_compound_0', -5, 0)

        backend.items = {1: 11, 3: 33}
        backend._translate_group(owner, (1, 3), 2, 0)
        backend.canvas.dtag.assert_called_once_with(22, 'pydraw_compound_0')
        backend.canvas.addtag_withtag.assert_called_with('pydraw_compound_0', 33)


class TkImageErrorTest(unittest.TestCase):

    def test_corrupt_and_oversized_non_native_images_raise_pydraw_errors(self):
        import importlib.util
        from pathlib import Path
        from tempfile import TemporaryDirectory

        if not importlib.util.find_spec('PIL'):
            self.skipTest('Pillow not installed')

        from PIL import Image as PILImage
        from pydraw.errors import UnsupportedError

        backend = object.__new__(TkBackend)
        backend.source_images = {}

        with TemporaryDirectory() as directory:
            bad = Path(directory) / 'broken.jpg'
            bad.write_bytes(b'not a jpeg')

            with self.assertRaises(InvalidArgumentError) as err:
                backend.measure_image(str(bad))
            self.assertIn(str(bad), str(err.exception))

            with self.assertRaises(InvalidArgumentError) as err:
                backend.image_frames(str(bad))
            self.assertIn(str(bad), str(err.exception))

            good = Path(directory) / 'ok.jpg'
            PILImage.new('RGB', (12, 8), 'red').save(good)
            with mock.patch.object(PILImage, 'MAX_IMAGE_PIXELS', 1):
                with self.assertRaisesRegex(UnsupportedError, 'size limit'):
                    backend.measure_image(str(good))

            # Truncated JPEG can still expose a header to measure_image and fail during decode.
            good.write_bytes(good.read_bytes()[:-8])
            node = ImageNode(
                1, str(good), (0, 0), 24, 16, 0, None, 123, None, True, False, False, -1, True
            )
            with self.assertRaises(InvalidArgumentError) as err:
                backend._build_image(node)
            self.assertIn(str(good), str(err.exception))


class VerifyTypeTest(unittest.TestCase):

    def test_verify_type_requires_explicit_none_allowance(self):
        from pydraw import verify, verify_type

        self.assertFalse(verify_type(None, int))
        self.assertFalse(verify_type(None, (int, float)))
        self.assertFalse(verify_type(True, int))
        self.assertTrue(verify_type(None, None))
        self.assertTrue(verify_type(None, type(None)))
        self.assertTrue(verify_type(None, (int, None)))
        self.assertTrue(verify_type(None, (int, type(None))))
        self.assertTrue(verify_type(5, (int, None)))

        verify(None, (int, None), 3, int)
        with self.assertRaises(InvalidArgumentError):
            verify(None, int)

    def test_required_parameters_reject_none_while_optional_none_defaults_work(self):
        with mock.patch('pydraw.screen._default_runtime', return_value=RecordingRuntime()):
            screen = Screen(320, 200)
            with self.assertRaises(InvalidArgumentError):
                Screen(None, 200)

        rect = Rectangle(screen, 0, 0, 20, 20, border=None)
        img = Image(screen, 'sprite.png', 0, 0, 20, 20, color=None, border=None)
        group = CompoundObject(rect)
        screen.grid(rows=None, cols=2, helpers=False)
        screen.toggle_grid(None)
        group.rotate(15, pivot=None)

        for call in (
            lambda: screen.resize(None, 100),
            lambda: screen.alert(None),
            lambda: screen.prompt(None),
            lambda: screen.grid(cellsize=None),
            lambda: screen.grid(helpers=None),
            lambda: rect.rotate(None),
            lambda: rect.transform((None, 20, 0)),
            lambda: RoundedRectangle(screen, 0, 0, 20, 20, radius=None),
            lambda: Text(screen, 'hi', 0, 0, size=None),
            lambda: img.flip(None),
            lambda: img.color(Color('red'), alpha=None),
            lambda: Line(screen, 0, 0, 10, 10, thickness=None),
            lambda: Line(screen, 0, 0, 10, 10, visible=None),
            lambda: Pen(screen, 0, 0, width=None),
            lambda: Pen(screen, 0, 0, top=None),
            lambda: group.rotate(None),
        ):
            with self.subTest(call=call), self.assertRaises(InvalidArgumentError):
                call()


class TkBoundaryErrorTest(unittest.TestCase):

    @staticmethod
    def _fake_tk_backend():
        class FakeTk:
            class TclError(Exception):
                pass

        backend = object.__new__(TkBackend)
        backend.tk = FakeTk
        backend.root = mock.Mock()
        backend.canvas = mock.Mock()
        backend.events = []
        backend.fonts = {}
        backend.closed = False
        backend.running = False
        backend._scheduled_frame = None
        backend._canvas_size = (320, 200)
        backend.width = 320
        backend.height = 200
        backend.background_item = None
        backend.background_ref = None
        return backend

    def test_tk_methods_wrap_live_tcl_errors_and_signal_closure(self):
        from pydraw.runtime import BackendTerminated

        backend = self._fake_tk_backend()
        error = backend.tk.TclError('tk boom')

        cases = (
            ('listen', backend.canvas, 'focus_force', lambda: backend.listen(), 'bind input events'),
            ('set_title', backend.root, 'title', lambda: backend.set_title('x'), 'set the window title'),
            ('set_background', backend.canvas, 'configure', lambda: backend.set_background((1, 2, 3)), 'set the background color'),
            ('clear_picture', backend.canvas, 'delete', lambda: (setattr(backend, 'background_item', 9), backend.set_background_image(None)), 'clear the background picture'),
            ('resize', backend.root, 'geometry', lambda: backend.resize(400, 300), 'resize the window'),
            ('set_fullscreen', backend.root, 'attributes', lambda: backend.set_fullscreen(True), 'change fullscreen mode'),
        )
        for name, target, attr, invoke, message in cases:
            with self.subTest(case=name):
                backend.closed = False
                setattr(target, attr, mock.Mock(side_effect=error))
                with self.assertRaisesRegex(PydrawError, message) as raised:
                    invoke()
                self.assertIs(raised.exception.__context__, error)
                self.assertTrue(raised.exception.__suppress_context__)

                backend.closed = True
                with self.assertRaises(BackendTerminated):
                    invoke()

        # measure_text wraps TclError from tkinter.font.Font
        backend.closed = False
        with mock.patch('tkinter.font.Font', side_effect=error):
            with self.assertRaisesRegex(PydrawError, 'measure text') as raised:
                backend.measure_text('hi', 'Arial', 16, False, False)
            self.assertIs(raised.exception.__context__, error)
            backend.closed = True
            with self.assertRaises(BackendTerminated):
                backend.measure_text('hi', 'Arial', 16, False, False)

    def test_resize_detects_closure_during_update_idletasks(self):
        from pydraw.runtime import BackendTerminated

        backend = self._fake_tk_backend()
        backend.root.update_idletasks.side_effect = lambda: setattr(backend, 'closed', True)
        with self.assertRaises(BackendTerminated):
            backend.resize(400, 300)

    def test_screen_exits_quietly_on_mid_call_backend_termination(self):
        from pydraw.runtime import BackendTerminated

        with mock.patch('pydraw.screen._default_runtime', return_value=RecordingRuntime()):
            screen = Screen(320, 200)

        for method, call in (
            ('set_title', lambda: screen.title('Next')),
            ('set_background', lambda: screen.color(Color('red'))),
            ('set_background_image', lambda: screen.picture('bg.png')),
            ('resize', lambda: screen.resize(400, 300)),
            ('window_size', lambda: screen.size()),
            ('grab', lambda: screen.grab('shot.png')),
            ('set_fullscreen', lambda: screen.fullscreen(True)),
            ('listen', lambda: screen.listen()),
            ('measure_text', lambda: Text(screen, 'hi', 0, 0)),
        ):
            with self.subTest(method=method):
                screen._backend.closed = False
                with mock.patch.object(screen._backend, method, side_effect=BackendTerminated):
                    with self.assertRaises(SystemExit) as exited:
                        call()
                self.assertEqual(exited.exception.code, 0)

    def test_grab_distinguishes_missing_pillow_tk_errors_closure_and_save_errors(self):
        import sys
        from pydraw.errors import UnsupportedError
        from pydraw.runtime import BackendTerminated

        backend = self._fake_tk_backend()
        backend.canvas.winfo_rootx.return_value = 10
        backend.canvas.winfo_rooty.return_value = 20

        with mock.patch.dict(sys.modules, {'PIL': None, 'PIL.ImageGrab': None}):
            with self.assertRaisesRegex(UnsupportedError, 'pip install pillow'):
                backend.grab('shot.png')

        fake_grab = mock.Mock()
        fake_pil = mock.Mock(ImageGrab=fake_grab)
        with mock.patch.dict(sys.modules, {'PIL': fake_pil, 'PIL.ImageGrab': fake_grab}):
            # Live TclError routes through _tk_failure.
            backend.canvas.winfo_rootx.side_effect = backend.tk.TclError('bad widget')
            with self.assertRaisesRegex(PydrawError, 'capture the screen'):
                backend.grab('shot.png')

            # Closed window raises BackendTerminated instead of blaming Pillow.
            backend.closed = True
            with self.assertRaises(BackendTerminated):
                backend.grab('shot.png')

            # Save OSError raises PydrawError naming the file, not UnsupportedError.
            backend.closed = False
            backend.canvas.winfo_rootx.side_effect = None
            fake_grab.grab.return_value.crop.return_value.save.side_effect = FileNotFoundError('no dir')
            with self.assertRaises(PydrawError) as raised:
                backend.grab('/missing/shot.png')
            self.assertNotIsInstance(raised.exception, UnsupportedError)
            self.assertIn('/missing/shot.png', str(raised.exception))

    def test_configure_ignores_unmapped_and_closed_events_without_querying_tk(self):
        from types import SimpleNamespace

        backend = self._fake_tk_backend()
        backend.canvas.winfo_width.side_effect = AssertionError('must not query Tk in _configure')

        backend._configure(SimpleNamespace(width=1, height=1))
        self.assertEqual(backend.canvas_size(), (320, 200))

        backend._configure(SimpleNamespace(width=640, height=480))
        self.assertEqual(backend.canvas_size(), (640, 480))

        backend.closed = True
        backend._configure(SimpleNamespace(width=100, height=100))
        self.assertEqual(backend.canvas_size(), (640, 480))

    def test_run_does_not_quit_again_after_close_and_close_tolerates_destroyed_root(self):
        backend = self._fake_tk_backend()
        callbacks = []
        quit_calls = []

        def after(delay, cb):
            callbacks.append(cb)
            return len(callbacks)

        def mainloop():
            while callbacks:
                callbacks.pop(0)()

        def destroy():
            raise backend.tk.TclError('already destroyed')

        backend.root.after.side_effect = after
        backend.root.mainloop.side_effect = mainloop
        backend.root.quit.side_effect = lambda: quit_calls.append(backend.closed)
        backend.root.destroy.side_effect = destroy

        def exit_during_step():
            backend.close()
            raise SystemExit(0)

        with self.assertRaises(SystemExit) as exited:
            backend.run(exit_during_step, 1 / 60)
        self.assertEqual(exited.exception.code, 0)
        # quit() was called once by _mark_closed(), not a second time post-destroy.
        self.assertEqual(len(quit_calls), 1)

        # A live callback error still calls quit() once to leave mainloop().
        backend.closed = False
        quit_calls.clear()
        with self.assertRaisesRegex(ValueError, 'live error'):
            backend.run(lambda: (_ for _ in ()).throw(ValueError('live error')), 1 / 60)
        self.assertEqual(quit_calls, [False])


if __name__ == '__main__':
    unittest.main()
