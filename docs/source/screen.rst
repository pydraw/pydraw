Screen
======

Create and control the pyDraw canvas, drawing loop, input, and dialogs.

.. _tracking-held-keys:

Tracking held keys
------------------

``keydown(key)`` and ``keyup(key)`` receive a ``Screen.Key`` object. You can
compare it directly with a string. Both ``key == 'left'`` and ``key == 'Left'``
match the left arrow.

To move smoothly, keep track of pressed keys and move the player once per
frame. A list can store the keys directly. Check for duplicates because
holding a key down can trigger repeated presses::

    from pydraw import Screen, Rectangle

    screen = Screen(600, 300)
    player = Rectangle(screen, 280, 130, 40, 40)
    held = []

    def keydown(key):
        if key not in held:
            held.append(key)

    def keyup(key):
        if key in held:
            held.remove(key)

    screen.listen()
    while True:
        if 'left' in held:
            player.move(-3, 0)
        if 'right' in held:
            player.move(3, 0)
        screen.update()
        screen.sleep(1 / 60)

Sets and dictionaries
~~~~~~~~~~~~~~~~~~~~~

Use ``str(key)`` for set members and dictionary keys. Python uses
hashes for these lookups. A Key can equal several strings with different
hashes, such as ``'Left'`` and ``'LEFT'``, so Key objects are intentionally
unhashable. Using one directly raises ``TypeError``.

For a set, replace the list and callbacks above with the following code.
The movement loop stays the same. A set ignores duplicate presses, and
``discard()`` is safe even if the key is already absent::

    held = set()

    def keydown(key):
        held.add(str(key))

    def keyup(key):
        held.discard(str(key))

``str(key)`` returns a lowercase name for every key sent to a callback.
Use lowercase strings for lookups too. For example, to move one step per
press, use a dictionary in place of the held-key callbacks and loop::

    steps = {'left': -10, 'right': 10}

    def keydown(key):
        dx = steps.get(str(key), 0)
        player.move(dx, 0)

    screen.listen()
    screen.loop()

Screen reference
----------------

.. automodule:: pydraw.screen
   :members:
   :undoc-members:
   :show-inheritance:
