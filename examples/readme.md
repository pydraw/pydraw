# Examples

These examples are here to show you how to maximize pyDraw's potential in certain areas such as:
- Screen manipulation (width and height)
- Shape creation
- User input
- CustomPolygons
- Text creation
- And more...

The examples are listed in order of complexity and categorized by subject.

See the [networking guide](../network.md) for a complete multiplayer
walkthrough and API overview.

### Bouncy Window

Just a basic window with two boxes that bounce around, and when they overlap they change color!
![screenshot](https://i.ibb.co/tH8xHD7/bouncy-window.png)

### Clock

Using the vertices of our shape we can orbit around with lines!
![screenshot](https://i.ibb.co/Yhr8LCX/clock.png)

### Painter

Creating CustomPolygons, Text, and Lines all in one! This example also displays collection
of keyboard and mouse input in a fairly complex and functional fashion.

![screenshot](https://i.ibb.co/mq1k9V9/painter.png)

### Advanced keyboard input

Compare a key directly with a string, as in `key == "Left"`. For a set or
dictionary key, use `str(key)` and look up lowercase names such as `"left"`.

- [Gravity](gravity/main.py) tracks held keys in a set so you can thrust diagonally. Run it from the `gravity` directory so it can find the ship image.
- [Scenes](scenes.py) moves the player each frame and clears held keys when you leave the game.
- [Compound Ship](compound_ship.py) uses a dictionary for actions such as stopping the ship and a set for continuous controls such as turning while thrusting.

## Multiplayer examples

Start with [shared cursors](network/net_cursors.py) or browse the
[seven networking examples and their run commands](network/readme.md).
