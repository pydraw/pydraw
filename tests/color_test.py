"""
Color Test: Tests methods in the Color class
"""

import unittest
from pydraw import Color
from pydraw import color as color_module
from pydraw.errors import InvalidArgumentError


class ColorTest(unittest.TestCase):
    def test_named_color(self):
        color = Color('red')
        self.assertEqual(color.red(), 255)
        self.assertEqual(color.green(), 0)
        self.assertEqual(color.blue(), 0)
        self.assertEqual(color.rgb(), (255, 0, 0))
        self.assertEqual(color.__value__(), 'red')
        self.assertEqual(color.name(), 'red')

    def test_hex_color_expands_shorthand(self):
        color = Color('#f6f')
        self.assertEqual(color, Color('#ff66ff'))
        self.assertEqual(color.rgb(), (255, 102, 255))
        self.assertEqual(color.hex(), '#f6f')

    def test_rgb_constructors_and_clone(self):
        positional = Color(12, 34, 56)
        tuple_form = Color((12, 34, 56))
        clone = positional.clone()

        self.assertEqual(positional, tuple_form)
        self.assertEqual(clone, positional)
        self.assertIsNot(clone, positional)
        self.assertEqual(positional.__value__(), (12, 34, 56))
        self.assertEqual(hash(positional), hash(tuple_form))

    def test_rgb_channel_bounds_in_both_forms(self):
        self.assertEqual(Color(0, 255, 0), Color((0, 255, 0)))
        for rgb in ((-1, 0, 0), (0, 256, 0), (0, 0, -1), (999, -50, 300), (-1, -1, -1)):
            for args in (rgb, (rgb,)):
                with self.subTest(args=args), self.assertRaisesRegex(InvalidArgumentError, '0 and 255'):
                    Color(*args)

    def test_string_and_repr_preserve_color_form(self):
        for color, expected in ((Color(255, 110, 90), '(255, 110, 90)'),
                                (Color((255, 110, 90)), '(255, 110, 90)'),
                                (Color('red'), 'red'), (Color('#Af3'), '#Af3')):
            with self.subTest(expected=expected):
                self.assertEqual(str(color), expected)
                self.assertEqual(repr(color), expected)

    def test_hex_requires_exactly_three_or_six_ascii_hex_digits(self):
        self.assertEqual(Color('#Af3'), Color('#aaff33'))
        for value in ('#', '#12', '#1234', '#F#F#0000', '##abc', '#ZZZZZZ',
                      '#+11223', '# 11223', '#１２３'):
            with self.subTest(value=value), self.assertRaises(InvalidArgumentError):
                Color(value)

    def test_invalid_arity_types_and_names(self):
        for arguments in ((), ('red', 'blue'), (1, 2, 3, 4), ('1', 2, 3),
                          ((1, False, 3),), (1.0, 0, 0), (None,), ('not a color',)):
            with self.subTest(arguments=arguments):
                with self.assertRaises(InvalidArgumentError):
                    Color(*arguments)

    def test_rejects_rgb_tuples_with_wrong_length(self):
        for rgb in ((), (1,), (1, 2), (1, 2, 3, 4)):
            with self.subTest(rgb=rgb):
                with self.assertRaises(InvalidArgumentError):
                    Color(rgb)

    def test_all_contains_every_canonical_table_name(self):
        colors = Color.all()

        self.assertEqual(len(colors), len(color_module._COLOR_TABLE))
        self.assertEqual(
            tuple(color.name() for color in colors),
            tuple(color_module._COLOR_TABLE),
        )
        self.assertFalse(hasattr(color_module, 'COLORS'))

    def test_random_uses_the_full_color_table(self):
        random_color = Color.random()

        self.assertIn(random_color.name(), color_module._COLOR_TABLE)


if __name__ == '__main__':
    unittest.main()
