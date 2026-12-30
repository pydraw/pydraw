"""Built-in Tk backend."""

import math
import os
import time
from itertools import count
from weakref import ref

from pydraw.errors import InvalidArgumentError, PydrawError, UnsupportedError
from pydraw.runtime import BackendTerminated, Runtime, ScreenBackend
from pydraw.events import InputEvent
from pydraw.render import EllipseNode, ImageNode, PolygonNode, PolylineNode, TextNode


class TkBackend(ScreenBackend):

    _NATIVE_FORMATS = ('.png', '.gif', '.ppm', '.pgm')

    def supports_group_translation(self):
        return True

    def __init__(self, config):
        import tkinter as tk

        self.tk = tk
        self.root = tk.Tk()
        self.canvas = tk.Canvas(
            self.root,
            width=config.width,
            height=config.height,
            borderwidth=0,
            highlightthickness=0,
        )
        self.canvas.pack(fill='both', expand=True)
        self.width = config.width
        self.height = config.height
        self.items = {}
        self._group_tags = {}
        self._expired_groups = []
        self._next_group_tag = count()
        self.fonts = {}
        self.image_refs = {}
        self.image_keys = {}
        self.source_images = {}
        self.events = []
        self.running = False
        self.closed = False
        self._scheduled_frame = None
        self._canvas_size = (config.width, config.height)
        self.background_ref = None
        self.background_item = None

        self.root.resizable(False, False)
        self.root.title(config.title)
        self.root.update_idletasks()
        self.root.protocol('WM_DELETE_WINDOW', self._window_closed)
        self.root.bind('<Destroy>', self._destroyed, add='+')
        self.canvas.bind('<Configure>', self._configure, add='+')

    def _window_closed(self):
        self.close()

    def _destroyed(self, event):
        # A child widget can be destroyed while the window is still usable.
        if event.widget is self.root and not self.closed:
            self._mark_closed()

    def _mark_closed(self):
        self.closed = True
        self.events.clear()
        self._cancel_frame()
        if self.running:
            self.root.quit()

    def _cancel_frame(self):
        if self._scheduled_frame is not None:
            handle, self._scheduled_frame = self._scheduled_frame, None
            try:
                self.root.after_cancel(handle)
            except self.tk.TclError:
                if not self.closed:
                    self._tk_failure('cancel a scheduled frame')

    def _tk_failure(self, action):
        # A TclError alone says nothing about window lifetime. Keep Tk's
        # exception available via __context__ without printing a second traceback.
        if self.closed:
            raise BackendTerminated() from None
        raise PydrawError(f'pyDraw could not {action}.') from None

    def _configure(self, event):
        if self.closed:
            return
        if event.width > 1 and event.height > 1:
            self._canvas_size = (event.width, event.height)
            self.width = event.width
            self.height = event.height

    def poll_events(self):
        if self.closed:
            raise BackendTerminated()
        try:
            if not self.running:
                self.canvas.update()
        except self.tk.TclError:
            self._tk_failure('process window events')
        if self.closed:
            raise BackendTerminated()
        events = tuple(self.events)
        self.events.clear()
        return events

    def listen(self):
        self.events.clear()
        try:
            self.canvas.focus_force()
            self.canvas.bind('<Key>', self._queue_keydown)
            self.canvas.bind('<KeyRelease>', self._queue_keyup)
            self.canvas.bind('<Motion>', self._queue_mousemove)
            for button in (1, 2, 3):
                self.canvas.bind(
                    '<Button-{}>'.format(button),
                    lambda event, button=button: self._queue_pointer(
                        'mousedown', event, button
                    ),
                )
                self.canvas.bind(
                    '<Button{}-ButtonRelease>'.format(button),
                    lambda event, button=button: self._queue_pointer(
                        'mouseup', event, button
                    ),
                )
                self.canvas.bind(
                    '<B{}-Motion>'.format(button),
                    lambda event, button=button: self._queue_pointer(
                        'mousedrag', event, button
                    ),
                )
        except self.tk.TclError:
            self._tk_failure('bind input events')

    def _position(self, event):
        return (
            self.canvas.canvasx(event.x),
            self.canvas.canvasy(event.y),
        )

    def _queue_pointer(self, kind, event, button=None):
        self.events.append(InputEvent(kind, self._position(event), button, None))

    def _queue_mousemove(self, event):
        self._queue_pointer('mousemove', event)

    def _key(self, event):
        key = str(event.char)
        if not key or key.strip() == '' or not key.isprintable():
            key = event.keysym
        return key.lower()

    def _queue_keydown(self, event):
        self.events.append(InputEvent('keydown', None, None, self._key(event)))

    def _queue_keyup(self, event):
        self.events.append(InputEvent('keyup', None, None, self._key(event)))

    def present(self, frame):
        if self.closed:
            raise BackendTerminated()
        try:
            return self._present(frame)
        except self.tk.TclError:
            self._tk_failure('draw this frame')

    def _present(self, frame):
        # A group can be collected on any thread. Only touch Tk here, even
        # when the next frame has no drawing changes of its own.
        while self._expired_groups:
            tag, _ = self._group_tags.pop(self._expired_groups.pop())
            self.canvas.dtag(tag, tag)

        if frame is None:
            return None

        for render_id in frame.removals:
            item = self.items.get(render_id)
            if item is not None:
                self.canvas.delete(item)
                del self.items[render_id]
            self.image_refs.pop(render_id, None)
            self.image_keys.pop(render_id, None)

        for node in frame.upserts:
            if isinstance(node, PolylineNode):
                self._present_polyline(node)
            elif isinstance(node, (PolygonNode, EllipseNode)):
                self._present_polygon(node)
            elif isinstance(node, TextNode):
                self._present_text(node)
            elif isinstance(node, ImageNode):
                self._present_image(node)
            else:
                raise TypeError('TkBackend received an unsupported render node')

        for owner, render_ids, dx, dy in frame.translations:
            self._translate_group(owner, render_ids, dx, dy)

        for render_id in frame.backs:
            item = self.items.get(render_id)
            if item is not None:
                if self.background_item is None:
                    self.canvas.tag_lower(item)
                else:
                    self.canvas.tag_raise(item, self.background_item)
        for render_id in frame.fronts:
            item = self.items.get(render_id)
            if item is not None:
                self.canvas.tag_raise(item)

        if not frame.empty():
            self.canvas.update_idletasks()
        return None

    def _translate_group(self, owner, render_ids, dx, dy):
        items = {render_id: self.items[render_id] for render_id in render_ids
                 if render_id in self.items}
        if not items:
            return
        if len(items) == 1:
            self.canvas.move(next(iter(items.values())), dx, dy)
            return

        key = ref(owner, self._expired_groups.append)
        state = self._group_tags.get(key)
        if state is None:
            state = ('pydraw_compound_{}'.format(next(self._next_group_tag)), {})
        tag, previous = state
        for render_id, item in previous.items():
            if items.get(render_id) != item:
                self.canvas.dtag(item, tag)
        for render_id, item in items.items():
            if previous.get(render_id) != item:
                self.canvas.addtag_withtag(tag, item)
        self._group_tags[key] = (tag, items)
        self.canvas.move(tag, dx, dy)

    def _present_polyline(self, node):
        coordinates = []
        points = node.points
        if len(points) == 1:
            points = points + points
        for x, y in points:
            coordinates.extend((x, y))

        options = {
            'fill': self._color(node.color),
            'width': node.width,
            'dash': node.dash,
            'state': 'normal' if node.visible else 'hidden',
            'capstyle': node.cap,
        }
        item = self.items.get(node.id)
        if item is None:
            item = self.canvas.create_line(*coordinates, **options)
            self.items[node.id] = item
        else:
            self.canvas.coords(item, *coordinates)
            self.canvas.itemconfigure(item, **options)

        if node.top:
            self.canvas.tag_raise(item)

    def _present_polygon(self, node):
        coordinates = []
        for x, y in node.points:
            coordinates.extend((x, y))

        options = {
            'fill': '' if node.fill is None else self._color(node.fill),
            'outline': '' if node.outline is None else self._color(node.outline),
            'width': node.width,
            'state': 'normal' if node.visible else 'hidden',
            'joinstyle': self.tk.MITER,
        }
        item = self.items.get(node.id)
        if item is None:
            item = self.canvas.create_polygon(*coordinates, **options)
            self.items[node.id] = item
        else:
            self.canvas.coords(item, *coordinates)
            self.canvas.itemconfigure(item, **options)

    def _present_text(self, node):
        x, y = node.position
        decorations = []
        if node.bold:
            decorations.append('bold')
        if node.italic:
            decorations.append('italic')
        if node.underline:
            decorations.append('underline')
        if node.strikethrough:
            decorations.append('overstrike')

        options = {
            'text': node.text,
            'anchor': 'nw',
            'justify': node.align,
            'fill': self._color(node.color),
            'font': (node.font, -node.size, ' '.join(decorations)),
            'state': 'normal' if node.visible else 'hidden',
            'angle': -node.rotation,
        }
        coordinates = (x, y)
        item = self.items.get(node.id)
        if item is None:
            item = self.canvas.create_text(*coordinates, **options)
            self.items[node.id] = item
        else:
            self.canvas.coords(item, *coordinates)
            self.canvas.itemconfigure(item, **options)

    def _present_image(self, node):
        key = (
            node.source,
            node.width,
            node.height,
            node.rotation,
            node.tint,
            node.tint_alpha,
            node.border,
            node.smooth,
            node.flip_x,
            node.flip_y,
            node.frame,
        )
        if self.image_keys.get(node.id) != key:
            self.image_refs[node.id] = self._build_image(node)
            self.image_keys[node.id] = key

        x, y = node.position
        coordinates = (
            x + node.width / 2,
            y + node.height / 2,
        )
        options = {
            'image': self.image_refs[node.id],
            'state': 'normal' if node.visible else 'hidden',
        }
        item = self.items.get(node.id)
        if item is None:
            item = self.canvas.create_image(*coordinates, **options)
            self.items[node.id] = item
        else:
            self.canvas.coords(item, *coordinates)
            self.canvas.itemconfigure(item, **options)

    @staticmethod
    def _require_image_file(source, caller):
        if not os.path.isfile(source):
            raise InvalidArgumentError(
                f"{caller}: no file found at '{source}'. Check the file path."
            )

    @staticmethod
    def _open_pil_image(PILImage, source, caller, read):
        try:
            with PILImage.open(source) as original:
                return read(original)
        except PydrawError:
            raise
        except PILImage.DecompressionBombError:
            raise UnsupportedError(
                f"{caller}: '{source}' exceeds Pillow's image size limit. Use a smaller image."
            ) from None
        except PermissionError:
            raise InvalidArgumentError(
                f"{caller}: permission denied reading '{source}'."
            ) from None
        except (OSError, ValueError, SyntaxError, EOFError):
            raise InvalidArgumentError(
                f"{caller}: cannot read '{source}'. The image may be damaged or in an unsupported format."
            ) from None

    def _load_photo(self, source, extension, caller):
        """Load an unmodified image without retaining it in the sprite cache."""
        try:
            # Tk also recognizes native files with no extension.
            if not extension or extension in self._NATIVE_FORMATS:
                return self.tk.PhotoImage(master=self.root, file=source)

            from PIL import Image as PILImage, ImageTk
            image = self._open_pil_image(
                PILImage, source, caller, lambda original: original.convert('RGBA')
            )
            return ImageTk.PhotoImage(image=image, master=self.root)
        except PydrawError:
            raise
        except ImportError:
            raise UnsupportedError(
                f"{caller}: '{source}' requires Pillow. Install it with 'pip install pillow'."
            ) from None
        except PermissionError:
            raise InvalidArgumentError(
                f"{caller}: permission denied reading '{source}'."
            ) from None
        except (self.tk.TclError, OSError, ValueError, SyntaxError, EOFError):
            raise InvalidArgumentError(
                f"{caller}: cannot read '{source}'. The image may be damaged or in an unsupported format."
            ) from None

    def _build_image(self, node):
        # A drag can pass through zero. Keep the canvas item and its layer,
        # but detach the bitmap until the image has area again.
        if not node.width or not node.height:
            return ''

        # Pillow needs positive pixel counts. Keep signed placement in
        # _present_image and combine each reflection with the explicit flip.
        target_size = (max(1, int(abs(node.width))), max(1, int(abs(node.height))))
        flip_x = node.flip_x != (node.height < 0)
        flip_y = node.flip_y != (node.width < 0)
        extension = os.path.splitext(node.source)[1].lower()
        intrinsic = self.measure_image(node.source)
        transformed = (
            target_size != intrinsic
            or node.rotation % 360 != 0
            or node.tint is not None
            or node.border is not None
            or flip_x
            or flip_y
            or node.frame >= 0
        )
        if not transformed:
            if extension in self._NATIVE_FORMATS:
                return self.source_images[node.source]
            return self._load_photo(node.source, extension, 'Image()')

        try:
            from PIL import Image as PILImage, ImageOps, ImageTk
        except ImportError:
            raise UnsupportedError(
                'Image rendering modifications require Pillow on the Tk backend.'
            )

        def decode(original):
            if node.frame >= 0:
                try:
                    original.seek(node.frame)
                except EOFError:
                    raise PydrawError(
                        "Image: no frame {} exists for '{}'".format(
                            node.frame, node.source,
                        )
                    )
            return original.convert('RGBA')

        image = self._open_pil_image(PILImage, node.source, 'Image()', decode)

        if flip_x:
            image = ImageOps.flip(image)
        if flip_y:
            image = ImageOps.mirror(image)
        if node.tint is not None:
            alpha = image.getchannel('A')
            gray = ImageOps.grayscale(image)
            tinted = ImageOps.colorize(
                gray,
                (0, 0, 0),
                node.tint,
            ).convert('RGBA')
            image = PILImage.blend(
                image,
                tinted,
                node.tint_alpha / 255,
            )
            image.putalpha(alpha)
        if node.border is not None:
            image = ImageOps.expand(image, border=10, fill=node.border)

        if image.size != target_size:
            image = image.resize(
                target_size,
                PILImage.LANCZOS if node.smooth else PILImage.NEAREST,
            )
        if node.rotation % 360 != 0:
            image = image.rotate(
                -node.rotation,
                resample=PILImage.BILINEAR if node.smooth else PILImage.NEAREST,
                expand=1,
                fillcolor=None,
            )
        return ImageTk.PhotoImage(image=image, master=self.root)

    def set_title(self, title):
        try:
            self.root.title(title)
        except self.tk.TclError:
            self._tk_failure('set the window title')

    def set_background(self, color):
        try:
            self.canvas.configure(background=self._color(color))
        except self.tk.TclError:
            self._tk_failure('set the background color')

    def set_background_image(self, source):
        if source is None:
            if self.background_item is not None:
                try:
                    self.canvas.delete(self.background_item)
                except self.tk.TclError:
                    self._tk_failure('clear the background picture')
                self.background_item = None
                self.background_ref = None
            return
        # Decode the replacement before touching the current canvas item.
        # Reload even the same path, as the file might have changed on disk.
        self._require_image_file(source, 'Screen.picture()')
        extension = os.path.splitext(source)[1].lower()
        photo = self._load_photo(source, extension, 'Screen.picture()')
        width, height = self.canvas_size()
        try:
            if self.background_item is None:
                self.background_item = self.canvas.create_image(
                    width / 2,
                    height / 2,
                    image=photo,
                )
            else:
                self.canvas.itemconfigure(self.background_item, image=photo)
                self.canvas.coords(self.background_item, width / 2, height / 2)
            self.background_ref = photo
            self.canvas.tag_lower(self.background_item)
        except self.tk.TclError:
            self._tk_failure('set the background picture')

    @staticmethod
    def _color(color):
        if isinstance(color, tuple):
            return '#{:02x}{:02x}{:02x}'.format(*color)
        return color

    def canvas_size(self):
        if self._canvas_size is not None:
            return self._canvas_size
        if self.closed:
            # A resize may have invalidated the cache before Tk closed.
            return self.width, self.height
        try:
            width = self.canvas.winfo_width()
            height = self.canvas.winfo_height()
        except self.tk.TclError:
            self._tk_failure('measure the canvas')
        if width > 1 and height > 1:
            self._canvas_size = (width, height)
            self.width = width
            self.height = height
        return width, height

    def window_size(self):
        try:
            return self.root.winfo_width(), self.root.winfo_height()
        except self.tk.TclError:
            self._tk_failure('measure the window')

    def resize(self, width, height):
        try:
            self.canvas.configure(width=width, height=height)
            self.root.geometry('{}x{}'.format(width, height))
            self._canvas_size = None
            self.root.update_idletasks()
        except self.tk.TclError:
            self._tk_failure('resize the window')
        if self.closed:
            raise BackendTerminated()

    def set_fullscreen(self, fullscreen):
        try:
            self.root.attributes('-fullscreen', fullscreen)
            return bool(self.root.tk.getboolean(
                self.root.attributes('-fullscreen')
            ))
        except self.tk.TclError:
            self._tk_failure('change fullscreen mode')

    def alert(self, text, title, accept_text, cancel_text):
        from tkinter.simpledialog import SimpleDialog

        try:
            dialog = SimpleDialog(
                self.root,
                text=text,
                buttons=[accept_text, cancel_text],
                default=0,
                cancel=1,
                title=title,
            )
            return dialog.go() == 0
        except self.tk.TclError:
            self._tk_failure('display the alert')

    def prompt(self, text, title):
        from tkinter.simpledialog import askstring

        try:
            return askstring(title, text, parent=self.root)
        except self.tk.TclError:
            self._tk_failure('display the prompt')

    def grab(self, filename):
        try:
            from PIL import ImageGrab
        except ImportError:
            raise UnsupportedError(
                "Screen#grab(): Pillow is required. Install it with 'pip install pillow'."
            ) from None

        try:
            width, height = self.canvas_size()
            x1 = self.canvas.winfo_rootx()
            y1 = self.canvas.winfo_rooty()
        except self.tk.TclError:
            self._tk_failure('capture the screen')

        x2 = x1 + width
        y2 = y1 + height
        try:
            ImageGrab.grab().crop((x1, y1, x2, y2)).save(filename)
            return filename
        except OSError as error:
            raise PydrawError(
                f"Screen#grab(): could not save screenshot to '{filename}'."
            ) from error

    def measure_text(self, text, font, size, bold, italic):
        import tkinter.font as tkfont

        decorations = []
        if bold:
            decorations.append('bold')
        if italic:
            decorations.append('italic')
        font_data = (font, -size, ' '.join(decorations))
        try:
            measured_font = self.fonts.get(font_data)
            if measured_font is None:
                measured_font = tkfont.Font(root=self.root, font=font_data)
                self.fonts[font_data] = measured_font

            width = max((measured_font.measure(line) for line in text.split('\n')),
                        default=0)
            return width, measured_font.metrics('linespace')
        except self.tk.TclError:
            self._tk_failure('measure text')

    def measure_image(self, source):
        extension = os.path.splitext(source)[1].lower()
        if not extension:
            raise PydrawError('Image(): path must include a file extension.')
        self._require_image_file(source, 'Image()')
        if extension in self._NATIVE_FORMATS:
            image = self.source_images.get(source)
            if image is None:
                image = self._load_photo(source, extension, 'Image()')
                self.source_images[source] = image
            return image.width(), image.height()

        try:
            from PIL import Image as PILImage
        except ImportError:
            raise UnsupportedError(
                'Pillow is required for formats other than PNG, GIF, PPM, and PGM.'
            )
        return self._open_pil_image(PILImage, source, 'Image()', lambda image: image.size)

    def image_frames(self, source):
        self._require_image_file(source, 'Image.load()')
        try:
            from PIL import Image as PILImage
        except ImportError:
            raise UnsupportedError('Animated image control requires Pillow.')

        frames = self._open_pil_image(
            PILImage, source, 'Image.load()', lambda image: getattr(image, 'n_frames', 1)
        )
        if frames <= 1:
            raise PydrawError('Image#load(): image is not animated.')
        return frames

    def item_for(self, render_id):
        return self.items.get(render_id)

    def run(self, step, frame_duration):
        if self.closed:
            raise BackendTerminated()
        failure = None
        next_frame_time = time.perf_counter()

        def schedule(delay):
            try:
                self._scheduled_frame = self.root.after(delay, tick)
            except self.tk.TclError:
                self._tk_failure('schedule the next frame')

        def tick():
            nonlocal failure, next_frame_time
            self._scheduled_frame = None
            if self.closed:
                return
            try:
                step()
                if self.closed:
                    return
                now = time.perf_counter()
                next_frame_time += frame_duration
                if now - next_frame_time > frame_duration:
                    next_frame_time = now
                delay_ms = max(1, math.ceil((next_frame_time - now) * 1000))
                schedule(delay_ms)
            except BaseException as error:
                # Re-raise outside Tk's callback wrapper with the original traceback.
                failure = error
                if not self.closed:
                    self.root.quit()

        schedule(1)
        self.running = True
        try:
            self.root.mainloop()
        except self.tk.TclError:
            self._tk_failure('run the window event loop')
        finally:
            self.running = False
            self._cancel_frame()
        if failure is not None:
            raise failure
        if self.closed:
            raise BackendTerminated()

    def close(self):
        if self.closed:
            return
        self._mark_closed()
        try:
            self.root.destroy()
        except self.tk.TclError:
            pass


class TkRuntime(Runtime):

    def create_screen(self, config):
        return TkBackend(config)
