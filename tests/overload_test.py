"""Tests for overload helpers."""

import unittest

from pydraw.overload import Variadic, overload


class VariadicTest(unittest.TestCase):
    def test_accepts_types_and_non_empty_type_tuples(self):
        self.assertEqual(Variadic[int].variadic_type, (int,))
        self.assertEqual(Variadic[(int, str)].variadic_type, (int, str))

    def test_rejects_invalid_entries_consistently(self):
        for value in (None, 3, (), (int, 3), (int, None), 'int'):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    Variadic[value]


class MethodDispatcherTest(unittest.TestCase):
    def test_bound_methods_keep_independent_instances(self):
        class Box:
            def __init__(self, label):
                self.label = label

            @overload(int)
            def tag(self, value):
                return f'{self.label}:{value}'

            @overload(str)
            def tag(self, value):
                return f'{self.label}={value}'

        first = Box('a')
        second = Box('b')
        bound_first = first.tag
        bound_second = second.tag

        self.assertEqual(bound_first(1), 'a:1')
        self.assertEqual(bound_second('x'), 'b=x')
        self.assertEqual(Box.tag(first, 'y'), 'a=y')


if __name__ == '__main__':
    unittest.main()
