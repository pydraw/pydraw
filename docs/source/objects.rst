Objects and shapes
==================

Draw and manipulate pyDraw shapes, images, lines, text, pens, and compound objects.

Use :meth:`Line.center() <pydraw.objects.Line.center>` to find a line's midpoint,
or :meth:`CompoundObject.center() <pydraw.compound.CompoundObject.center>`
to find the center of a group.

Drawing in any direction
------------------------

The position you give a rectangle anchors one corner. A negative width
extends left and a negative height extends up. You can use the difference
between two mouse positions directly, whichever way you drag::

    box = Rectangle(screen, 150, 130, -80, -60)
    assert box.location() == (150, 130)
    assert box.center() == (110, 100)
    assert box.contains(110, 100)
    assert box.bounds() == (Location(70, 70), 80, 60)

The width and height keep their signs when you read them back.
``bounds()`` gives the top-left corner and nonnegative size of the
enclosing box, including after rotation. For images, a negative width
also mirrors the pixels horizontally and a negative height mirrors them
vertically. Supply both dimensions to choose their signs independently.

Line intersections
------------------

``line.intersects(shape)`` returns ``True`` when the line crosses or touches
the boundary, or lies entirely inside the shape. This includes shapes drawn
with ``fill=False``. For example, both endpoints below are inside the box::

    box = Rectangle(screen, 0, 0, 30, 30)
    line = Line(screen, 5, 5, 20, 10)
    assert line.intersects(box)
    assert line.intersects(box.vertices())

Moving a paused pen
--------------------

A standalone pen starts paused. Move it to the first point before drawing
to avoid a line from the origin::

    brush = Pen(screen, 0, 0, Color("blue"), width=5)
    brush.moveto(40, 60)
    brush.start()
    brush.moveto(120, 80)
    brush.stop()

While paused, ``move()`` and ``moveto()`` change only the pen's position.
``brush.clear()`` erases its strokes and preserves the position and drawing
state. Removing an object stops its attached pen and erases its trail.
``screen.clear()`` and ``screen.reset()`` stop all pens and erase their strokes.

Object reference
----------------

.. automodule:: pydraw.objects
   :members:
   :undoc-members:
   :show-inheritance:

Compound objects
----------------

.. automodule:: pydraw.compound
   :members:
   :undoc-members:
   :show-inheritance:
