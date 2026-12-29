import inspect
import math
import time
from typing import Optional

from pydraw import Color
from pydraw import Location
from pydraw.events import InputEvent
from pydraw.render import RenderQueue
from pydraw.runtime import BackendTerminated, ScreenConfig, _create_screen_backend
from pydraw.util import *

INPUT_TYPES = [
    'mousedown',
    'mouseup',
    'mousedrag',
    'mousemove',
    'keydown',
    'keyup',
    'keypress',
]

_HANDLER_NAMES = set(INPUT_TYPES)


def register_handler_names(*names: str) -> None:
    """Let listen() and scene() discover callbacks dispatched by an extension.

    Register names before the screen inspects the game or Scene. Only built-in
    input names are forwarded to the platform backend.
    """
    _HANDLER_NAMES.update(name.lower() for name in names)


def _default_runtime():
    from pydraw.backends.tk import TkRuntime

    return TkRuntime()


class Screen:
    """
    A class containing methods and values that can be manipulated in order to affect
    the window that is created. Sort of like a canvas.
    """

    def __init__(self, width: int = 800, height: int = 600, title: str = "pydraw"):
        verify(width, int, height, int, title, str)

        self._backend = _create_screen_backend(
            ScreenConfig(width, height, title),
            _default_runtime,
        )

        self._width = width
        self._height = height

        # Timing state used by sleep(delta=True). The completed-frame timestamp
        # measures delta time; the deadline keeps frame pacing from drifting.
        self._last_frame_time = None
        self._next_frame_time = None

        self._title = title
        self._color = Color('white')
        self._has_background_image = False
        self._backend.set_background(self._color.rgb())

        self._objects = []  # Store objects on the screen :)
        self._pens = set()  # Pens with retained strokes, including standalone pens.
        self._render_queue = RenderQueue()
        self._fullscreen = False
        self._updating = False
        self._looping = False

        # store the mouse position
        self._mouse = Location(0, 0)
        self._gridlines = []
        self._gridstate = None  # None until configured, then visible or hidden.

        self._helpers = []

        self._scene = None  # We store our current Scene.
        self._pending_scene = None
        self._scene_frame_time = None

        self._frame_hooks = []
        self._close_hooks = []
        self.registry = {}  # The input function registry (stores input callbacks)
        self._pointer_cache = {}

    def title(self, title: str = None) -> str:
        """
        Get or set the title of the screen.

        :param title: the title to set to, if any
        :return: the title
        """

        if title is not None:
            verify(title, str)
            self._call_backend('set_title', title)
            self._title = title

        return self._title

    def color(self, color: Color = None) -> Color:
        """
        Get or set the background color. Setting a color replaces any background
        picture, even when reusing the current color. Reading it leaves the picture in place.

        :param color: the background color. Color.NONE is unsupported.
        :return: The current background color.
        """

        if color is not None:
            Color._require_solid(color, 'Screen.color()')
            self._call_backend('set_background', color.rgb())
            if self._has_background_image:
                self._call_backend('set_background_image', None)
                self._has_background_image = False
            self._color = color
        return self._color

    def picture(self, pic: str) -> None:
        """
        Set the background picture. It survives clear, reset and Scene changes
        until another picture or an explicit background color replaces it.

        On Tk, PNG and GIF work directly. JPEG files require Pillow
        (``pip install pillow``). If loading fails, the previous background
        stays in place. Catch ``PydrawError`` to handle the failure and continue.

        :param pic: path to the background image
        :raises InvalidArgumentError: if the path is invalid or Tk cannot read the file
        :raises UnsupportedError: if the image requires an unavailable dependency or exceeds Pillow's size limit
        :return: None
        """

        if type(pic) is not str:
            raise InvalidArgumentError('Screen.picture(): expected an image path.')
        self._call_backend('set_background_image', pic)
        self._has_background_image = True

    def resize(self, width: int, height: int) -> None:
        """
        @deprecated (does not work on all OSes)

        Resize the screen to new dimensions

        :param width: the width to resize to
        :param height: the height to resize to
        :return: None
        """

        verify(width, int, height, int)
        self._call_backend('resize', width, height)
        self._check_open()

    def size(self) -> (int, int):
        """
        Get the size of the WINDOW (please note this is not the canvas, and those attributes should be
        retrieved using the width() and height() methods respectively)

        :return: a tuple containing the width and height of the WINDOW
        """

        return self._call_backend('window_size')

    def _dims(self) -> tuple:
        """Return the last known canvas dimensions, including during Scene.stop()."""

        return self._backend.canvas_size()

    def width(self) -> int:
        """Return the width of the drawing canvas in pixels."""

        return self._dims()[0]

    def height(self) -> int:
        """Return the height of the drawing canvas in pixels."""

        return self._dims()[1]

    def center(self) -> Location:
        """
        Gets the center of the screen.
        """

        return Location(self.width() / 2, self.height() / 2)

    # noinspection PyMethodMayBeStatic
    def top_left(self) -> Location:
        """
        Returns the top left corner of the screen

        :return: Location
        """

        return Location(0, 0)

    def top_right(self) -> Location:
        """
        Returns the top right corner of the screen

        :return: Location
        """

        return Location(self.width(), 0)

    def bottom_left(self) -> Location:
        """
        Returns the bottom left corner of the screen

        :return: Location
        """

        return Location(0, self.height())

    def bottom_right(self) -> Location:
        """
        Returns the bottom right corner of the screen

        :return: Location
        """

        return Location(self.width(), self.height())

    def mouse(self) -> Location:
        """
        Get the current mouse-position

        :return: the mouse-position in the form of a Location
        """

        return self._mouse

    # Direct Manipulation
    def alert(self, text: str, title: str = 'Alert', accept_text: str = 'Ok', cancel_text: str = 'Cancel') -> bool:
        """
        Displays a dialog-box alert, and returns

        :param text: The text to display in the body of the dialog
        :param title: The title of the dialog-box
        :param accept_text: The text displayed on the accept button, defaults to 'Ok'
        :param cancel_text: The text displayed on the cancel button, defaults to 'Cancel'
        :return: True if accept was pressed, False if cancel was pressed
        """
        verify(text, str, title, str, accept_text, str, cancel_text, str)
        result = self._call_backend('alert', text, title, accept_text, cancel_text)
        self._check_open()
        return result

    def prompt(self, text: str, title: str = 'Prompt') -> Optional[str]:
        """
        Prompts the user for keyboard input

        :param text: The message shown above the input field.
        :param title: The title of the dialog box.
        :return: the entered text, or None if the prompt was cancelled
        """

        verify(text, str, title, str)

        response = self._call_backend('prompt', text, title)
        self._call_backend('listen')
        return response

    def grid(self, rows: int = None, cols: int = None, cellsize: tuple = (50, 50), helpers: bool = True):
        """Draw a grid, replacing any existing grid.

        ``rows`` divides the height and ``cols`` divides the width. For an
        unspecified count, use the corresponding spacing in ``cellsize``
        (width, height). Each cell must span at least one pixel per axis.
        Set ``helpers=False`` to hide coordinate labels.

        Use ``grid(cellsize=(80, 40))`` for cells 80 pixels wide and 40 pixels
        tall. Grid lines and labels are preserved by :meth:`clear` and removed
        by :meth:`reset`.
        """
        from pydraw import Line, Text

        verify(rows, (int, None), cols, (int, None), cellsize, tuple, helpers, bool)
        width, height = self.width(), self.height()
        if rows is not None and not 1 <= rows <= height:
            raise InvalidArgumentError('Screen#grid(): rows must be between 1 and the screen height.')
        if cols is not None and not 1 <= cols <= width:
            raise InvalidArgumentError('Screen#grid(): cols must be between 1 and the screen width.')
        if len(cellsize) != 2 or any(
                type(step) not in (int, float) or not 1 <= step < math.inf for step in cellsize):
            raise InvalidArgumentError('Screen#grid(): expected a finite cell width and height of at least 1 pixel.')

        def divisions(extent, count, step):
            if count is not None:
                for i in range(1, count):
                    yield extent * i / count
            else:
                for i in range(1, math.ceil(extent / step)):
                    yield step * i

        self._clear_grid()
        self._gridstate = True
        textsize = max(1, int((width + height / 2) / 70))

        def draw(start, end, label, x, y):
            line = Line(self, start, end, color=Color('lightgray'))
            self._gridlines.append(line)
            self._objects.remove(line)
            if helpers:
                helper = Text(self, f'{label:g}', x, y, color=Color('gray'), size=textsize)
                helper.move(-helper.width() / 2, -helper.height() / 2)
                self._helpers.append(helper)
                self._objects.remove(helper)

        for row in divisions(height, rows, cellsize[1]):
            draw((0, row), (width, row), row, 15, row)
        for col in divisions(width, cols, cellsize[0]):
            draw((col, 0), (col, height), col, col, 10)

    def _clear_grid(self):
        for items in (self._gridlines, self._helpers):
            for item in items:
                item.remove()
            items.clear()
        self._gridstate = None

    def toggle_grid(self, value=None):
        """Toggle grid visibility, or explicitly show (``True``) or hide (``False``) it."""
        verify(value, (bool, None))
        if value is None:
            value = not self._gridstate
        if self._gridstate is None:
            if value:
                self.grid()
            return

        for item in self._gridlines + self._helpers:
            item.visible(value)
        self._gridstate = value

    def gridlines(self) -> tuple:
        """Return the grid's lines as a tuple, excluding coordinate labels."""

        return tuple(self._gridlines)

    def grab(self, filename: str = None) -> str:
        """
        Grabs a screenshot of the image and saves it to the directory with the specified filename!
        Note that if no filename is specified the file will be given a name based on the epoch time.

        :param filename: the name of the file to save the screenshot to.
        :return: the name of the file.
        """

        if filename is None:
            filename = 'pydraw' + str(time.time() % 10000)

        verify(filename, str)

        if not filename.endswith('.png'):
            filename += '.png'

        return self._call_backend('grab', filename)

    def fullscreen(self, fullscreen: bool = None) -> bool:
        """
        Get or set the fullscreen state of the application. Note that this will not resize your shapes, nor
        will it REPOSITION them. It is highly recommended that you call this method before creating any shapes!

        !!! EXPERIMENTAL !!!

        :param fullscreen: the new fullscreen state, if any
        :return: the current fullscreen state of the Screen
        """

        if fullscreen is not None:
            verify(fullscreen, bool)
            self._fullscreen = self._call_backend('set_fullscreen', fullscreen)
            self.update()

        return self._fullscreen

    def _front(self, obj) -> None:
        from pydraw import Object

        if not isinstance(obj, Object):
            raise InvalidArgumentError(
                f'Screen#front(): expected an Object; received {type(obj)} ({obj!r}).'
            )

        self._render_queue.front(obj._render_id)

    def _back(self, obj) -> None:
        from pydraw import Object

        if not isinstance(obj, Object):
            raise InvalidArgumentError(
                f'Screen#back(): expected an Object; received {type(obj)} ({obj!r}).'
            )

        self._render_queue.back(obj._render_id)

    def _register_render_source(self, source, render_id=None):
        return self._render_queue.register(source, render_id)

    def _allocate_render_id(self):
        return self._render_queue.allocate()

    def _invalidate_render(self, render_id):
        self._render_queue.invalidate(render_id)

    def _translate_render_group(self, owner, render_ids, dx, dy):
        self._render_queue.translate_group(owner, render_ids, dx, dy)

    def _remove_render(self, render_id):
        self._render_queue.remove(render_id)

    def _add(self, obj) -> None:
        """
        Internal method which adds object to a list upon construction.

        :param obj: the object to add.
        :return: None
        """

        self._objects.append(obj)

    def add(self, obj) -> None:
        """
        Add an object back to the Screen after having removed it (with Object.remove() or Screen.remove(object)

        :param obj: the Object to add back.
        :return: None
        """
        from pydraw import Object

        if not isinstance(obj, Object):
            raise InvalidArgumentError(
                f'Screen#add(): expected an Object; received {type(obj)} ({obj!r}).'
            )

        if getattr(obj, '_screen', None) is not self:
            raise InvalidArgumentError(
                'Screen#add(): object does not belong to this Screen.'
            )

        if obj in self._objects:
            raise PydrawError(
                f'Screen#add(): object is already on this Screen: {type(obj)} ({obj!r}).'
            )

        self._add(obj)
        restore_render = getattr(obj, '_restore_render', None)
        if restore_render is not None:
            restore_render()

    # noinspection PyProtectedMember
    def remove(self, obj):
        """Remove an object and its trail. :meth:`add` restores the object without old strokes."""
        pen = getattr(obj, '_pen', None)
        if pen is not None and pen in self._pens:
            pen.stop()
            pen.clear()
        render_id = getattr(obj, '_render_id', None)
        if render_id is None:
            render_id = getattr(obj, '_ref', None)
        if render_id is not None:
            self._remove_render(render_id)
        if obj in self._objects:
            self._objects.remove(obj)

    def objects(self) -> tuple:
        """
        Retrieves all objects on the Screen!

        :return: A tuple (immutable list) of Objects (you will want to check types for certain methods!)
        """

        return tuple(self._objects)

    def contains(self, obj) -> bool:
        """
        Returns whether or not the passed object exists on the Screen (is in the objects cache)

        :param obj: the Object to check
        :return: a boolean
        """

        return obj in self._objects

    def __contains__(self, item):
        return self.contains(item)

    def clear(self) -> None:
        """
        Remove all registered user objects and stop and erase all Pen strokes.

        Screen decorations such as grid lines and coordinate helpers are
        preserved, as are the background color or image, input handlers, and
        the active Scene. Use :meth:`reset` to also clear lifecycle, handler,
        and decoration state.

        :return: None
        """

        for i in range(len(self._objects) - 1, -1, -1):
            self._objects[i].remove()
        for pen in tuple(self._pens):
            pen.stop()
            pen.clear()

    def scene(self, scene=None):
        """
        Get or apply a Scene.

        Applying a Scene stops the current Scene, removes its registered user
        objects, grid/helper decorations, and input handlers, then starts the
        replacement. Screen background configuration is preserved. A
        transition requested from an input handler or Scene update is deferred
        until the frame boundary.

        :param scene: the Scene to apply, if any
        :return: the requested Scene, or the active Scene when called without one
        """
        from pydraw import Scene

        if scene is None:
            return self._scene

        if not isinstance(scene, Scene):
            raise InvalidArgumentError(
                f'Screen#scene(): expected a Scene; received {type(scene)} ({scene!r}).'
            )

        self._check_open()
        if self._updating:
            self._pending_scene = scene
            return scene

        return self._apply_scene(scene)

    def _apply_scene(self, scene):
        self.reset()

        for (name, function) in inspect.getmembers(scene, predicate=inspect.ismethod):
            if name.lower() not in _HANDLER_NAMES:
                continue

            self.registry[name.lower()] = function

        self._scene = scene
        self._listen()
        try:
            scene._activate(self)
        except BaseException:
            self.registry.clear()
            self._pointer_cache.clear()
            self._scene = None
            self._scene_frame_time = None
            if scene.screen() is self:
                scene._screen = None
            self.clear()
            raise
        return scene

    def _apply_pending_scene(self):
        scene = self._pending_scene
        if scene is None:
            return False

        self._pending_scene = None
        self._apply_scene(scene)
        return True

    def _update_scene(self):
        if self._scene is None:
            return

        now = time.perf_counter()
        if self._scene_frame_time is None:
            dt = 0.0
        else:
            dt = now - self._scene_frame_time
        self._scene_frame_time = now
        self._scene._step(dt)

    def _deactivate_scene(self):
        scene = self._scene
        self._scene = None
        self._scene_frame_time = None
        if scene is not None:
            scene._deactivate()

    def reset(self) -> None:
        """
        Reset lifecycle state, deactivating the Scene and removing registered
        user objects, grid/helper decorations, and input handlers. Screen
        background configuration is preserved.

        :return: None
        """

        self._deactivate_scene()
        self._pending_scene = None

        self._last_frame_time = None
        self._next_frame_time = None

        # Disable callbacks before removing objects. Tk may dispatch a queued
        # input event while canvas state is being torn down; leaving the old
        # registry live would let that event reach a scene whose objects have
        # already been detached from this Screen.
        self.registry.clear()
        self._pointer_cache.clear()

        self._clear_grid()
        self.clear()

    def sleep(self, delay: float, delta: bool = False) -> Optional[float]:
        """
        Pause execution, optionally compensating for work done during the frame.

        With ``delta=False``, this sleeps for the full delay and returns None.
        With ``delta=True``, it sleeps only until the next frame deadline and
        returns the actual duration of the completed frame in seconds. The
        returned value is intended to be used as ``dt`` in the next frame.

        The first delta-enabled call returns the requested delay because there
        is no previous frame timestamp to measure. If execution falls more than
        one frame behind, the deadline is reset so the loop does not run a burst
        of catch-up frames.

        :param delay: target frame duration in seconds
        :param delta: whether to enable compensated frame pacing and return dt
        :return: None normally, or the completed frame duration when delta=True
        """

        if type(delay) is not int and type(delay) is not float:
            raise InvalidArgumentError(
                f'Screen#sleep(): delay must be a number; received {type(delay)} ({delay!r}).'
            )
        if type(delta) is not bool:
            raise InvalidArgumentError(
                f'Screen#sleep(): delta must be a bool; received {type(delta)} ({delta!r}).'
            )

        original_delay = delay
        try:
            delay = float(delay)
        except OverflowError:
            raise InvalidArgumentError(
                f'Screen#sleep(): delay must be finite and non-negative; received {original_delay!r}.'
            )

        if delay < 0 or not math.isfinite(delay):
            raise InvalidArgumentError(
                f'Screen#sleep(): delay must be finite and non-negative; received {original_delay!r}.'
            )

        if not delta:
            # A normal sleep breaks the delta-enabled frame sequence. Resetting
            # prevents that wait from being counted as work if delta timing is
            # enabled again later.
            self._last_frame_time = None
            self._next_frame_time = None
            time.sleep(delay)
            return None

        now = time.perf_counter()
        first_frame = self._last_frame_time is None or self._next_frame_time is None

        if first_frame:
            self._next_frame_time = now + delay
        else:
            self._next_frame_time += delay

            # Retain the absolute schedule for ordinary jitter, but discard
            # accumulated timing debt after a pause or a very slow frame.
            if now - self._next_frame_time > delay:
                self._next_frame_time = now + delay

        remaining = self._next_frame_time - now
        if remaining > 0:
            time.sleep(remaining)

        completed_at = time.perf_counter()
        frame_time = delay if first_frame else completed_at - self._last_frame_time
        self._last_frame_time = completed_at
        return frame_time

    def on_frame(self, hook) -> None:
        """Run a zero-argument callback each frame after input and before Scene.update()."""
        if not callable(hook):
            raise InvalidArgumentError(
                f'Screen#on_frame(): expected a callable; received {type(hook)} ({hook!r}).'
            )
        self._frame_hooks.append(hook)

    def remove_frame_hook(self, hook) -> None:
        """Unregister a callback previously passed to on_frame()."""
        if hook in self._frame_hooks:
            self._frame_hooks.remove(hook)

    def on_close(self, hook) -> None:
        """
        Run a zero-argument callback once when the screen exits (``Screen.exit()``
        or window close).

        Close hooks run after ``Scene.stop()`` and before the backend closes.
        Registering a callback that is already registered has no effect.
        """
        if not callable(hook):
            raise InvalidArgumentError(
                f'Screen#on_close(): expected a callable; received {type(hook)} ({hook!r}).'
            )
        if hook not in self._close_hooks:
            self._close_hooks.append(hook)

    def remove_close_hook(self, hook) -> None:
        """
        Unregister a callback previously passed to on_close().

        Does nothing if ``hook`` is not currently registered.
        """
        if hook in self._close_hooks:
            self._close_hooks.remove(hook)

    @property
    def _active_backend(self):
        """Guard platform calls made outside the frame loop, including in dialogs."""
        self._check_open()
        return self._backend

    def _call_backend(self, method_name, *args):
        """Invoke a backend method and exit cleanly if closure occurs mid-call."""
        try:
            return getattr(self._active_backend, method_name)(*args)
        except BackendTerminated:
            self.exit()

    def _check_open(self):
        if self._backend.closed:
            self.exit()

    def update(self) -> None:
        """
        Process and present one complete frame.

        The frame order is: poll pending input, run each input callback
        synchronously, run frame hooks, advance the Scene, and present the render
        batch produced by that work. Input callbacks and the Scene step are
        therefore visible in the same frame. Scene transitions requested by
        callbacks are applied at a safe frame boundary before presentation.
        This method is not reentrant; calling ``update()`` from a callback (or
        another update) raises ``PydrawError``.

        :return: None
        """
        if self._updating:
            raise PydrawError('Screen#update(): update is not reentrant.')

        self._updating = True
        try:
            for event in self._active_backend.poll_events():
                self._check_open()
                self._dispatch_input_event(event)
            self._check_open()
            if self._apply_pending_scene():
                self._check_open()
            for hook in tuple(self._frame_hooks):
                self._check_open()
                hook()
            self._check_open()
            if self._apply_pending_scene():
                self._check_open()
            self._update_scene()
            self._check_open()
            if self._apply_pending_scene():
                self._check_open()
            frame = self._render_queue.take()
            try:
                self._active_backend.present(frame)
            except PydrawError:
                self._render_queue.retry(frame)
                raise
            self._check_open()
        except BackendTerminated:
            self.exit()
        finally:
            self._updating = False

    def stop(self) -> None:
        """
        Deprecated. Use `screen.loop` instead.

        :return: None
        """

        self.loop()

    def loop(self, fps: float = 60) -> None:
        """
        Hold the program open while the backend calls ``update()`` per frame.

        The backend owns the platform loop, but each frame follows the same
        poll, synchronous callback, Scene-step, and present order as an
        explicit ``update()`` call. ``loop()`` is not reentrant and cannot be
        called while another loop is running. The backend targets ``fps`` by
        waiting only for the portion of the frame budget left after
        ``update()`` finishes. The actual frame rate may be lower when a frame
        takes longer than that budget.

        :param fps: positive, finite target frames per second; defaults to 60
        :returns: None
        """

        original_fps = fps
        if type(fps) is not int and type(fps) is not float:
            raise InvalidArgumentError(
                f'Screen#loop(): fps must be a finite, positive number; received {type(fps)} ({fps!r}).'
            )
        try:
            fps = float(fps)
        except OverflowError:
            raise InvalidArgumentError(
                f'Screen#loop(): fps must be a finite, positive number; received {original_fps!r}.'
            )
        if fps <= 0 or not math.isfinite(fps):
            raise InvalidArgumentError(
                f'Screen#loop(): fps must be a finite, positive number; received {original_fps!r}.'
            )
        frame_duration = 1 / fps
        if not math.isfinite(frame_duration):
            raise InvalidArgumentError(
                f'Screen#loop(): fps must be a finite, positive number; received {original_fps!r}.'
            )

        if self._looping:
            raise PydrawError('Screen#loop(): loop is not reentrant.')

        self._looping = True
        try:
            self._active_backend.run(self.update, frame_duration)
            self._check_open()
        except BackendTerminated:
            self.exit()
        finally:
            self._looping = False
            self._pending_scene = None
            self._deactivate_scene()

    def exit(self) -> None:
        """
        Stop the active Scene, run registered close hooks, close the window
        and raise ``SystemExit(0)``. Closing the Tk window during ``update()``
        or ``loop()`` has the same effect.
        """

        # Prevent queued Tk events from reaching callbacks while the canvas and
        # its objects are being destroyed.
        self._pending_scene = None
        self.registry.clear()
        self._pointer_cache.clear()
        hooks = tuple(self._close_hooks)
        self._close_hooks.clear()
        hook_error = None
        try:
            try:
                self._deactivate_scene()
            finally:
                for hook in hooks:
                    try:
                        hook()
                    except BaseException as exc:
                        if hook_error is None:
                            hook_error = exc
        finally:
            self._backend.close()
        if hook_error is not None:
            raise hook_error
        raise SystemExit(0) from None

    def listen(self) -> None:
        """
        Inspect the caller's module for input functions and register them as
        callbacks. The input type is determined by each function's name.
        When there is no module, look in the caller's globals.

        For mousedown, mouseup and mousedrag, accept both location and
        button, just location, or no arguments. A handler with ``*args``
        receives both values in that order.

        Allowed Names:
          - mousedown
          - mouseup
          - mousedrag
          - mousemove
          - keydown
          - keyup
          - keypress (deprecated legacy/custom-backend event; Tk does not emit it)

        :return: None
        """

        caller = inspect.currentframe().f_back
        module = inspect.getmodule(caller)
        if module is not None:
            functions = inspect.getmembers(module, inspect.isfunction)
        else:
            namespace = caller.f_globals
            # exec() can put top-level definitions in a separate locals dict.
            if caller.f_code.co_name == '<module>' and caller.f_locals is not namespace:
                namespace = {**namespace, **caller.f_locals}
            functions = ((name, value) for name, value in namespace.items()
                         if isinstance(name, str) and inspect.isfunction(value))
        for name, function in functions:
            if name.lower() in _HANDLER_NAMES:
                self.registry[name.lower()] = function

        self._listen()

    def _listen(self):
        self._call_backend('set_handlers', tuple(name for name in self.registry if name in INPUT_TYPES))
        self._call_backend('listen')

    class Key:
        """A key passed to a keyboard callback.

        Key names are normalized to lowercase. String comparisons ignore case,
        so ``key == 'Left'`` and ``key == 'left'`` work equally well. Lists can
        hold Key objects directly. For a set or dictionary key, use ``str(key)``
        to get the lowercase name. Key objects are intentionally unhashable.
        """

        def __init__(self, key: str):
            if type(key) is not str:
                raise InvalidArgumentError(
                    f'Screen.Key(): expected a string, received {key!r}.'
                )
            self._key = key.lower()

        def key(self) -> str:
            """Return the lowercase key name, equivalent to ``str(key)``."""
            return self._key

        def __repr__(self):
            return self.key()

        def __str__(self):
            return self.key()

        def __add__(self, other):
            return str(self) + other

        def __radd__(self, other):
            return other + str(self)

        def __eq__(self, obj) -> bool:
            """Compare key names case-insensitively with other Keys and strings."""
            if type(obj) is self.__class__:
                return obj.key() == self.key()
            elif type(obj) is str:
                return obj.lower() == self.key()
            else:
                return False

    def _dispatch_input_event(self, event) -> None:
        if not isinstance(event, InputEvent):
            raise TypeError('backend returned an invalid input event')

        if event.kind == 'keydown':
            self._keydown(event.key)
        elif event.kind == 'keyup':
            self._keyup(event.key)
        elif event.kind == 'keypress':
            self._keypress(event.key)
        elif event.kind == 'mousedown':
            self._mousedown(event.button, Location(*event.position))
        elif event.kind == 'mouseup':
            self._mouseup(event.button, Location(*event.position))
        elif event.kind == 'mousedrag':
            self._mousedrag(event.button, Location(*event.position))
        elif event.kind == 'mousemove':
            self._mousemove(Location(*event.position))
        else:
            raise ValueError('backend returned an unknown input event')

    def _keydown(self, key) -> None:
        if 'keydown' not in self.registry:
            return

        self.registry['keydown'](self.Key(key.lower()))

    def _keyup(self, key) -> None:
        if 'keyup' not in self.registry:
            return

        self.registry['keyup'](self.Key(key.lower()))

    def _keypress(self, key) -> None:
        if 'keypress' not in self.registry:
            return

        self.registry['keypress'](self.Key(key.lower()))

    @staticmethod
    def _resolve_pointer_mode(kind, handler) -> str:
        signature = inspect.signature(handler)
        positional = [p.name for p in signature.parameters.values()
                      if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        legacy = positional[:2] == ['button', 'location']
        sentinel = object()

        # Bind before invoking the handler so a TypeError in student code
        # propagates unchanged and the handler is never called twice.
        for mode, args, kwargs in (
            ('legacy' if legacy else 'pair', (sentinel, sentinel), {}),
            ('kw_button', (sentinel,), {'button': sentinel}),
            ('location', (sentinel,), {}),
            ('none', (), {}),
        ):
            try:
                signature.bind(*args, **kwargs)
            except TypeError:
                continue
            return mode

        raise InvalidArgumentError(
            f'{kind}(): expected {kind}(location, button), {kind}(location), or {kind}().'
        )

    def _dispatch_pointer(self, kind, button, location) -> None:
        self._mouse = location
        handler = self.registry.get(kind)
        if handler is None:
            return

        cached = self._pointer_cache.get(kind)
        if cached is not None and cached[0] is handler:
            mode = cached[1]
        else:
            mode = self._resolve_pointer_mode(kind, handler)
            self._pointer_cache[kind] = (handler, mode)

        if mode == 'pair':
            handler(location, button)
        elif mode == 'location':
            handler(location)
        elif mode == 'none':
            handler()
        elif mode == 'kw_button':
            handler(location, button=button)
        else:
            handler(button, location)
            print(f"[WARNING] in `{kind}` | Argument Pattern: (button, location) has been deprecated, "
                  "please use (location, button) instead.")

    def _mousedown(self, button, location) -> None:
        self._dispatch_pointer('mousedown', button, location)

    def _mouseup(self, button, location) -> None:
        self._dispatch_pointer('mouseup', button, location)

    def _mousedrag(self, button, location) -> None:
        self._dispatch_pointer('mousedrag', button, location)

    def _mousemove(self, location) -> None:
        # We will update our internal storage of the mouse-location no matter what
        self._mouse = location

        if 'mousemove' not in self.registry:
            return

        self.registry['mousemove'](location)
