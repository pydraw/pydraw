"""
Integration coverage of CompoundObject - grouping objects and
moving, centering, coloring, adding/removing, z-ordering, and rotating them as a
unit.

(Rewritten from a manual sandbox script into real assertions.)
"""

import os
import random
import unittest
from unittest import mock
from pydraw import Screen, Location, Color, Rectangle, Polygon, Triangle, Image, CustomPolygon, Text, Line
from pydraw.backends.recording import RecordingRuntime
from pydraw.compound import CompoundObject
from pydraw.errors import InvalidArgumentError

IMAGES = os.path.join(os.path.dirname(__file__), '..', 'images')
PNG = os.path.join(IMAGES, 'earth.png')


class CompoundObjectTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        runtime = RecordingRuntime()
        with mock.patch('pydraw.screen._default_runtime', return_value=runtime):
            cls.screen = Screen(800, 600)

    def setUp(self) -> None:
        self.screen.clear()

    def _pair(self):
        # Origins at (0,0) and (100,0) -> centroid at (50, 0).
        a = Rectangle(self.screen, 0, 0, 20, 20)
        b = Rectangle(self.screen, 100, 0, 20, 20)
        return a, b, CompoundObject(a, b)

    def test_child_edits_refresh_bounds_before_absolute_moves(self):
        a, b, group = self._pair()
        a.move(-100, 20)
        self.assertEqual(group.location(), Location(-100, 0))
        self.assertEqual(group.center(False), Location(10, 20))
        b.width(40)
        self.assertEqual(group.width(), 240)
        a.moveto(-200, -80)
        group.moveto(5, 10)
        self.assertEqual(a.location(), Location(5, 10))
        self.assertEqual(b.location(), Location(305, 90))
        self.assertEqual(group.height(), 100)

    def test_nested_bounds_follow_line_endpoint_edits(self):
        line = Line(self.screen, 0, 10, 50, 60)
        child = CompoundObject(line)
        parent = CompoundObject(child)
        line.pos1(-50, -10)
        self.assertEqual((parent.x(), parent.y()), (-50, -10))
        line.pos2(80, 100)
        parent.move(2, 3)
        self.assertEqual(parent.center(False), Location(17, 48))
        self.assertEqual(child.width(), 130)

    def test_cached_moves_and_rotation_refresh_other_groups_sharing_a_leaf(self):
        a, b, group = self._pair()
        other = CompoundObject(a)
        outer = CompoundObject(other)
        group.move(40, -20)
        self.assertEqual(outer.location(), Location(40, -20))
        group.rotate(90, Location(0, 0))
        self.assertAlmostEqual(other.x(), 0)
        self.assertAlmostEqual(outer.y(), 40)

    def test_bounds_refresh_once_for_many_edits_and_stay_cached_during_moves(self):
        a, b, group = self._pair()
        with mock.patch.object(group, '_calculate_bounds', wraps=group._calculate_bounds) as calculate:
            a.move(-10, -20)
            b.height(40)
            b.move(30, 0)
            calculate.assert_not_called()
            self.assertEqual(group.width(), 160)
            self.assertEqual(group.height(), 60)
            group.move(10, 10)
            group.move(5, 5)
            self.assertEqual(group.location(), Location(5, -5))
            calculate.assert_called_once_with()

    def test_child_stays_linked_until_its_last_alias_is_removed(self):
        a, b, group = self._pair()
        group.add(a, name='alias')
        group.remove(a)
        a.move(-10, 0)
        self.assertEqual(group.x(), -10)
        group.add(b, name='alias')
        with mock.patch.object(group, '_calculate_bounds', wraps=group._calculate_bounds) as calculate:
            a.move(-10, 0)
            self.assertEqual(group.x(), 100)
            calculate.assert_not_called()

    def test_construct_mixed_objects(self):
        poly = Polygon(self.screen, 5, 150, 50, 50, 50, Color('red'))
        tri = Triangle(self.screen, 50, 50, 50, 50)
        image = Image(self.screen, PNG, 100, 50, 50, 50)
        comp = CompoundObject(poly, tri, image)
        self.assertEqual(len(comp.objects()), 3)

    def test_requires_at_least_one_object(self):
        self.assertRaises(InvalidArgumentError, CompoundObject)

    def test_rejects_non_object(self):
        self.assertRaises(InvalidArgumentError, CompoundObject, 42)

    def test_move_translates_all_children(self):
        a, b, comp = self._pair()
        comp.move(5, 5)
        self.assertEqual(a.location(), Location(5, 5))
        self.assertEqual(b.location(), Location(105, 5))

    def test_move_updates_tracked_bounds(self):
        # Regression: bounds used to be shifted once per child, multiplying the
        # delta. The bounding-box center must move by exactly the delta.
        a, b, comp = self._pair()
        # Bounding box spans the children's full extent: (0,0)-(120,20), center (60,10).
        self.assertEqual(comp.center(centroid=False), Location(60, 10))
        comp.move(5, 5)
        self.assertEqual(comp.center(centroid=False), Location(65, 15))

    def test_move_uses_one_render_translation_after_initial_frame(self):
        a, b, comp = self._pair()
        self.screen.update()
        backend = self.screen._backend
        previous_a = backend.nodes[a._render_id]

        comp.move(5, 7)
        self.screen.update()

        batch = backend.batches[-1]
        self.assertEqual(batch.upserts, ())
        self.assertEqual(batch.translations, ((comp, (a._render_id, b._render_id), 5, 7),))
        self.assertEqual(backend.nodes[a._render_id].points,
                         tuple((x + 5, y + 7) for x, y in previous_a.points))

    def test_dirty_child_is_upserted_once_after_group_move(self):
        a, b, comp = self._pair()
        self.screen.update()

        comp.move(5, 0)
        a.color(Color('blue'))
        self.screen.update()

        batch = self.screen._backend.batches[-1]
        self.assertEqual(tuple(node.id for node in batch.upserts), (a._render_id,))
        self.assertEqual(batch.translations, ((comp, (b._render_id,), 5, 0),))
        self.assertEqual(self.screen._backend.nodes[a._render_id].points[0], (5, 0))
        self.assertEqual(self.screen._backend.nodes[b._render_id].points[0], (105, 0))

    def test_new_children_render_at_moved_position(self):
        a, b, comp = self._pair()
        comp.move(8, 9)
        self.screen.update()

        batch = self.screen._backend.batches[-1]
        self.assertEqual(batch.translations, ())
        self.assertEqual(self.screen._backend.nodes[a._render_id].points[0], (8, 9))
        self.assertEqual(self.screen._backend.nodes[b._render_id].points[0], (108, 9))

    def test_backend_without_translation_uses_individual_updates(self):
        a, b, comp = self._pair()
        self.screen.update()
        with mock.patch.object(self.screen._backend, 'supports_group_translation', return_value=False):
            comp.move(3, 4)
        self.screen.update()

        batch = self.screen._backend.batches[-1]
        self.assertEqual(batch.translations, ())
        self.assertEqual({node.id for node in batch.upserts}, {a._render_id, b._render_id})

    def test_nested_group_and_membership_changes(self):
        a, b, inner = self._pair()
        outer = CompoundObject(inner)
        self.screen.update()
        outer.move(3, 4)
        self.screen.update()
        self.assertEqual(inner.center(centroid=False), Location(63, 14))
        self.assertEqual(self.screen._backend.nodes[b._render_id].points[0], (103, 4))

        inner.remove(b)
        outer.move(2, 0)
        self.screen.update()
        self.assertEqual(self.screen._backend.nodes[a._render_id].points[0], (5, 4))
        self.assertEqual(self.screen._backend.nodes[b._render_id].points[0], (103, 4))

    def test_rotation_rebuilds_each_child_only_once(self):
        a, b, comp = self._pair()
        self.screen.update()
        with mock.patch.object(a, 'move', wraps=a.move) as move_a, \
                mock.patch.object(b, 'move', wraps=b.move) as move_b:
            comp.rotate(90)
        move_a.assert_not_called()
        move_b.assert_not_called()
        self.screen.update()
        batch = self.screen._backend.batches[-1]
        self.assertEqual(len(batch.upserts), 2)
        self.assertEqual(batch.translations, ())
        self._assert_at(a, 50, -50)
        self._assert_at(b, 50, 50)

    def test_moveto_translates_children_and_bounds_once(self):
        a, b, comp = self._pair()
        comp.moveto(50, 75)
        self.assertEqual(a.location(), Location(50, 75))
        self.assertEqual(b.location(), Location(150, 75))
        self.assertEqual(comp.x(), 50)
        self.assertEqual(comp.y(), 75)

    def test_center_centroid(self):
        a, b, comp = self._pair()
        # The compound centroid averages the centers around which its children
        # rotate: ((10+110)/2, (10+10)/2).
        self.assertEqual(comp.center(centroid=True), Location(60, 10))

    def test_color_applies_to_all(self):
        a, b, comp = self._pair()
        comp.color(Color('blue'))
        self.assertEqual(a.color(), Color('blue'))
        self.assertEqual(b.color(), Color('blue'))

    def test_visible_applies_to_all(self):
        a, b, comp = self._pair()
        comp.visible(False)
        self.assertFalse(a.visible())
        self.assertFalse(b.visible())
        comp.visible(True)
        self.assertTrue(a.visible())
        self.assertTrue(b.visible())
        self.assertRaises(InvalidArgumentError, comp.visible, None)

    def test_move_mixed_render_nodes(self):
        polygon = CustomPolygon(self.screen, [(0, 0), (20, 0), (10, 20)])
        text = Text(self.screen, 'test', 30, 10)
        image = Image(self.screen, PNG, 70, 10, 20, 20)
        comp = CompoundObject(polygon, text, image)
        self.screen.update()
        old_nodes = {obj._render_id: self.screen._backend.nodes[obj._render_id]
                     for obj in (polygon, text, image)}

        comp.move(4, 6)
        self.screen.update()

        batch = self.screen._backend.batches[-1]
        self.assertEqual(batch.upserts, ())
        self.assertEqual(len(batch.translations), 1)
        self.assertEqual(self.screen._backend.nodes[polygon._render_id].points[0],
                         tuple(value + delta for value, delta in zip(old_nodes[polygon._render_id].points[0], (4, 6))))
        self.assertEqual(self.screen._backend.nodes[text._render_id].position,
                         tuple(value + delta for value, delta in zip(old_nodes[text._render_id].position, (4, 6))))
        self.assertEqual(self.screen._backend.nodes[image._render_id].position,
                         tuple(value + delta for value, delta in zip(old_nodes[image._render_id].position, (4, 6))))

    def test_add_and_object_lookup(self):
        a, b, comp = self._pair()
        c = Rectangle(self.screen, 200, 200, 20, 20)
        comp.add(c, name='third')
        self.assertEqual(len(comp.objects()), 3)
        self.assertIs(comp.object('third'), c)

    def test_remove(self):
        a, b, comp = self._pair()
        removed = comp.remove(a)
        self.assertIs(removed, a)
        self.assertEqual(len(comp.objects()), 1)

    def test_removing_leftmost_child_updates_nested_bounds_before_moveto(self):
        a, b, inner = self._pair()
        outer = CompoundObject(inner)
        inner.remove(a)
        self.assertEqual(inner.width(), 20)
        self.assertEqual(outer.x(), 100)
        outer.moveto(40, 10)
        self.assertEqual(b.location(), Location(40, 10))
        self.assertEqual(a.location(), Location(0, 0))

    def test_named_replacement_and_removal_use_live_bounds(self):
        a = Rectangle(self.screen, 0, 0, 80, 40)
        b = Rectangle(self.screen, 100, 40, 40, 10, rotation=90)
        group = CompoundObject(child=a)
        group.add(b, name='child')
        self._assert_at(group, 115, 25)
        self.assertAlmostEqual(group.width(), 10)
        self.assertAlmostEqual(group.height(), 40)
        self.assertIs(group.remove(b), b)
        self.assertEqual((group.width(), group.height()), (0, 0))
        self.assertEqual(group.center(), group.location())
        group.add(a)
        self._assert_at(group, 0, 0)
        self.assertEqual(group.width(), 80)

    def test_line_bounds_and_midpoint_follow_group_transforms(self):
        line = Line(self.screen, 30, 5, 10, 15)
        group = CompoundObject(line)
        self._assert_at(group, 10, 5)
        self.assertEqual((group.width(), group.height()), (20, 10))
        group.moveto(0, 0)
        group.rotate(90, pivot=Location(0, 0))
        self._assert_at(line.pos1(), 0, 20)
        self._assert_at(line.pos2(), -10, 0)
        self._assert_at(group.center(), -5, 10)
        self._assert_at(group, -10, 0)

    def test_nested_collision_queries_and_invalid_points(self):
        a, b, inner = self._pair()
        outer = CompoundObject(inner)
        self.assertTrue(outer.contains((10, 10)))
        self.assertTrue(outer.overlaps(Rectangle(self.screen, 5, 5, 20, 20)))
        for point in (None, 'invalid', (1,), (1, 2, 3), ('x', 3)):
            with self.assertRaises(InvalidArgumentError):
                inner.contains(point)

    def test_overlap_errors_identify_the_calling_method(self):
        shape, _, group = self._pair()
        for obj, method in ((shape, 'Renderable.overlaps()'), (group, 'CompoundObject.overlaps()')):
            with self.subTest(method=method), self.assertRaises(InvalidArgumentError) as error:
                obj.overlaps(None)
            self.assertIn(method, str(error.exception))
            self.assertIn('expected a Renderable', str(error.exception))

    def test_overlap_uses_child_geometry_in_both_directions(self):
        s = self.screen
        # The probe is inside the group's bounds but in the cutout of the L.
        corner = CustomPolygon(s, [(0, 0), (50, 0), (50, 10), (10, 10), (10, 50), (0, 50)])
        group = CompoundObject(CompoundObject(corner), Rectangle(s, 100, 0, 10, 10))
        probe = Rectangle(s, 25, 25, -5, -5)
        other = CompoundObject(probe)
        for x, expected in ((25, False), (75, False), (15, True), (8, True)):
            probe.x(x)
            for target in (probe, other):
                with self.subTest(x=x, target=target):
                    self.assertEqual(group.overlaps(target), expected)
                    self.assertEqual(target.overlaps(group), expected)

    def test_empty_groups_and_lines_do_not_collide_but_hidden_shapes_do(self):
        s = self.screen
        box = Rectangle(s, 0, 0, 20, 20)
        group = CompoundObject(box)
        line = Line(s, 0, 0, 20, 20)
        other = CompoundObject(line)
        self.assertFalse(group.overlaps(other))
        self.assertFalse(other.overlaps(box))
        with self.assertRaises(InvalidArgumentError):
            group.overlaps(line)
        other.remove(line)
        self.assertFalse(other.overlaps(group))
        self.assertFalse(group.overlaps(other))
        box.visible(False)
        other.add(box)
        self.assertTrue(group.overlaps(other))
        self.assertTrue(box.overlaps(other))

    def test_collision_index_follows_nested_edits_and_membership_changes(self):
        a, b, inner = self._pair()
        outer = CompoundObject(inner, alias=a)
        probe = Rectangle(self.screen, 50, 5, 5, 5)
        target = CompoundObject(probe)
        self.assertFalse(outer.overlaps(target))
        a.width(55)
        self.assertTrue(outer.overlaps(target))
        a.width(20)
        self.assertFalse(outer.overlaps(target))
        inner.rotate(90, Location(60, 10))
        self.assertFalse(outer.overlaps(target))
        probe.moveto(55, -40)
        self.assertTrue(outer.overlaps(target))
        inner.remove(a)
        self.assertTrue(outer.overlaps(target))
        outer.remove(name='alias')
        self.assertFalse(outer.overlaps(target))
        inner.add(a)
        self.assertTrue(target.overlaps(outer))
        CompoundObject(a).move(50, 0)
        self.assertFalse(target.overlaps(outer))

    def test_fractional_moves_preserve_edge_contacts_without_filling_gaps(self):
        a = Rectangle(self.screen, 10, 0, 10, 10)
        b = Rectangle(self.screen, 20, 0, 10, 10)
        left, right = CompoundObject(a), CompoundObject(b)
        self.assertTrue(left.overlaps(right))
        for _ in range(10):
            left.move(0.1, 0)
            right.move(0.1, 0)
            self.assertEqual(left.overlaps(right), a.overlaps(b))
            self.assertEqual(left.overlaps(b), a.overlaps(b))
            self.assertEqual(a.overlaps(right), a.overlaps(b))
        right.move(1e-8, 0)
        self.assertFalse(left.overlaps(right))

    def test_sparse_groups_skip_impossible_pairs_and_reuse_the_tree_when_moved(self):
        s = self.screen
        left = CompoundObject(*(Rectangle(s, x, 0, 2, 2) for x in range(0, 640, 10)))
        right = CompoundObject(*(Rectangle(s, x, 0, 2, 2) for x in range(1005, 1645, 10)))
        self.assertFalse(left.overlaps(right))
        self.assertIsNone(left._collision_tree)
        self.assertIsNone(right._collision_tree)
        right.move(-1000, 0)
        with mock.patch.object(Rectangle, 'overlaps', autospec=True, side_effect=Rectangle.overlaps) as exact:
            self.assertFalse(left.overlaps(right))
            exact.assert_not_called()
            tree = right._collision_tree
            right.move(-3, 0)
            self.assertTrue(left.overlaps(right))
            exact.assert_called_once()
            self.assertIs(right._collision_tree, tree)

    def test_group_overlaps_matches_exhaustive_checks_through_transforms(self):
        rng = random.Random(618)

        def shapes():
            return [rng.choice((Rectangle, Triangle))(self.screen, rng.randrange(200), rng.randrange(200),
                                                      rng.randrange(5, 24), rng.randrange(5, 24))
                    for _ in range(12)]

        a, b = shapes(), shapes()
        left = CompoundObject(CompoundObject(*a[:6]), *a[5:])
        right = CompoundObject(*b)
        for step in range(40):
            with self.subTest(step=step):
                expected = any(x.overlaps(y) for x in a for y in b)
                self.assertEqual(left.overlaps(right), expected)
                self.assertEqual(right.overlaps(left), expected)
            left.move(rng.uniform(-10, 10), rng.uniform(-10, 10))
            if step % 4 == 0:
                right.rotate(17)
            if step % 5 == 0:
                rng.choice(a).width(rng.randrange(-20, 20))

    def test_cyclic_membership_is_rejected_before_mutation(self):
        a, b, inner = self._pair()
        outer = CompoundObject(inner)
        for group in (inner, outer):
            with self.assertRaises(InvalidArgumentError):
                inner.add(group)
        self.assertEqual(inner.objects(), (a, b))

    def test_shared_child_is_transformed_once_across_groups(self):
        a, b, inner = self._pair()
        outer = CompoundObject(inner, shared=a)
        self.screen.update()
        outer.move(4, 8)
        self.screen.update()
        self._assert_at(a, 4, 8)
        self.assertEqual(self.screen._backend.nodes[a._render_id].points[0], (4, 8))
        outer.rotate(90, pivot=Location(0, 0))
        self._assert_at(a.center(), -18, 14)
        self.assertEqual(a.rotation(), 90)
        self.assertEqual(inner.rotation(), 90)

    def test_empty_or_moving_subgroup_does_not_leave_stale_parent_bounds(self):
        a, b, _ = self._pair()
        child = CompoundObject(a)
        parent = CompoundObject(child, b)
        child.move(10, 0)
        self.assertEqual(parent.width(), 110)
        child.remove(a)
        self.assertEqual(parent.width(), 20)
        self.assertEqual(parent.center(), b.center())
        child.add(a)
        self.assertEqual(parent.width(), 110)

    def test_remove_unknown_entry_returns_none(self):
        a, b, comp = self._pair()

        self.assertIs(comp.remove(a), a)
        self.assertIsNone(comp.remove(a))
        self.assertIsNone(comp.remove(name='missing'))
        self.assertEqual(comp.objects(), (b,))

    def test_front_and_back_do_not_crash(self):
        # Regression: front()/back() used to iterate the dict's keys (strings)
        # and call .front() on a str.
        a, b, comp = self._pair()
        comp.front()
        comp.back()

    def test_back_preserves_live_order_for_nested_and_shared_children(self):
        s = self.screen
        outside = Rectangle(s, 0, 0, 20, 20)
        a, b, pair = self._pair()
        c = Rectangle(s, 0, 0, 20, 20)
        group = CompoundObject(c, pair, b)

        def check_order(*objects):
            s.update()
            self.assertEqual(list(s._backend.nodes), [obj._render_id for obj in objects])

        check_order(outside, a, b, c)
        group.back()
        check_order(a, b, c, outside)
        group.back()
        check_order(a, b, c, outside)
        a.front()
        check_order(b, c, outside, a)
        group.back()
        check_order(b, c, a, outside)
        c.back()
        group.back()
        check_order(c, b, a, outside)
        b.front()
        group.back()
        check_order(c, a, b, outside)

    def test_front_preserves_live_order_for_nested_and_shared_children(self):
        s = self.screen
        a, b, pair = self._pair()
        c = Rectangle(s, 0, 0, 20, 20)
        outside = Rectangle(s, 0, 0, 20, 20)
        group = CompoundObject(c, pair, b)

        def check_order(*objects):
            s.update()
            self.assertEqual(list(s._backend.nodes), [obj._render_id for obj in objects])

        check_order(a, b, c, outside)
        group.front()
        check_order(outside, a, b, c)
        a.front()
        check_order(outside, b, c, a)
        outside.front()
        group.front()
        check_order(outside, b, c, a)
        c.back()
        group.front()
        check_order(outside, c, b, a)

    def test_group_back_respects_front_queued_before_creation_and_readding(self):
        s = self.screen
        a = Rectangle(s, 0, 0, 10, 10)
        a.front()
        b = Rectangle(s, 0, 0, 10, 10)
        s.update()
        expected = [b._render_id, a._render_id]
        self.assertEqual(list(s._backend.nodes), expected)
        b.remove()
        s.add(b)
        CompoundObject(a, b).back()
        s.update()
        self.assertEqual(list(s._backend.nodes), expected)

        # An item removed before its first presentation has no existing layer.
        c, d, pair = self._pair()
        c.remove()
        s.add(c)
        pair.back()
        s.update()
        self.assertEqual(list(s._backend.nodes), [d._render_id, c._render_id, *expected])

    def _assert_at(self, obj, x, y):
        self.assertAlmostEqual(obj.x(), x)
        self.assertAlmostEqual(obj.y(), y)

    def test_rotate_around_centroid(self):
        # Rotating a group revolves each child's center around the pivot AND
        # spins each child in place by the same angle. Pivot = (60, 10). Since
        # both children have the same dimensions, their anchors land at:
        #   (0,0)   -> (50, -50)
        #   (100,0) -> (50,  50)
        a, b, comp = self._pair()
        comp.rotate(90)

        self._assert_at(a, 50, -50)
        self._assert_at(b, 50, 50)
        self.assertAlmostEqual(a.rotation(), 90)
        self.assertAlmostEqual(b.rotation(), 90)
        self.assertAlmostEqual(comp.rotation(), 90)

    def test_rotate_full_circle_restores_positions(self):
        # A full revolution returns every child to where it started, and the
        # accumulated angle reads 360 (it does not wrap).
        a, b, comp = self._pair()
        comp.rotate(360)

        self._assert_at(a, 0, 0)
        self._assert_at(b, 100, 0)
        self.assertAlmostEqual(comp.rotation(), 360)

    def test_rotate_around_explicit_pivot(self):
        # 180 deg about the origin flips all of each child's geometry through
        # (0,0), so their top-left anchors account for their dimensions:
        #   (0,0)   -> (-20, -20)
        #   (100,0) -> (-120, -20)
        a, b, comp = self._pair()
        comp.rotate(180, pivot=Location(0, 0))

        self._assert_at(a, -20, -20)
        self._assert_at(b, -120, -20)

    def test_rotate_unequal_children_as_rigid_body(self):
        # Regression: rotating top-left anchors while spinning each child about
        # its center deformed compounds containing differently sized objects.
        a = Rectangle(self.screen, 0, 0, 20, 40)
        b = Rectangle(self.screen, 100, 0, 60, 20)
        comp = CompoundObject(a, b)

        # Child centers are (10,20) and (130,10), so the compound pivot is
        # (70,15). A 90 degree rotation moves those centers to (65,-45) and
        # (75,75), respectively.
        pivot = comp.center()
        comp.rotate(90)

        self.assertEqual(pivot, Location(70, 15))
        self._assert_at(a, 55, -65)
        self._assert_at(b, 45, 65)
        self._assert_at(comp.center(), pivot.x(), pivot.y())
        self.assertAlmostEqual(comp.width(), 40)
        self.assertAlmostEqual(comp.height(), 160)

    def test_rotate_then_inverse_restores_unequal_children(self):
        a = Rectangle(self.screen, 5, 15, 20, 40, rotation=17)
        b = Rectangle(self.screen, 100, 30, 60, 20, rotation=-23)
        comp = CompoundObject(a, b)
        originals = [(obj.location().clone(), obj.rotation()) for obj in (a, b)]

        comp.rotate(37)
        comp.rotate(-37)

        for obj, (location, rotation) in zip((a, b), originals):
            self._assert_at(obj, location.x(), location.y())
            self.assertAlmostEqual(obj.rotation(), rotation)

    def test_rotation_setter(self):
        a, b, comp = self._pair()
        comp.rotation(45)
        self.assertAlmostEqual(comp.rotation(), 45)

    def test_numeric_setters_reject_invalid_values(self):
        _, _, comp = self._pair()
        for method in (comp.x, comp.y, comp.rotation):
            for bad in ('10', True, (1, 2)):
                with self.subTest(method=method.__name__, value=bad):
                    with self.assertRaises(InvalidArgumentError):
                        method(bad)

    def test_polygon_vertices_follow_the_group_pivot(self):
        regular = Polygon(self.screen, 5, 12, 22, 40, 35)
        custom = CustomPolygon(self.screen, [(12, 22), (52, 22), (12, 57)])
        custom.transform((80, 25, 17))
        group = CompoundObject(regular, custom)
        group.move(3, 4)
        points = [[tuple(v) for v in obj.vertices()] for obj in group.objects()]
        group.rotate(90, pivot=Location(10, 20))
        self.screen.update()
        for obj, vertices in zip(group.objects(), points):
            rendered = self.screen._backend.nodes[obj._render_id].points
            for (x, y), (u, v) in zip(vertices, rendered):
                self.assertAlmostEqual(u, 10 - (y - 20))
                self.assertAlmostEqual(v, 20 + (x - 10))

    def test_asymmetric_polygon_and_rectangle_rotate_back_about_stable_center(self):
        poly = CustomPolygon(self.screen, [(0, 0), (60, 0), (0, 30)])
        box = Rectangle(self.screen, 100, 20, 40, 20)
        group = CompoundObject(poly, box)
        pivot = group.center()
        group.rotate(47)
        self._assert_at(group.center(), pivot.x(), pivot.y())
        group.rotate(-47)
        self._assert_at(poly, 0, 0)
        self._assert_at(box, 100, 20)

    def test_polygon_resize_and_rotation_match_construction(self):
        shape = Polygon(self.screen, 5, 10, 12, 20, 30)
        shape.transform((100, 70, 35))
        expected = Polygon(self.screen, 5, 10, 12, 100, 70, rotation=35)
        for a, b in zip(shape.vertices(), expected.vertices()):
            self._assert_at(a, b.x(), b.y())


if __name__ == '__main__':
    unittest.main()
