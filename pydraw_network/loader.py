"""Load a Room from a one-file pydraw game without running its client half."""

import ast
import builtins
import contextlib
import dis
import importlib
import importlib.util
import sys
import tokenize
import types

from pydraw.errors import PydrawError

from .protocol import DEFAULT_PORT
from .server import serve


CLIENT_ONLY = ('Screen', 'Network')


def _is_main_guard(node: ast.If) -> bool:
    """True for `if __name__ == '__main__':` (in either operand order)."""
    test = node.test
    if not (isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and len(test.comparators) == 1):
        return False
    left, right = test.left, test.comparators[0]
    return (
        (isinstance(left, ast.Name) and left.id == '__name__'
         and isinstance(right, ast.Constant) and right.value == '__main__')
        or
        (isinstance(right, ast.Name) and right.id == '__name__'
         and isinstance(left, ast.Constant) and left.value == '__main__')
    )


def _is_type_checking_guard(node: ast.If) -> bool:
    """True for `if TYPE_CHECKING:` or `if typing.TYPE_CHECKING:`."""
    test = node.test
    if isinstance(test, ast.Name) and test.id == 'TYPE_CHECKING':
        return True
    if isinstance(test, ast.Attribute) and test.attr == 'TYPE_CHECKING':
        return True
    return False


def _has_client_code(node) -> bool:
    """Return True if executing this AST node at module load runs client code."""
    if node is None:
        return False
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return False
    if hasattr(ast, 'TypeAlias') and isinstance(node, ast.TypeAlias):
        return False
    if isinstance(node, ast.While):
        return True
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return (
            any(_has_client_code(d) for d in node.decorator_list)
            or any(_has_client_code(d) for d in node.args.defaults)
            or any(_has_client_code(d) for d in node.args.kw_defaults)
        )
    if isinstance(node, ast.Lambda):
        return (
            any(_has_client_code(d) for d in node.args.defaults)
            or any(_has_client_code(d) for d in node.args.kw_defaults)
        )
    if isinstance(node, ast.ClassDef):
        return (
            any(_has_client_code(d) for d in node.decorator_list)
            or any(_has_client_code(b) for b in node.bases)
            or any(_has_client_code(k) for k in node.keywords)
            or any(_has_client_code(stmt) for stmt in node.body)
        )
    if isinstance(node, ast.AnnAssign):
        return _has_client_code(node.target) or _has_client_code(node.value)
    if isinstance(node, ast.If):
        if _is_main_guard(node) or _is_type_checking_guard(node):
            return any(_has_client_code(stmt) for stmt in node.orelse)
        return (
            _has_client_code(node.test)
            or any(_has_client_code(stmt) for stmt in node.body)
            or any(_has_client_code(stmt) for stmt in node.orelse)
        )
    if isinstance(node, ast.Name):
        return isinstance(node.ctx, ast.Load) and node.id in CLIENT_ONLY
    if isinstance(node, ast.Attribute):
        return (
            (isinstance(node.ctx, ast.Load) and node.attr in CLIENT_ONLY)
            or _has_client_code(node.value)
        )
    return any(_has_client_code(child) for child in ast.iter_child_nodes(node))


def _client_boundary(tree: ast.Module):
    """Return the first top-level statement belonging to the client half."""
    for position, node in enumerate(tree.body):
        if _has_client_code(node):
            return position
    return None


def _describe(node: ast.stmt, source_lines: list) -> str:
    """The source text of a statement's first line, for pointing at it."""
    return source_lines[node.lineno - 1].strip()


def _globals_read(code, seen=None):
    """Every module-level name a code object reads, including nested code."""
    seen = seen if seen is not None else set()
    names = set()
    if code in seen:
        return names
    seen.add(code)

    for instruction in dis.get_instructions(code):
        if instruction.opname in ('LOAD_GLOBAL', 'STORE_GLOBAL', 'DELETE_GLOBAL'):
            names.add(instruction.argval)
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            names |= _globals_read(constant, seen)
    return names


def _collect_target_names(target, lines: dict) -> None:
    """Record Store target names from an assignment, for, or with target."""
    if isinstance(target, ast.Name):
        lines.setdefault(target.id, target.lineno)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            _collect_target_names(element, lines)
    elif isinstance(target, ast.Starred):
        _collect_target_names(target.value, lines)


def _collect_top_level_bindings(stmts, lines: dict) -> None:
    """Record {name: line number} for names bound at module scope."""
    for node in stmts:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            lines.setdefault(node.name, node.lineno)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                _collect_target_names(target, lines)
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None:
                _collect_target_names(node.target, lines)
        elif isinstance(node, ast.AugAssign):
            _collect_target_names(node.target, lines)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name != '*':
                    bound = alias.asname or alias.name.split('.')[0]
                    lines.setdefault(bound, node.lineno)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            _collect_target_names(node.target, lines)
            _collect_top_level_bindings(node.body, lines)
            _collect_top_level_bindings(node.orelse, lines)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    _collect_target_names(item.optional_vars, lines)
            _collect_top_level_bindings(node.body, lines)
        elif isinstance(node, (ast.If, ast.While)):
            _collect_top_level_bindings(node.body, lines)
            _collect_top_level_bindings(node.orelse, lines)
        elif isinstance(node, ast.Try) or (
            hasattr(ast, 'TryStar') and isinstance(node, ast.TryStar)
        ):
            _collect_top_level_bindings(node.body, lines)
            for handler in node.handlers:
                _collect_top_level_bindings(handler.body, lines)
            _collect_top_level_bindings(node.orelse, lines)
            _collect_top_level_bindings(node.finalbody, lines)
        elif hasattr(ast, 'TypeAlias') and isinstance(node, ast.TypeAlias):
            _collect_target_names(node.name, lines)
        elif hasattr(ast, 'Match') and isinstance(node, ast.Match):
            for case in node.cases:
                _collect_top_level_bindings(case.body, lines)


def _top_level_lines(tree: ast.Module) -> dict:
    """{name: line number} for every name bound by a top-level statement."""
    lines = {}
    _collect_top_level_bindings(tree.body, lines)
    return lines


class _ClientHalfReached(Exception):
    """Raised by the stand-in Screen/Network if a line we didn't spot runs one."""

    def __init__(self, kind: str = 'Screen'):
        super().__init__(kind)
        self.kind = kind


def _window_opened(class_name: str, origin: str, kind: str = 'Screen') -> PydrawError:
    if kind == 'Network':
        return PydrawError(
            f'net: loading {class_name} from {origin} tried to start a Network client. '
            f'Some line the loader could not see builds a Network -- move the Room above '
            f'it, or give the Room a file of its own (arena.py) and serve that instead.'
        )
    return PydrawError(
        f'net: loading {class_name} from {origin} tried to open a game window. '
        f'Some line the loader could not see builds a Screen -- move the Room above '
        f'it, or give the Room a file of its own (arena.py) and serve that instead.'
    )


def _not_top_level(class_name: str, origin: str) -> PydrawError:
    return PydrawError(
        f'net: {class_name!r} is not a class defined at the top level of '
        f'{origin}. A served Room has to be written as a plain `class '
        f'{class_name}(Room):` in that file -- not inside a function, not '
        f'inside an `if`, and not under `if __name__ == \'__main__\':`.'
    )


class _BlockedScreen:
    """Stand in for Screen while a Room is being loaded on a server."""

    def __new__(cls, *args, **kwargs):
        raise _ClientHalfReached('Screen')


class _BlockedNetwork:
    """Stand in for Network while a Room is being loaded on a server."""

    def __new__(cls, *args, **kwargs):
        raise _ClientHalfReached('Network')


_no_screen = _BlockedScreen


@contextlib.contextmanager
def _server_side(origin: str):
    """Run game setup with client arguments, Screen, and Network hidden."""
    # Imported here to avoid pulling pydraw back into itself during package import.
    import pydraw as pydraw_package
    import pydraw.network as pydraw_network_facade
    from pydraw import screen as screen_module
    import pydraw_network as pydraw_network_package
    from pydraw_network import client as client_module

    real_argv = sys.argv
    real_screen = screen_module.Screen
    real_network = client_module.Network

    screen_targets = (
        (screen_module, 'Screen'),
        (pydraw_package, 'Screen'),
    )
    network_targets = (
        (client_module, 'Network'),
        (pydraw_network_package, 'Network'),
        (pydraw_network_facade, 'Network'),
    )

    sys.argv = [origin]
    patched_screen = []
    for module, attr in screen_targets:
        if getattr(module, attr, None) is real_screen:
            setattr(module, attr, _BlockedScreen)
            patched_screen.append((module, attr))

    patched_network = []
    for module, attr in network_targets:
        if getattr(module, attr, None) is real_network:
            setattr(module, attr, _BlockedNetwork)
            patched_network.append((module, attr))

    try:
        yield
    finally:
        sys.argv = real_argv
        for module, attr in patched_screen:
            if getattr(module, attr, None) is _BlockedScreen:
                setattr(module, attr, real_screen)
        for module, attr in patched_network:
            if getattr(module, attr, None) is _BlockedNetwork:
                setattr(module, attr, real_network)


def _load_room(module_name: str, class_name: str):
    """
    Load a Room without running the client half of a one-file game.

    Only statements above the first runtime Screen, Network, or top-level
    while loop are executed.
    """
    try:
        spec = importlib.util.find_spec(module_name)
    except (ImportError, ValueError):
        spec = None
    if spec is None:
        raise PydrawError(f'net: no module named {module_name!r} -- '
                          f'is it in the directory you are running from?')

    origin = spec.origin
    if origin is None or not origin.endswith('.py'):
        return getattr(importlib.import_module(module_name), class_name)

    with tokenize.open(origin) as source_file:
        source = source_file.read()
    tree = ast.parse(source, origin)
    source_lines = source.splitlines()

    boundary = _client_boundary(tree)
    if boundary is None:
        with _server_side(origin):
            try:
                module = importlib.import_module(module_name)
            except _ClientHalfReached as error:
                raise _window_opened(class_name, origin, error.kind) from None
        if not hasattr(module, class_name):
            raise _not_top_level(class_name, origin)
        return getattr(module, class_name)

    index = None
    for position, node in enumerate(tree.body):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            index = position
            break

    if index is None:
        raise _not_top_level(class_name, origin)

    client = tree.body[boundary]
    if index >= boundary:
        raise PydrawError(
            f'net: {class_name} is defined on line {tree.body[index].lineno}, but '
            f'the client half of {origin} starts on line {client.lineno}:\n\n'
            f'    {_describe(client, source_lines)}\n\n'
            f'A Room runs on a server -- no window, no sprites, no game loop -- so '
            f'the loader stops there and never reaches your class. Either move '
            f'`class {class_name}(Room):` above that line, or give the Room a file '
            f'of its own (arena.py) and serve that instead.'
        )

    namespace = {
        '__name__': module_name,
        '__file__': origin,
        '__package__': spec.parent,
    }
    prelude = compile(ast.Module(body=tree.body[:boundary], type_ignores=[]),
                      origin, 'exec')

    with _server_side(origin):
        try:
            exec(prelude, namespace)                       # noqa: S102
        except _ClientHalfReached as error:
            raise _window_opened(class_name, origin, error.kind) from None

    room_class = namespace[class_name]
    _check_reachable(room_class, class_name, namespace, tree, origin, client, boundary)

    print(f'net: loaded {class_name} from {origin} -- stopped before line '
          f'{client.lineno}. Nothing from that line down ran, so no window '
          f'opened.', flush=True)
    return room_class


def _extract_functions(value):
    """Yield function objects reachable from a class attribute or descriptor."""
    if isinstance(value, property):
        for accessor in (value.fget, value.fset, value.fdel):
            if accessor is not None:
                yield from _extract_functions(accessor)
        return
    if isinstance(value, (staticmethod, classmethod)):
        yield from _extract_functions(value.__func__)
        return
    func = getattr(value, '__func__', value)
    seen = set()
    while func is not None and id(func) not in seen:
        seen.add(id(func))
        if hasattr(func, '__code__'):
            yield func
        func = getattr(func, '__wrapped__', None)


def _check_reachable(room_class, class_name, namespace, tree, origin, client,
                     boundary=None) -> None:
    """Explain globals a Room needs but the server-side prelude cannot reach."""
    if boundary is None:
        try:
            boundary = tree.body.index(client)
        except ValueError:
            boundary = 0
    above_lines = {}
    below_lines = {}
    _collect_top_level_bindings(tree.body[:boundary], above_lines)
    _collect_top_level_bindings(tree.body[boundary:], below_lines)

    wanted = set()
    seen_code = set()
    seen_classes = set()
    queue = []

    def enqueue_class(cls):
        if cls in seen_classes:
            return
        seen_classes.add(cls)
        for base in cls.__mro__:
            for value in vars(base).values():
                if isinstance(value, type):
                    if value.__module__ == namespace.get('__name__'):
                        enqueue_class(value)
                    continue
                for func in _extract_functions(value):
                    if getattr(func, '__globals__', None) is namespace:
                        queue.append(func.__code__)

    enqueue_class(room_class)

    while queue:
        code = queue.pop()
        if code in seen_code:
            continue
        seen_code.add(code)
        names = _globals_read(code)
        wanted |= names
        for name in names:
            target = namespace.get(name)
            if target is None:
                continue
            if isinstance(target, type):
                enqueue_class(target)
            else:
                for func in _extract_functions(target):
                    if getattr(func, '__globals__', None) is namespace:
                        queue.append(func.__code__)

    missing = []
    for name in sorted(wanted):
        if name in namespace or hasattr(builtins, name):
            continue
        if name in below_lines:
            missing.append(f'`{name}`, defined on line {below_lines[name]} -- that is below '
                           f'your Screen on line {client.lineno}, so the server never '
                           f'ran it. Move it above that line.')
        elif name in above_lines:
            missing.append(f'`{name}`, defined conditionally on line {above_lines[name]} -- '
                           f'that branch did not run when the server loaded {origin}.')
        else:
            missing.append(f'`{name}`, which nothing in {origin} defines.')

    if missing:
        problems = '\n  - '.join(missing)
        raise PydrawError(
            f'net: {class_name} uses things the server cannot reach:\n  - {problems}\n'
            f'Move them above your Screen line, or give the Room a file of its own '
            f'(arena.py) and serve that instead.'
        )


def _main(argv) -> None:
    """`python -m pydraw.network module:RoomClass [port] [game]`."""
    if not argv:
        print('usage: python -m pydraw.network module:RoomClass [port] [game]')
        return

    target = argv[0]
    port = int(argv[1]) if len(argv) > 1 else DEFAULT_PORT

    if ':' not in target:
        print('expected module:RoomClass, e.g. pong:Pong')
        return

    module_name, class_name = target.split(':', 1)
    try:
        room_class = _load_room(module_name, class_name)
    except (PydrawError, AttributeError, ModuleNotFoundError,
            OSError, SyntaxError) as error:
        print(f'{error}')
        return

    print(f'serving {class_name} on port {port} -- press Ctrl+C to stop', flush=True)
    serve(room_class, port, game=argv[2] if len(argv) > 2 else None)
