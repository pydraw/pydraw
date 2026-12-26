Color
=====

Create colors from names, RGB values, and hexadecimal strings.

Each RGB channel must be an integer from 0 through 255. You can pass
three numbers or one RGB tuple. Hex colors take a leading ``#`` and
exactly three or six hexadecimal digits, as in ``Color("#09f")``.
An invalid name, format, or channel raises ``InvalidArgumentError`` when
you create the color.

Use ``Color.NONE`` to remove a shape's fill or border, an image tint,
or an image border. Text, lines, pens, and the screen background need
a color such as ``Color("blue")``.

.. automodule:: pydraw.color
   :members:
   :undoc-members:
   :show-inheritance:
