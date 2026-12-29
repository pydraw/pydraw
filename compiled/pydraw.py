"""
pyDraw v3.0a3

This library is a graphics-interface library designed to make graphics in Python
easier and more simple. It was designed to be easy to teach/learn and to utilize
some of the basic concepts of OOP and functional programming in its setup.

Documentation: https://docs.pydraw.graphics
Source: https://github.com/pydraw/pydraw

(Author: Noah Coetsee)

No hiding spots here (for semicolons)
Hide and seek champion since version 0.1.0

Semicolons are my best friends.
"""



# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #
#       OVERLOAD UTILITY          #
# (adapted from multipledispatch) #
#     modified by Noah Coetsee    #
# ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~ #

"""
Creates an "@overload" annotation to allow for the dispatch of multiple various method headers.
Modified to create more accomodating error messages for pyDraw users and for small feature changes.
"""

# UTILS
from collections import OrderedDict


def raises(err, lamda):
    try:
        lamda()
        return False
    except err:
        return True


def expand_tuples(L):
    """
    >>> expand_tuples([1, (2, 3)])
    [(1, 2), (1, 3)]
    >>> expand_tuples([1, 2])
    [(1, 2)]
    """
    if not L:
        return [()]
    elif not isinstance(L[0], tuple):
        rest = expand_tuples(L[1:])
        return [(L[0],) + t for t in rest]
    else:
        rest = expand_tuples(L[1:])
        return [(item,) + t for t in rest for item in L[0]]


# Taken from theano/theano/gof/sched.py
# Avoids licensing issues because this was written by Matthew Rocklin
def _toposort(edges):
    """ Topological sort algorithm by Kahn [1] - O(nodes + vertices)
    inputs:
        edges - a dict of the form {a: {b, c}} where b and c depend on a
    outputs:
        L - an ordered list of nodes that satisfy the dependencies of edges
    >>> _toposort({1: (2, 3), 2: (3, )})
    [1, 2, 3]

    Closely follows the wikipedia page [2]
    [1] Kahn, Arthur B. (1962), "Topological sorting of large networks",
    Communications of the ACM
    [2] http://en.wikipedia.org/wiki/Toposort#Algorithms
    """
    incoming_edges = reverse_dict(edges)
    incoming_edges = OrderedDict((k, set(val))
                                 for k, val in incoming_edges.items())
    S = OrderedDict.fromkeys(v for v in edges if v not in incoming_edges)
    L = []

    while S:
        n, _ = S.popitem()
        L.append(n)
        for m in edges.get(n, ()):
            assert n in incoming_edges[m]
            incoming_edges[m].remove(n)
            if not incoming_edges[m]:
                S[m] = None
    if any(incoming_edges.get(v, None) for v in edges):
        raise ValueError("Input has cycles")
    return L


def reverse_dict(d):
    """Reverses direction of dependence dict
    >>> d = {'a': (1, 2), 'b': (2, 3), 'c':()}
    >>> reverse_dict(d)  # doctest: +SKIP
    {1: ('a',), 2: ('a', 'b'), 3: ('b',)}

    :note: dict order are not deterministic. As we iterate on the
        input dict, it make the output of this function depend on the
        dict order. So this function output order should be considered
        as undeterministic.
    """
    result = OrderedDict()
    for key in d:
        for val in d[key]:
            result[val] = result.get(val, tuple()) + (key,)
    return result


# Taken from toolz
# Avoids licensing issues because this version was authored by Matthew Rocklin
def groupby(func, seq):
    """ Group a collection by a key function
    >>> names = ['Alice', 'Bob', 'Charlie', 'Dan', 'Edith', 'Frank']
    >>> groupby(len, names)  # doctest: +SKIP
    {3: ['Bob', 'Dan'], 5: ['Alice', 'Edith', 'Frank'], 7: ['Charlie']}
    >>> iseven = lambda x: x % 2 == 0
    >>> groupby(iseven, [1, 2, 3, 4, 5, 6, 7, 8])  # doctest: +SKIP
    {False: [1, 3, 5, 7], True: [2, 4, 6, 8]}
    See Also:
        ``countby``
    """

    d = OrderedDict()
    for item in seq:
        key = func(item)
        if key not in d:
            d[key] = list()
        d[key].append(item)
    return d


def typename(type):
    """Get the name of `type`.
    Parameters
    ----------
    type : Union[Type, Tuple[Type]]
    Returns
    -------
    str
        The name of `type` or a tuple of the names of the types in `type`.
    Examples
    --------
    >>> typename(int)
    'int'
    >>> typename((int, float))
    '(int, float)'
    """
    try:
        return type.__name__
    except AttributeError:
        if len(type) == 1:
            return typename(*type)
        return '(%s)' % ', '.join(map(typename, type))


# VARIADIC


class VariadicSignatureType(type):
    # checking if subclass is a subclass of self
    def __subclasscheck__(self, subclass):
        other_type = (subclass.variadic_type if isvariadic(subclass)
                      else (subclass,))
        return subclass is self or all(
            issubclass(other, self.variadic_type) for other in other_type
        )

    def __eq__(self, other):
        """
        Return True if other has the same variadic type
        Parameters
        ----------
        other : object (type)
            The object (type) to check
        Returns
        -------
        bool
            Whether or not `other` is equal to `self`
        """
        return (isvariadic(other) and
                set(self.variadic_type) == set(other.variadic_type))

    def __hash__(self):
        return hash((type(self), frozenset(self.variadic_type)))


def isvariadic(obj):
    """Check whether the type `obj` is variadic.
    Parameters
    ----------
    obj : type
        The type to check
    Returns
    -------
    bool
        Whether or not `obj` is variadic
    Examples
    --------
    >>> isvariadic(int)
    False
    >>> isvariadic(Variadic[int])
    True
    """
    return isinstance(obj, VariadicSignatureType)


class VariadicSignatureMeta(type):
    """A metaclass that overrides ``__getitem__`` on the class. This is used to
    generate a new type for Variadic signatures. See the Variadic class for
    examples of how this behaves.
    """

    def __getitem__(self, variadic_type):
        if isinstance(variadic_type, type):
            variadic_type = (variadic_type,)
        elif not (
            isinstance(variadic_type, tuple)
            and variadic_type
            and all(isinstance(item, type) for item in variadic_type)
        ):
            raise ValueError(
                "Variadic types must be a type or non-empty tuple of types "
                "(Variadic[int] or Variadic[(int, float)])."
            )

        return VariadicSignatureType(
            'Variadic[%s]' % typename(variadic_type),
            (),
            dict(variadic_type=variadic_type, __slots__=())
        )


class Variadic(metaclass=VariadicSignatureMeta):
    """A class whose getitem method can be used to generate a new type
    representing a specific variadic signature.
    Examples
    --------
    >>> Variadic[int].__name__  # any number of int arguments
    'Variadic[int]'
    >>> Variadic[(int, str)].__name__  # any number of one of int or str arguments
    'Variadic[(int, str)]'
    >>> issubclass(int, Variadic[int])
    True
    >>> issubclass(int, Variadic[(int, str)])
    True
    >>> issubclass(str, Variadic[(int, str)])
    True
    >>> issubclass(float, Variadic[(int, str)])
    False
    """


class AmbiguityWarning(Warning):
    pass


# CONFLICT


def supercedes(a, b):
    """ A is consistent and strictly more specific than B """
    if len(a) < len(b):
        # only case is if a is empty and b is variadic
        return not a and len(b) == 1 and isvariadic(b[-1])
    elif len(a) == len(b):
        return all(map(issubclass, a, b))
    else:
        # len(a) > len(b)
        p1 = 0
        p2 = 0
        while p1 < len(a) and p2 < len(b):
            cur_a = a[p1]
            cur_b = b[p2]
            if not (isvariadic(cur_a) or isvariadic(cur_b)):
                if not issubclass(cur_a, cur_b):
                    return False
                p1 += 1
                p2 += 1
            elif isvariadic(cur_a):
                assert p1 == len(a) - 1
                return p2 == len(b) - 1 and issubclass(cur_a, cur_b)
            elif isvariadic(cur_b):
                assert p2 == len(b) - 1
                if not issubclass(cur_a, cur_b):
                    return False
                p1 += 1
        return p2 == len(b) - 1 and p1 == len(a)


def consistent(a, b):
    """ It is possible for an argument list to satisfy both A and B """

    # Need to check for empty args
    if not a:
        return not b or isvariadic(b[0])
    if not b:
        return not a or isvariadic(a[0])

    # Non-empty args check for mutual subclasses
    if len(a) == len(b):
        return all(issubclass(aa, bb) or issubclass(bb, aa)
                   for aa, bb in zip(a, b))
    else:
        p1 = 0
        p2 = 0
        while p1 < len(a) and p2 < len(b):
            cur_a = a[p1]
            cur_b = b[p2]
            if not issubclass(cur_b, cur_a) and not issubclass(cur_a, cur_b):
                return False
            if not (isvariadic(cur_a) or isvariadic(cur_b)):
                p1 += 1
                p2 += 1
            elif isvariadic(cur_a):
                p2 += 1
            elif isvariadic(cur_b):
                p1 += 1
        # We only need to check for variadic ends
        # Variadic types are guaranteed to be the last element
        return (isvariadic(cur_a) and p2 == len(b) or
                isvariadic(cur_b) and p1 == len(a))


def ambiguous(a, b):
    """ A is consistent with B but neither is strictly more specific """
    return consistent(a, b) and not (supercedes(a, b) or supercedes(b, a))


def ambiguities(signatures):
    """ All signature pairs such that A is ambiguous with B """
    signatures = list(map(tuple, signatures))
    return set((a, b) for a in signatures for b in signatures
               if hash(a) < hash(b)
               and ambiguous(a, b)
               and not any(supercedes(c, a) and supercedes(c, b)
                           for c in signatures))


def super_signature(signatures):
    """ A signature that would break ambiguities """
    n = len(signatures[0])
    assert all(len(s) == n for s in signatures)

    return [max([type.mro(sig[i]) for sig in signatures], key=len)[0]
            for i in range(n)]


def edge(a, b, tie_breaker=hash):
    """ A should be checked before B
    Tie broken by tie_breaker, defaults to ``hash``
    """
    # A either supercedes B and B does not supercede A or if B does then call
    # tie_breaker
    return supercedes(a, b) and (
            not supercedes(b, a) or tie_breaker(a) > tie_breaker(b)
    )


def ordering(signatures):
    """ A sane ordering of signatures to check, first to last
    Topoological sort of edges as given by ``edge`` and ``supercedes``
    """
    signatures = list(map(tuple, signatures))
    edges = [(a, b) for a in signatures for b in signatures if edge(a, b)]
    edges = groupby(lambda x: x[0], edges)
    for s in signatures:
        if s not in edges:
            edges[s] = []
    edges = dict((k, [b for a, b in v]) for k, v in edges.items())
    return _toposort(edges)


# DISPATCHER
from warnings import warn
import inspect
import itertools as itl


class MDNotImplementedError(NotImplementedError):
    """ A NotImplementedError for multiple dispatch """


def ambiguity_warn(dispatcher, ambiguities):
    """ Raise warning when ambiguity is detected
    Parameters
    ----------
    dispatcher : Dispatcher
        The dispatcher on which the ambiguity was detected
    ambiguities : set
        Set of type signature pairs that are ambiguous within this dispatcher
    See Also:
        Dispatcher.add
        warning_text
    """
    warn(warning_text(dispatcher.name, ambiguities), AmbiguityWarning)


def halt_ordering():
    """Deprecated interface to temporarily disable ordering.
    """
    warn(
        'halt_ordering is deprecated, you can safely remove this call.',
        DeprecationWarning,
    )


def restart_ordering(on_ambiguity=ambiguity_warn):
    """Deprecated interface to temporarily resume ordering.
    """
    warn(
        'restart_ordering is deprecated, if you would like to eagerly order'
        'the dispatchers, you should call the ``reorder()`` method on each'
        ' dispatcher.',
        DeprecationWarning,
    )


def variadic_signature_matches_iter(types, full_signature):
    """Check if a set of input types matches a variadic signature.
    Notes
    -----
    The algorithm is as follows:
    Initialize the current signature to the first in the sequence
    For each type in `types`:
        If the current signature is variadic
            If the type matches the signature
                yield True
            Else
                Try to get the next signature
                If no signatures are left we can't possibly have a match
                    so yield False
        Else
            yield True if the type matches the current signature
            Get the next signature
    """
    sigiter = iter(full_signature)
    sig = next(sigiter)
    for typ in types:
        matches = issubclass(typ, sig)
        yield matches
        if not isvariadic(sig):
            # we're not matching a variadic argument, so move to the next
            # element in the signature
            sig = next(sigiter)
    else:
        try:
            sig = next(sigiter)
        except StopIteration:
            assert isvariadic(sig)
            yield True
        else:
            # We have signature items left over, so all of our arguments
            # haven't matched
            yield False


def variadic_signature_matches(types, full_signature):
    # No arguments always matches a variadic signature
    assert full_signature
    return all(variadic_signature_matches_iter(types, full_signature))


class Dispatcher(object):
    """ Dispatch methods based on type signature
    Use ``dispatch`` to add implementations
    Examples
    --------
    >>> @overload(int)
    ... def f(x):
    ...     return x + 1
    >>> @overload(float)
    ... def f(x):
    ...     return x - 1
    >>> f(3)
    4
    >>> f(3.0)
    2.0
    """
    __slots__ = '__name__', 'name', 'funcs', '_ordering', '_cache', 'doc', '_min_args'

    def __init__(self, name, doc=None):
        self.name = self.__name__ = name
        self.funcs = {}
        self.doc = doc

        self._cache = {}
        # signature -> number of leading required (non-default) parameters,
        # so a call with fewer args can still match when the omitted trailing
        # parameters are optional. See dispatch_iter().
        self._min_args = {}

    def register(self, *types, **kwargs):
        """ register dispatcher with new implementation
        >>> f = Dispatcher('f')
        >>> @f.register(int)
        ... def inc(x):
        ...     return x + 1
        >>> @f.register(float)
        ... def dec(x):
        ...     return x - 1
        >>> @f.register(list)
        ... @f.register(tuple)
        ... def reverse(x):
        ...     return x[::-1]
        >>> f(1)
        2
        >>> f(1.0)
        0.0
        >>> f([1, 2, 3])
        [3, 2, 1]
        """

        def _df(func):
            self.add(types, func, **kwargs)
            return func

        return _df

    @classmethod
    def get_func_params(cls, func):
        if hasattr(inspect, "signature"):
            sig = inspect.signature(func)
            return sig.parameters.values()

    @classmethod
    def get_func_annotations(cls, func):
        """ get annotations of function positional parameters
        """
        params = cls.get_func_params(func)
        if params:
            Parameter = inspect.Parameter

            params = (param for param in params
                      if param.kind in
                      (Parameter.POSITIONAL_ONLY,
                       Parameter.POSITIONAL_OR_KEYWORD))

            annotations = tuple(
                param.annotation
                for param in params)

            if all(ann is not Parameter.empty for ann in annotations):
                return annotations

    @classmethod
    def _required_arg_count(cls, func):
        """ Count leading positional parameters that have no default.

        These are the arguments a caller must supply; parameters after them are
        optional, which lets a shorter call match a longer signature. Returns
        None if the function's signature can't be introspected.
        """
        params = cls.get_func_params(func)
        if params is None:
            return None

        Parameter = inspect.Parameter
        count = 0
        for param in params:
            if param.kind in (Parameter.POSITIONAL_ONLY,
                              Parameter.POSITIONAL_OR_KEYWORD):
                if param.default is Parameter.empty:
                    count += 1
        return count

    def add(self, signature, func):
        """ Add new types/method pair to dispatcher
        >>> D = Dispatcher('add')
        >>> D.add((int, int), lambda x, y: x + y)
        >>> D.add((float, float), lambda x, y: x + y)
        >>> D(1, 2)
        3
        >>> D(1, 2.0)  # doctest: +IGNORE_EXCEPTION_DETAIL
        Traceback (most recent call last):
        ...
        NotImplementedError: Could not find signature for add: <int, float>

        When ``add`` detects a warning it calls the ``on_ambiguity`` callback
        with a dispatcher/itself, and a set of ambiguous type signature pairs
        as inputs.  See ``ambiguity_warn`` for an example.
        """
        # Handle annotations
        if not signature:
            annotations = self.get_func_annotations(func)
            if annotations:
                signature = annotations

        # Handle union types
        if any(isinstance(typ, tuple) for typ in signature):
            for typs in expand_tuples(signature):
                self.add(typs, func)
            return

        new_signature = []

        for index, typ in enumerate(signature, start=1):
            if not isinstance(typ, (type, list)):
                str_sig = ', '.join(c.__name__ if isinstance(c, type)
                                    else str(c) for c in signature)
                raise TypeError("Tried to dispatch on non-type: %s\n"
                                "In signature: <%s>\n"
                                "In function: %s" %
                                (typ, str_sig, self.name))

            # handle variadic signatures
            if isinstance(typ, list):
                if index != len(signature):
                    raise TypeError(
                        'Variadic signature must be the last element'
                    )

                if len(typ) != 1:
                    raise TypeError(
                        'Variadic signature must contain exactly one element. '
                        'To use a variadic union type place the desired types '
                        'inside of a tuple, e.g., [(int, str)]'
                    )
                new_signature.append(Variadic[typ[0]])
            else:
                new_signature.append(typ)

        sig = tuple(new_signature)
        self.funcs[sig] = func
        required = self._required_arg_count(func)
        # Fall back to the full length (exact-match only) when introspection
        # fails, so an un-inspectable func never gains looser matching.
        self._min_args[sig] = required if required is not None else len(sig)
        self._cache.clear()

        try:
            del self._ordering
        except AttributeError:
            pass

    @property
    def ordering(self):
        try:
            return self._ordering
        except AttributeError:
            return self.reorder()

    def reorder(self, on_ambiguity=ambiguity_warn):
        self._ordering = od = ordering(self.funcs)
        amb = ambiguities(self.funcs)
        if amb:
            on_ambiguity(self, amb)
        return od

    def __call__(self, *args, **kwargs):
        types = tuple([type(arg) for arg in args])
        try:
            func = self._cache[types]
        except KeyError:
            func = self.dispatch(*types)
            if not func:
                raise NotImplementedError(
                    'Could not find signature for %s: <%s>' %
                    (self.name, str_signature(types)))
            self._cache[types] = func
        try:
            return func(*args, **kwargs)

        except MDNotImplementedError:
            funcs = self.dispatch_iter(*types)
            next(funcs)  # burn first
            for func in funcs:
                try:
                    return func(*args, **kwargs)
                except MDNotImplementedError:
                    pass

            raise NotImplementedError(
                "Matching functions for "
                "%s: <%s> found, but none completed successfully" % (
                    self.name, str_signature(types),
                ),
            )

    def __str__(self):
        return "<dispatched %s>" % self.name

    __repr__ = __str__

    def dispatch(self, *types):
        """Deterimine appropriate implementation for this type signature
        This method is internal.  Users should call this object as a function.
        Implementation resolution occurs within the ``__call__`` method.
        >>> @overload(int)
        ... def inc(x):
        ...     return x + 1
        >>> implementation = inc.dispatch(int)
        >>> implementation(3)
        4
        >>> print(inc.dispatch(float))
        None

        See Also:
          ``multipledispatch.conflict`` - module to determine resolution order
        """

        if types in self.funcs:
            return self.funcs[types]

        try:
            return next(self.dispatch_iter(*types))
        except StopIteration:
            return None

    def dispatch_iter(self, *types):

        n = len(types)
        for signature in self.ordering:
            if len(signature) == n and all(map(issubclass, types, signature)):
                result = self.funcs[signature]
                yield result
            elif len(signature) and isvariadic(signature[-1]):
                if variadic_signature_matches(types, signature):
                    result = self.funcs[signature]
                    yield result

        # Default-honoring fallback: allow a call to match a *longer* signature
        # when the omitted trailing parameters are optional (have defaults) and
        # the supplied prefix matches. This is strictly additive -- it only ever
        # considers signatures longer than the call (len > n), which the passes
        # above never match, so no existing dispatch result changes.
        for signature in self.ordering:
            m = len(signature)
            if m <= n or isvariadic(signature[-1]):
                continue
            if self._min_args.get(signature, m) <= n and \
                    all(issubclass(typ, sig) for typ, sig in zip(types, signature)):
                yield self.funcs[signature]

    def resolve(self, types):
        """ Deterimine appropriate implementation for this type signature
        .. deprecated:: 0.4.4
            Use ``dispatch(*types)`` instead
        """
        warn("resolve() is deprecated, use dispatch(*types)",
             DeprecationWarning)

        return self.dispatch(*types)

    def __getstate__(self):
        return {'name': self.name,
                'funcs': self.funcs}

    def __setstate__(self, d):
        self.name = d['name']
        self.funcs = d['funcs']
        self._ordering = ordering(self.funcs)
        self._cache = dict()
        self._min_args = {}
        for sig, func in self.funcs.items():
            required = self._required_arg_count(func)
            self._min_args[sig] = required if required is not None else len(sig)

    @property
    def __doc__(self):
        docs = ["Multiply dispatched method: %s" % self.name]

        if self.doc:
            docs.append(self.doc)

        other = []
        for sig in self.ordering[::-1]:
            func = self.funcs[sig]
            if func.__doc__:
                s = 'Inputs: <%s>\n' % str_signature(sig)
                s += '-' * len(s) + '\n'
                s += func.__doc__.strip()
                docs.append(s)
            else:
                other.append(str_signature(sig))

        if other:
            docs.append('Other signatures:\n    ' + '\n    '.join(other))

        return '\n\n'.join(docs)

    def _help(self, *args):
        return self.dispatch(*map(type, args)).__doc__

    def help(self, *args, **kwargs):
        """ Print docstring for the function corresponding to inputs """
        print(self._help(*args))

    def _source(self, *args):
        func = self.dispatch(*map(type, args))
        if not func:
            raise TypeError("No function found")
        return source(func)

    def source(self, *args, **kwargs):
        """ Print source code for the function corresponding to inputs """
        print(self._source(*args))


def source(func):
    s = 'File: %s\n\n' % inspect.getsourcefile(func)
    s = s + inspect.getsource(func)
    return s


class _BoundMethodDispatcher(object):
    """Per-instance bound view of a MethodDispatcher without mutating descriptor state."""
    __slots__ = ('_dispatcher', 'obj', 'cls')

    def __init__(self, dispatcher, obj, cls):
        self._dispatcher = dispatcher
        self.obj = obj
        self.cls = cls

    def __call__(self, *args, **kwargs):
        return self._dispatcher(self.obj, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._dispatcher, name)


class MethodDispatcher(Dispatcher):
    """ Dispatch methods based on type signature
    See Also:
        Dispatcher
    """
    __slots__ = ()

    @classmethod
    def get_func_params(cls, func):
        if hasattr(inspect, "signature"):
            sig = inspect.signature(func)
            return itl.islice(sig.parameters.values(), 1, None)

    def __get__(self, instance, owner):
        if instance is None:
            return self
        return _BoundMethodDispatcher(self, instance, owner)

    def __call__(self, instance, *args, **kwargs):
        types = tuple(type(arg) for arg in args)
        try:
            func = self._cache[types]
        except KeyError:
            func = self.dispatch(*types)
            if not func:
                raise NotImplementedError('Could not find signature for %s: <%s>' %
                                          (self.name, str_signature(types)))
            self._cache[types] = func
        return func(instance, *args, **kwargs)


def str_signature(sig):
    """ String representation of type signature
    >>> str_signature((int, float))
    'int, float'
    """
    return ', '.join(cls.__name__ for cls in sig)


def warning_text(name, amb):
    """ The text for ambiguity warnings """
    text = "\nAmbiguities exist in dispatched function %s\n\n" % (name)
    text += "The following signatures may result in ambiguous behavior:\n"
    for pair in amb:
        text += "\t" + \
                ', '.join('[' + str_signature(s) + ']' for s in pair) + "\n"
    text += "\n\nConsider making the following additions:\n\n"
    text += '\n\n'.join(['@overload(' + str_signature(super_signature(s))
                         + ')\ndef %s(...)' % name for s in amb])
    return text


# CORE
import sys

global_namespace = dict()


def overload(*types, **kwargs):
    """ Dispatch function on the types of the inputs
    Supports dispatch on all non-keyword arguments.
    Collects implementations based on the function name.  Ignores namespaces.
    If ambiguous type signatures occur a warning is raised when the function is
    defined suggesting the additional method to break the ambiguity.
    Examples
    --------
    >>> @overload(int)
    ... def f(x):
    ...     return x + 1
    >>> @overload(float)
    ... def f(x):
    ...     return x - 1
    >>> f(3)
    4
    >>> f(3.0)
    2.0

    Specify an isolated namespace with the namespace keyword argument
    >>> my_namespace = dict()
    >>> @overload(int, namespace=my_namespace)
    ... def foo(x):
    ...     return x + 1

    Dispatch on instance methods within classes
    >>> class MyClass(object):
    ...     @overload(list)
    ...     def __init__(self, data):
    ...         self.data = data
    ...     @overload(int)
    ...     def __init__(self, datum):
    ...         self.data = [datum]
    """
    namespace = kwargs.get('namespace', global_namespace)

    types = tuple(types)

    def _df(func):
        name = func.__name__

        if ismethod(func):
            dispatcher = inspect.currentframe().f_back.f_locals.get(
                name,
                MethodDispatcher(name),
            )
        else:
            if name not in namespace:
                namespace[name] = Dispatcher(name)
            dispatcher = namespace[name]

        dispatcher.add(types, func)
        return dispatcher

    return _df


def ismethod(func):
    """ Is func a method?
    Note that this has to work as the method is defined but before the class is
    defined.  At this stage methods look like functions.
    """
    if hasattr(inspect, "signature"):
        signature = inspect.signature(func)
        return signature.parameters.get('self', None) is not None
    else:
        if sys.version_info.major < 3:
            spec = inspect.getargspec(func)
        else:
            spec = inspect.getfullargspec(func)
        return spec and spec.args and spec.args[0] == 'self'

class PydrawError(Exception):
    """Base exception for errors raised by the public pyDraw API."""


class InvalidArgumentError(PydrawError, ValueError):
    """An argument has an invalid type, value or format."""


class UnsupportedError(PydrawError):
    """The object or backend does not support the requested operation."""

# from pydraw.errors import *


def verify_type(obj, required_type):
    """
    Verify that an object's exact type matches ``required_type``.

    ``None`` is rejected unless ``None`` (or ``type(None)``) is explicitly
    included in ``required_type``, e.g. ``(int, None)``.

    :param obj: the object to check
    :param required_type: the expected type or tuple of allowed types
    :return: True if the object matches ``required_type``, else False
    """

    if type(required_type) is tuple and len(required_type) > 0:
        for allowed_type in required_type:
            if allowed_type is None:
                if obj is None:
                    return True
            elif type(obj) is allowed_type:
                return True
        return False

    if required_type is None:
        return obj is None
    return type(obj) is required_type


def verify(*args):
    """
    Validate a list of values against expected types.

    :param args: a list of objects and types, ex: (some_number, float, some_location, Location)
    :return: None when every object meets its expected type.
    :raises InvalidArgumentError: if the arguments are not object/type pairs or
        an object does not meet its expected type.
    """
    if len(args) % 2 != 0:
        raise InvalidArgumentError(
            'verify(): arguments must be provided as object/type pairs.'
        )

    for i in range(0, len(args), 2):
        obj = args[i]
        expected_type = args[i+1]
        # print(f'Obj: {obj}, Expected Type: {expected_type}, Meets: {verify_type(obj, expected_type)}')

        if not verify_type(obj, expected_type):
            raise InvalidArgumentError(
                f'verify(): expected {expected_type}; received {type(obj)} ({obj!r}).'
            )


def verify_keywords(kwargs, allowed, method: str, case_sensitive: bool = True):
    """
    Reject keywords that are not recognized by a manually parsed API.

    :param kwargs: the keyword mapping passed to the method
    :param allowed: the supported keyword names
    :param method: the method name to include in an error
    :param case_sensitive: whether keyword-name matching is case-sensitive
    """

    allowed = set(allowed)
    for keyword in kwargs:
        comparison = keyword if case_sensitive else keyword.lower()
        if comparison not in allowed:
            raise InvalidArgumentError(f"{method}: unknown keyword '{keyword}'.")

"""
pydraw.serial -- turning pydraw's own value types into JSON and back.

Nothing here knows about networking. json.dumps takes `default=encode` and
json.loads takes `object_hook=decode`; anything else that wants to write a value
to a file gets the same for free.
"""

__all__ = ['serializable', 'encode', 'decode', 'is_serializable', 'TAG', 'VALUE']

# Short, because these ride along with every value that uses them. '~' is not a
# character anybody puts in a state key by accident, and a game that does is still
# safe -- see decode().
TAG = '~'
VALUE = 'v'

#: tag name -> the class that answers to it, filled in by @serializable
_TYPES = {}


def serializable(cls=None, *, name: str = None):
    """
    Register a value type as something pydraw can send and rebuild.

    Usable bare (@serializable) or with a name (@serializable(name='Color')). The
    name is what travels, so it is the thing to keep stable -- renaming the class
    is free, renaming the tag is a change to the wire.
    """

    def register(target):
        for required in ('__serialize__', '__deserialize__'):
            if not hasattr(target, required):
                raise TypeError(
                    f'{target.__name__} cannot be serializable without '
                    f'{required}(); see pydraw/serial.py for the two methods.')

        tag = name if name is not None else target.__name__
        existing = _TYPES.get(tag)
        if existing is not None and existing is not target:
            raise TypeError(
                f'two classes both want to travel as {tag!r}: '
                f'{existing.__name__} and {target.__name__}. Give one of them '
                f'@serializable(name=...) of its own.')

        _TYPES[tag] = target
        return target

    return register if cls is None else register(cls)


def is_serializable(value) -> bool:
    """Whether this particular object can go on the wire and come back itself."""
    return type(value) in _TYPES.values()


def encode(value):
    """
    json.dumps(default=...): a registered value as the tagged form.

    json only calls this for what it could not handle itself, so numbers, strings
    and containers never reach here and pay nothing.
    """
    for tag, cls in _TYPES.items():
        if type(value) is cls:
            return {TAG: tag, VALUE: value.__serialize__()}

    # The thing they actually want is for each player to draw one of their own, we don't encourage
    # the lazy way of just trying to serialize the renderables themselves.
    if hasattr(value, '_screen'):
        advice = ('a sprite belongs to the screen it was drawn on, and every other '
                  'player has a screen of their own -- send what they need to draw '
                  'it (a position, a size, a color) rather than the object')
    else:
        advice = ('only numbers, strings, lists, dicts and pydraw values (Color, '
                  'Location) can go on the wire')

    raise TypeError(f'a {type(value).__name__} cannot be sent to other '
                    f'players: {advice}.')


def decode(mapping: dict):
    """
    json.loads(object_hook=...): the tagged form back into the real thing.

    Deliberately fussy. This runs on every dict that arrives, including ones a game
    made itself, so it rebuilds only what is exactly the shape encode() writes and
    names a type we actually know. A game whose own state happens to hold a '~' key
    is left alone rather than mangled.
    """
    if len(mapping) != 2 or TAG not in mapping or VALUE not in mapping:
        return mapping

    cls = _TYPES.get(mapping[TAG])
    if cls is None:
        return mapping

    try:
        return cls.__deserialize__(mapping[VALUE])
    except Exception:                                        # noqa: BLE001
        # Rebuilding failed, so the payload is not what this tag promised. Handing
        # back the plain dict keeps one odd value from ending the whole game.
        return mapping

# from pydraw.errors import *
from typing import Tuple, Union, cast, overload as _overload
# from pydraw.serial import serializable


@serializable
class Color:
    """
    An immutable class that contains a color values, usually by name or RGB.
    """

    NONE = None

    @_overload
    def __init__(self, __name: str) -> None: ...

    @_overload
    def __init__(self, __rgb: Tuple[int, int, int]) -> None: ...

    @_overload
    def __init__(self, __r: int, __g: int, __b: int) -> None: ...

    def __init__(self, *args):
        if len(args) not in (1, 3):
            raise InvalidArgumentError(
                'Color(): supply a color name, hex string, RGB tuple or three RGB channels.'
            )

        self._name = None
        self._hex_value = None

        if len(args) == 3 or type(args[0]) is tuple:
            rgb = args if len(args) == 3 else args[0]
            if len(rgb) != 3:
                raise InvalidArgumentError(
                    'Color(): RGB tuples must contain exactly three values (R, G, B).'
                )
            for channel in rgb:
                if type(channel) is not int:
                    raise InvalidArgumentError(
                        f'Color(): expected an integer RGB channel, received {channel!r}.'
                    )
                if not 0 <= channel <= 255:
                    raise InvalidArgumentError(
                        f'Color(): RGB values must be between 0 and 255. Received {rgb}.'
                    )
            self._r, self._g, self._b = rgb
            self._mode = 0
            return

        value = args[0]
        if type(value) is not str:
            raise InvalidArgumentError(f'Color(): expected a string or RGB tuple, received {value!r}.')

        if value.startswith('#'):
            digits = value[1:]
            if len(digits) not in (3, 6) or any(c not in '0123456789abcdefABCDEF' for c in digits):
                raise InvalidArgumentError(
                    f"Color(): expected three or six hexadecimal digits after '#', received {value!r}."
                )
            if len(digits) == 3:
                digits = ''.join(c * 2 for c in digits)
            self._r, self._g, self._b = (int(digits[i:i + 2], 16) for i in (0, 2, 4))
            self._hex_value = value
            self._mode = 2
            return

        self._name = value
        self._mode = 1
        if value == '':
            self._r, self._g, self._b = -1, -1, -1
        else:
            rgb = _COLOR_TABLE.get(value.strip().lower().replace(' ', ''))
            if rgb is None:
                raise InvalidArgumentError(f"Color(): unknown color name '{value}'.")
            self._r, self._g, self._b = rgb

    @staticmethod
    def _require_solid(color, method):
        """Reject absent colors before they reach an RGB-only render property."""
        if type(color) is not Color:
            raise InvalidArgumentError(f'{method}: expected a Color, received {color!r}.')
        if color == Color.NONE:
            raise InvalidArgumentError(
                f'{method}: choose a color such as Color("blue"). Color.NONE is unsupported here.'
            )

    def __value__(self) -> Union[Tuple[int, int, int], str]:
        """
        Retrieve the original color representation.

        :return:
        """
        if self._mode == 0:
            return self.red(), self.green(), self.blue()
        elif self._mode == 1:
            return cast(str, self._name)
        else:
            return cast(str, self._hex_value)

    def red(self):
        """
        Get the red property.

        :return: r
        """
        return self._r

    def green(self):
        """
        Get the green property

        :return: g
        """
        return self._g

    def blue(self):
        """
        Get the blue property

        :return: b
        """
        return self._b

    def rgb(self):
        """
        Get the RGB tuple

        :return: tuple (R, G, B)
        """
        return self.red(), self.green(), self.blue()

    def name(self):
        """
        Get the name of the color (only if defined)

        :return: color or None
        """

        return self._name

    def hex(self):
        """
        Get the hex of the color (only if defined)

        :return: hex_value or None
        """
        return self._hex_value

    def clone(self):
        """
        Clone this color!

        :return: a clone.
        """

        return Color(self.__value__())

    def __str__(self):
        return str(self.__value__())

    def __eq__(self, other):
        if type(other) is not Color:
            return False

        return other.rgb() == self.rgb()

    def __hash__(self):
        return hash(self.rgb())

    @staticmethod
    def all():
        """
        Return one Color for every canonical name in the color table.

        :return: a tuple containing all named Colors
        """

        return _ALL_COLORS

    @staticmethod
    def random():
        """
        Retrieve a random named Color from the full color table.

        :return: a randomly selected Color
        """

        import random
        return random.choice(_ALL_COLORS).clone()

    def __serialize__(self):
        """
        How this color was asked for, so it arrives asked for the same way.

        Sending the rgb of every color would be simpler and would compare equal
        -- Color('red') and Color(255, 0, 0) already do -- but a named color that
        turned into numbers in transit would print as '(255, 0, 0)' on every other
        machine, and that is a difference somebody would eventually have to chase.
        """
        if self._mode == 1:
            return self._name
        if self._mode == 2:
            return self._hex_value
        return [self._r, self._g, self._b]

    @classmethod
    def __deserialize__(cls, data):
        # Whatever arrived under a Color tag, so it is checked rather than trusted.
        # The constructor turns down anything else on its own, and pydraw.serial
        # treats that as "not really a Color" and hands back the plain dict.
        if isinstance(data, (list, tuple)):
            return cls(*data)
        if isinstance(data, str):
            return cls(data)
        raise ValueError(f'a Color is a name, a hex string, or three numbers; '
                         f'received {data!r}')

    def __repr__(self):
        """
        The unambiguous form -- what you would type to get this Color back.

        Kept apart from __str__, which is the plain one a person reads: there, a
        named color is simply its name. This is what turns up in an error message
        and in a debugger, where 'red' on its own does not even say it is a Color.
        """
        if self._mode == 0:
            return f'Color({self._r}, {self._g}, {self._b})'
        return f'Color({str(self)!r})'


Color.NONE = Color('')

# Static normalized-name -> (r, g, b) table (0-255) covering Tk's full color
# database, generated via winfo_rgb. Keys are lowercased with spaces stripped.
_COLOR_TABLE = {
    'aliceblue': (240, 248, 255),
    'antiquewhite': (250, 235, 215),
    'antiquewhite1': (255, 239, 219),
    'antiquewhite2': (238, 223, 204),
    'antiquewhite3': (205, 192, 176),
    'antiquewhite4': (139, 131, 120),
    'aquamarine': (127, 255, 212),
    'aquamarine1': (127, 255, 212),
    'aquamarine2': (118, 238, 198),
    'aquamarine3': (102, 205, 170),
    'aquamarine4': (69, 139, 116),
    'azure': (240, 255, 255),
    'azure1': (240, 255, 255),
    'azure2': (224, 238, 238),
    'azure3': (193, 205, 205),
    'azure4': (131, 139, 139),
    'beige': (245, 245, 220),
    'bisque': (255, 228, 196),
    'bisque1': (255, 228, 196),
    'bisque2': (238, 213, 183),
    'bisque3': (205, 183, 158),
    'bisque4': (139, 125, 107),
    'black': (0, 0, 0),
    'blanchedalmond': (255, 235, 205),
    'blue': (0, 0, 255),
    'blue1': (0, 0, 255),
    'blue2': (0, 0, 238),
    'blue3': (0, 0, 205),
    'blue4': (0, 0, 139),
    'blueviolet': (138, 43, 226),
    'brown': (165, 42, 42),
    'brown1': (255, 64, 64),
    'brown2': (238, 59, 59),
    'brown3': (205, 51, 51),
    'brown4': (139, 35, 35),
    'burlywood': (222, 184, 135),
    'burlywood1': (255, 211, 155),
    'burlywood2': (238, 197, 145),
    'burlywood3': (205, 170, 125),
    'burlywood4': (139, 115, 85),
    'cadetblue': (95, 158, 160),
    'cadetblue1': (152, 245, 255),
    'cadetblue2': (142, 229, 238),
    'cadetblue3': (122, 197, 205),
    'cadetblue4': (83, 134, 139),
    'chartreuse': (127, 255, 0),
    'chartreuse1': (127, 255, 0),
    'chartreuse2': (118, 238, 0),
    'chartreuse3': (102, 205, 0),
    'chartreuse4': (69, 139, 0),
    'chocolate': (210, 105, 30),
    'chocolate1': (255, 127, 36),
    'chocolate2': (238, 118, 33),
    'chocolate3': (205, 102, 29),
    'chocolate4': (139, 69, 19),
    'coral': (255, 127, 80),
    'coral1': (255, 114, 86),
    'coral2': (238, 106, 80),
    'coral3': (205, 91, 69),
    'coral4': (139, 62, 47),
    'cornflowerblue': (100, 149, 237),
    'cornsilk': (255, 248, 220),
    'cornsilk1': (255, 248, 220),
    'cornsilk2': (238, 232, 205),
    'cornsilk3': (205, 200, 177),
    'cornsilk4': (139, 136, 120),
    'crimson': (220, 20, 60),
    'cyan': (0, 255, 255),
    'cyan1': (0, 255, 255),
    'cyan2': (0, 238, 238),
    'cyan3': (0, 205, 205),
    'cyan4': (0, 139, 139),
    'darkblue': (0, 0, 139),
    'darkcyan': (0, 139, 139),
    'darkgoldenrod': (184, 134, 11),
    'darkgoldenrod1': (255, 185, 15),
    'darkgoldenrod2': (238, 173, 14),
    'darkgoldenrod3': (205, 149, 12),
    'darkgoldenrod4': (139, 101, 8),
    'darkgray': (169, 169, 169),
    'darkgreen': (0, 100, 0),
    'darkgrey': (169, 169, 169),
    'darkkhaki': (189, 183, 107),
    'darkmagenta': (139, 0, 139),
    'darkolivegreen': (85, 107, 47),
    'darkolivegreen1': (202, 255, 112),
    'darkolivegreen2': (188, 238, 104),
    'darkolivegreen3': (162, 205, 90),
    'darkolivegreen4': (110, 139, 61),
    'darkorange': (255, 140, 0),
    'darkorange1': (255, 127, 0),
    'darkorange2': (238, 118, 0),
    'darkorange3': (205, 102, 0),
    'darkorange4': (139, 69, 0),
    'darkorchid': (153, 50, 204),
    'darkorchid1': (191, 62, 255),
    'darkorchid2': (178, 58, 238),
    'darkorchid3': (154, 50, 205),
    'darkorchid4': (104, 34, 139),
    'darkred': (139, 0, 0),
    'darksalmon': (233, 150, 122),
    'darkseagreen': (143, 188, 143),
    'darkseagreen1': (193, 255, 193),
    'darkseagreen2': (180, 238, 180),
    'darkseagreen3': (155, 205, 155),
    'darkseagreen4': (105, 139, 105),
    'darkslateblue': (72, 61, 139),
    'darkslategray': (47, 79, 79),
    'darkslategray1': (151, 255, 255),
    'darkslategray2': (141, 238, 238),
    'darkslategray3': (121, 205, 205),
    'darkslategray4': (82, 139, 139),
    'darkslategrey': (47, 79, 79),
    'darkturquoise': (0, 206, 209),
    'darkviolet': (148, 0, 211),
    'deeppink': (255, 20, 147),
    'deeppink1': (255, 20, 147),
    'deeppink2': (238, 18, 137),
    'deeppink3': (205, 16, 118),
    'deeppink4': (139, 10, 80),
    'deepskyblue': (0, 191, 255),
    'deepskyblue1': (0, 191, 255),
    'deepskyblue2': (0, 178, 238),
    'deepskyblue3': (0, 154, 205),
    'deepskyblue4': (0, 104, 139),
    'dimgray': (105, 105, 105),
    'dimgrey': (105, 105, 105),
    'dodgerblue': (30, 144, 255),
    'dodgerblue1': (30, 144, 255),
    'dodgerblue2': (28, 134, 238),
    'dodgerblue3': (24, 116, 205),
    'dodgerblue4': (16, 78, 139),
    'firebrick': (178, 34, 34),
    'firebrick1': (255, 48, 48),
    'firebrick2': (238, 44, 44),
    'firebrick3': (205, 38, 38),
    'firebrick4': (139, 26, 26),
    'floralwhite': (255, 250, 240),
    'forestgreen': (34, 139, 34),
    'gainsboro': (220, 220, 220),
    'ghostwhite': (248, 248, 255),
    'gold': (255, 215, 0),
    'gold1': (255, 215, 0),
    'gold2': (238, 201, 0),
    'gold3': (205, 173, 0),
    'gold4': (139, 117, 0),
    'goldenrod': (218, 165, 32),
    'goldenrod1': (255, 193, 37),
    'goldenrod2': (238, 180, 34),
    'goldenrod3': (205, 155, 29),
    'goldenrod4': (139, 105, 20),
    'gray': (128, 128, 128),
    'gray0': (0, 0, 0),
    'gray1': (3, 3, 3),
    'gray10': (26, 26, 26),
    'gray100': (255, 255, 255),
    'gray11': (28, 28, 28),
    'gray12': (31, 31, 31),
    'gray13': (33, 33, 33),
    'gray14': (36, 36, 36),
    'gray15': (38, 38, 38),
    'gray16': (41, 41, 41),
    'gray17': (43, 43, 43),
    'gray18': (46, 46, 46),
    'gray19': (48, 48, 48),
    'gray2': (5, 5, 5),
    'gray20': (51, 51, 51),
    'gray21': (54, 54, 54),
    'gray22': (56, 56, 56),
    'gray23': (59, 59, 59),
    'gray24': (61, 61, 61),
    'gray25': (64, 64, 64),
    'gray26': (66, 66, 66),
    'gray27': (69, 69, 69),
    'gray28': (71, 71, 71),
    'gray29': (74, 74, 74),
    'gray3': (8, 8, 8),
    'gray30': (77, 77, 77),
    'gray31': (79, 79, 79),
    'gray32': (82, 82, 82),
    'gray33': (84, 84, 84),
    'gray34': (87, 87, 87),
    'gray35': (89, 89, 89),
    'gray36': (92, 92, 92),
    'gray37': (94, 94, 94),
    'gray38': (97, 97, 97),
    'gray39': (99, 99, 99),
    'gray4': (10, 10, 10),
    'gray40': (102, 102, 102),
    'gray41': (105, 105, 105),
    'gray42': (107, 107, 107),
    'gray43': (110, 110, 110),
    'gray44': (112, 112, 112),
    'gray45': (115, 115, 115),
    'gray46': (117, 117, 117),
    'gray47': (120, 120, 120),
    'gray48': (122, 122, 122),
    'gray49': (125, 125, 125),
    'gray5': (13, 13, 13),
    'gray50': (127, 127, 127),
    'gray51': (130, 130, 130),
    'gray52': (133, 133, 133),
    'gray53': (135, 135, 135),
    'gray54': (138, 138, 138),
    'gray55': (140, 140, 140),
    'gray56': (143, 143, 143),
    'gray57': (145, 145, 145),
    'gray58': (148, 148, 148),
    'gray59': (150, 150, 150),
    'gray6': (15, 15, 15),
    'gray60': (153, 153, 153),
    'gray61': (156, 156, 156),
    'gray62': (158, 158, 158),
    'gray63': (161, 161, 161),
    'gray64': (163, 163, 163),
    'gray65': (166, 166, 166),
    'gray66': (168, 168, 168),
    'gray67': (171, 171, 171),
    'gray68': (173, 173, 173),
    'gray69': (176, 176, 176),
    'gray7': (18, 18, 18),
    'gray70': (179, 179, 179),
    'gray71': (181, 181, 181),
    'gray72': (184, 184, 184),
    'gray73': (186, 186, 186),
    'gray74': (189, 189, 189),
    'gray75': (191, 191, 191),
    'gray76': (194, 194, 194),
    'gray77': (196, 196, 196),
    'gray78': (199, 199, 199),
    'gray79': (201, 201, 201),
    'gray8': (20, 20, 20),
    'gray80': (204, 204, 204),
    'gray81': (207, 207, 207),
    'gray82': (209, 209, 209),
    'gray83': (212, 212, 212),
    'gray84': (214, 214, 214),
    'gray85': (217, 217, 217),
    'gray86': (219, 219, 219),
    'gray87': (222, 222, 222),
    'gray88': (224, 224, 224),
    'gray89': (227, 227, 227),
    'gray9': (23, 23, 23),
    'gray90': (229, 229, 229),
    'gray91': (232, 232, 232),
    'gray92': (235, 235, 235),
    'gray93': (237, 237, 237),
    'gray94': (240, 240, 240),
    'gray95': (242, 242, 242),
    'gray96': (245, 245, 245),
    'gray97': (247, 247, 247),
    'gray98': (250, 250, 250),
    'gray99': (252, 252, 252),
    'green': (0, 128, 0),
    'green1': (0, 255, 0),
    'green2': (0, 238, 0),
    'green3': (0, 205, 0),
    'green4': (0, 139, 0),
    'greenyellow': (173, 255, 47),
    'grey': (128, 128, 128),
    'grey0': (0, 0, 0),
    'grey1': (3, 3, 3),
    'grey10': (26, 26, 26),
    'grey100': (255, 255, 255),
    'grey11': (28, 28, 28),
    'grey12': (31, 31, 31),
    'grey13': (33, 33, 33),
    'grey14': (36, 36, 36),
    'grey15': (38, 38, 38),
    'grey16': (41, 41, 41),
    'grey17': (43, 43, 43),
    'grey18': (46, 46, 46),
    'grey19': (48, 48, 48),
    'grey2': (5, 5, 5),
    'grey20': (51, 51, 51),
    'grey21': (54, 54, 54),
    'grey22': (56, 56, 56),
    'grey23': (59, 59, 59),
    'grey24': (61, 61, 61),
    'grey25': (64, 64, 64),
    'grey26': (66, 66, 66),
    'grey27': (69, 69, 69),
    'grey28': (71, 71, 71),
    'grey29': (74, 74, 74),
    'grey3': (8, 8, 8),
    'grey30': (77, 77, 77),
    'grey31': (79, 79, 79),
    'grey32': (82, 82, 82),
    'grey33': (84, 84, 84),
    'grey34': (87, 87, 87),
    'grey35': (89, 89, 89),
    'grey36': (92, 92, 92),
    'grey37': (94, 94, 94),
    'grey38': (97, 97, 97),
    'grey39': (99, 99, 99),
    'grey4': (10, 10, 10),
    'grey40': (102, 102, 102),
    'grey41': (105, 105, 105),
    'grey42': (107, 107, 107),
    'grey43': (110, 110, 110),
    'grey44': (112, 112, 112),
    'grey45': (115, 115, 115),
    'grey46': (117, 117, 117),
    'grey47': (120, 120, 120),
    'grey48': (122, 122, 122),
    'grey49': (125, 125, 125),
    'grey5': (13, 13, 13),
    'grey50': (127, 127, 127),
    'grey51': (130, 130, 130),
    'grey52': (133, 133, 133),
    'grey53': (135, 135, 135),
    'grey54': (138, 138, 138),
    'grey55': (140, 140, 140),
    'grey56': (143, 143, 143),
    'grey57': (145, 145, 145),
    'grey58': (148, 148, 148),
    'grey59': (150, 150, 150),
    'grey6': (15, 15, 15),
    'grey60': (153, 153, 153),
    'grey61': (156, 156, 156),
    'grey62': (158, 158, 158),
    'grey63': (161, 161, 161),
    'grey64': (163, 163, 163),
    'grey65': (166, 166, 166),
    'grey66': (168, 168, 168),
    'grey67': (171, 171, 171),
    'grey68': (173, 173, 173),
    'grey69': (176, 176, 176),
    'grey7': (18, 18, 18),
    'grey70': (179, 179, 179),
    'grey71': (181, 181, 181),
    'grey72': (184, 184, 184),
    'grey73': (186, 186, 186),
    'grey74': (189, 189, 189),
    'grey75': (191, 191, 191),
    'grey76': (194, 194, 194),
    'grey77': (196, 196, 196),
    'grey78': (199, 199, 199),
    'grey79': (201, 201, 201),
    'grey8': (20, 20, 20),
    'grey80': (204, 204, 204),
    'grey81': (207, 207, 207),
    'grey82': (209, 209, 209),
    'grey83': (212, 212, 212),
    'grey84': (214, 214, 214),
    'grey85': (217, 217, 217),
    'grey86': (219, 219, 219),
    'grey87': (222, 222, 222),
    'grey88': (224, 224, 224),
    'grey89': (227, 227, 227),
    'grey9': (23, 23, 23),
    'grey90': (229, 229, 229),
    'grey91': (232, 232, 232),
    'grey92': (235, 235, 235),
    'grey93': (237, 237, 237),
    'grey94': (240, 240, 240),
    'grey95': (242, 242, 242),
    'grey96': (245, 245, 245),
    'grey97': (247, 247, 247),
    'grey98': (250, 250, 250),
    'grey99': (252, 252, 252),
    'honeydew': (240, 255, 240),
    'honeydew1': (240, 255, 240),
    'honeydew2': (224, 238, 224),
    'honeydew3': (193, 205, 193),
    'honeydew4': (131, 139, 131),
    'hotpink': (255, 105, 180),
    'hotpink1': (255, 110, 180),
    'hotpink2': (238, 106, 167),
    'hotpink3': (205, 96, 144),
    'hotpink4': (139, 58, 98),
    'indianred': (205, 92, 92),
    'indianred1': (255, 106, 106),
    'indianred2': (238, 99, 99),
    'indianred3': (205, 85, 85),
    'indianred4': (139, 58, 58),
    'ivory': (255, 255, 240),
    'ivory1': (255, 255, 240),
    'ivory2': (238, 238, 224),
    'ivory3': (205, 205, 193),
    'ivory4': (139, 139, 131),
    'khaki': (240, 230, 140),
    'khaki1': (255, 246, 143),
    'khaki2': (238, 230, 133),
    'khaki3': (205, 198, 115),
    'khaki4': (139, 134, 78),
    'lavender': (230, 230, 250),
    'lavenderblush': (255, 240, 245),
    'lavenderblush1': (255, 240, 245),
    'lavenderblush2': (238, 224, 229),
    'lavenderblush3': (205, 193, 197),
    'lavenderblush4': (139, 131, 134),
    'lawngreen': (124, 252, 0),
    'lemonchiffon': (255, 250, 205),
    'lemonchiffon1': (255, 250, 205),
    'lemonchiffon2': (238, 233, 191),
    'lemonchiffon3': (205, 201, 165),
    'lemonchiffon4': (139, 137, 112),
    'lightblue': (173, 216, 230),
    'lightblue1': (191, 239, 255),
    'lightblue2': (178, 223, 238),
    'lightblue3': (154, 192, 205),
    'lightblue4': (104, 131, 139),
    'lightcoral': (240, 128, 128),
    'lightcyan': (224, 255, 255),
    'lightcyan1': (224, 255, 255),
    'lightcyan2': (209, 238, 238),
    'lightcyan3': (180, 205, 205),
    'lightcyan4': (122, 139, 139),
    'lightgoldenrod': (238, 221, 130),
    'lightgoldenrod1': (255, 236, 139),
    'lightgoldenrod2': (238, 220, 130),
    'lightgoldenrod3': (205, 190, 112),
    'lightgoldenrod4': (139, 129, 76),
    'lightgoldenrodyellow': (250, 250, 210),
    'lightgray': (211, 211, 211),
    'lightgreen': (144, 238, 144),
    'lightgrey': (211, 211, 211),
    'lightpink': (255, 182, 193),
    'lightpink1': (255, 174, 185),
    'lightpink2': (238, 162, 173),
    'lightpink3': (205, 140, 149),
    'lightpink4': (139, 95, 101),
    'lightsalmon': (255, 160, 122),
    'lightsalmon1': (255, 160, 122),
    'lightsalmon2': (238, 149, 114),
    'lightsalmon3': (205, 129, 98),
    'lightsalmon4': (139, 87, 66),
    'lightseagreen': (32, 178, 170),
    'lightskyblue': (135, 206, 250),
    'lightskyblue1': (176, 226, 255),
    'lightskyblue2': (164, 211, 238),
    'lightskyblue3': (141, 182, 205),
    'lightskyblue4': (96, 123, 139),
    'lightslateblue': (132, 112, 255),
    'lightslategray': (119, 136, 153),
    'lightslategrey': (119, 136, 153),
    'lightsteelblue': (176, 196, 222),
    'lightsteelblue1': (202, 225, 255),
    'lightsteelblue2': (188, 210, 238),
    'lightsteelblue3': (162, 181, 205),
    'lightsteelblue4': (110, 123, 139),
    'lightyellow': (255, 255, 224),
    'lightyellow1': (255, 255, 224),
    'lightyellow2': (238, 238, 209),
    'lightyellow3': (205, 205, 180),
    'lightyellow4': (139, 139, 122),
    'lime': (0, 255, 0),
    'limegreen': (50, 205, 50),
    'linen': (250, 240, 230),
    'magenta': (255, 0, 255),
    'magenta1': (255, 0, 255),
    'magenta2': (238, 0, 238),
    'magenta3': (205, 0, 205),
    'magenta4': (139, 0, 139),
    'maroon': (128, 0, 0),
    'maroon1': (255, 52, 179),
    'maroon2': (238, 48, 167),
    'maroon3': (205, 41, 144),
    'maroon4': (139, 28, 98),
    'mediumaquamarine': (102, 205, 170),
    'mediumblue': (0, 0, 205),
    'mediumorchid': (186, 85, 211),
    'mediumorchid1': (224, 102, 255),
    'mediumorchid2': (209, 95, 238),
    'mediumorchid3': (180, 82, 205),
    'mediumorchid4': (122, 55, 139),
    'mediumpurple': (147, 112, 219),
    'mediumpurple1': (171, 130, 255),
    'mediumpurple2': (159, 121, 238),
    'mediumpurple3': (137, 104, 205),
    'mediumpurple4': (93, 71, 139),
    'mediumseagreen': (60, 179, 113),
    'mediumslateblue': (123, 104, 238),
    'mediumspringgreen': (0, 250, 154),
    'mediumturquoise': (72, 209, 204),
    'mediumvioletred': (199, 21, 133),
    'midnightblue': (25, 25, 112),
    'mintcream': (245, 255, 250),
    'mistyrose': (255, 228, 225),
    'mistyrose1': (255, 228, 225),
    'mistyrose2': (238, 213, 210),
    'mistyrose3': (205, 183, 181),
    'mistyrose4': (139, 125, 123),
    'moccasin': (255, 228, 181),
    'navajowhite': (255, 222, 173),
    'navajowhite1': (255, 222, 173),
    'navajowhite2': (238, 207, 161),
    'navajowhite3': (205, 179, 139),
    'navajowhite4': (139, 121, 94),
    'navy': (0, 0, 128),
    'navyblue': (0, 0, 128),
    'oldlace': (253, 245, 230),
    'olivedrab': (107, 142, 35),
    'olivedrab1': (192, 255, 62),
    'olivedrab2': (179, 238, 58),
    'olivedrab3': (154, 205, 50),
    'olivedrab4': (105, 139, 34),
    'orange': (255, 165, 0),
    'orange1': (255, 165, 0),
    'orange2': (238, 154, 0),
    'orange3': (205, 133, 0),
    'orange4': (139, 90, 0),
    'orangered': (255, 69, 0),
    'orangered1': (255, 69, 0),
    'orangered2': (238, 64, 0),
    'orangered3': (205, 55, 0),
    'orangered4': (139, 37, 0),
    'orchid': (218, 112, 214),
    'orchid1': (255, 131, 250),
    'orchid2': (238, 122, 233),
    'orchid3': (205, 105, 201),
    'orchid4': (139, 71, 137),
    'palegoldenrod': (238, 232, 170),
    'palegreen': (152, 251, 152),
    'palegreen1': (154, 255, 154),
    'palegreen2': (144, 238, 144),
    'palegreen3': (124, 205, 124),
    'palegreen4': (84, 139, 84),
    'paleturquoise': (175, 238, 238),
    'paleturquoise1': (187, 255, 255),
    'paleturquoise2': (174, 238, 238),
    'paleturquoise3': (150, 205, 205),
    'paleturquoise4': (102, 139, 139),
    'palevioletred': (219, 112, 147),
    'palevioletred1': (255, 130, 171),
    'palevioletred2': (238, 121, 159),
    'palevioletred3': (205, 104, 137),
    'palevioletred4': (139, 71, 93),
    'papayawhip': (255, 239, 213),
    'peachpuff': (255, 218, 185),
    'peachpuff1': (255, 218, 185),
    'peachpuff2': (238, 203, 173),
    'peachpuff3': (205, 175, 149),
    'peachpuff4': (139, 119, 101),
    'peru': (205, 133, 63),
    'pink': (255, 192, 203),
    'pink1': (255, 181, 197),
    'pink2': (238, 169, 184),
    'pink3': (205, 145, 158),
    'pink4': (139, 99, 108),
    'plum': (221, 160, 221),
    'plum1': (255, 187, 255),
    'plum2': (238, 174, 238),
    'plum3': (205, 150, 205),
    'plum4': (139, 102, 139),
    'powderblue': (176, 224, 230),
    'purple': (128, 0, 128),
    'purple1': (155, 48, 255),
    'purple2': (145, 44, 238),
    'purple3': (125, 38, 205),
    'purple4': (85, 26, 139),
    'red': (255, 0, 0),
    'red1': (255, 0, 0),
    'red2': (238, 0, 0),
    'red3': (205, 0, 0),
    'red4': (139, 0, 0),
    'rosybrown': (188, 143, 143),
    'rosybrown1': (255, 193, 193),
    'rosybrown2': (238, 180, 180),
    'rosybrown3': (205, 155, 155),
    'rosybrown4': (139, 105, 105),
    'royalblue': (65, 105, 225),
    'royalblue1': (72, 118, 255),
    'royalblue2': (67, 110, 238),
    'royalblue3': (58, 95, 205),
    'royalblue4': (39, 64, 139),
    'saddlebrown': (139, 69, 19),
    'salmon': (250, 128, 114),
    'salmon1': (255, 140, 105),
    'salmon2': (238, 130, 98),
    'salmon3': (205, 112, 84),
    'salmon4': (139, 76, 57),
    'sandybrown': (244, 164, 96),
    'seagreen': (46, 139, 87),
    'seagreen1': (84, 255, 159),
    'seagreen2': (78, 238, 148),
    'seagreen3': (67, 205, 128),
    'seagreen4': (46, 139, 87),
    'seashell': (255, 245, 238),
    'seashell1': (255, 245, 238),
    'seashell2': (238, 229, 222),
    'seashell3': (205, 197, 191),
    'seashell4': (139, 134, 130),
    'sienna': (160, 82, 45),
    'sienna1': (255, 130, 71),
    'sienna2': (238, 121, 66),
    'sienna3': (205, 104, 57),
    'sienna4': (139, 71, 38),
    'skyblue': (135, 206, 235),
    'skyblue1': (135, 206, 255),
    'skyblue2': (126, 192, 238),
    'skyblue3': (108, 166, 205),
    'skyblue4': (74, 112, 139),
    'slateblue': (106, 90, 205),
    'slateblue1': (131, 111, 255),
    'slateblue2': (122, 103, 238),
    'slateblue3': (105, 89, 205),
    'slateblue4': (71, 60, 139),
    'slategray': (112, 128, 144),
    'slategray1': (198, 226, 255),
    'slategray2': (185, 211, 238),
    'slategray3': (159, 182, 205),
    'slategray4': (108, 123, 139),
    'slategrey': (112, 128, 144),
    'snow': (255, 250, 250),
    'snow1': (255, 250, 250),
    'snow2': (238, 233, 233),
    'snow3': (205, 201, 201),
    'snow4': (139, 137, 137),
    'springgreen': (0, 255, 127),
    'springgreen1': (0, 255, 127),
    'springgreen2': (0, 238, 118),
    'springgreen3': (0, 205, 102),
    'springgreen4': (0, 139, 69),
    'steelblue': (70, 130, 180),
    'steelblue1': (99, 184, 255),
    'steelblue2': (92, 172, 238),
    'steelblue3': (79, 148, 205),
    'steelblue4': (54, 100, 139),
    'tan': (210, 180, 140),
    'tan1': (255, 165, 79),
    'tan2': (238, 154, 73),
    'tan3': (205, 133, 63),
    'tan4': (139, 90, 43),
    'thistle': (216, 191, 216),
    'thistle1': (255, 225, 255),
    'thistle2': (238, 210, 238),
    'thistle3': (205, 181, 205),
    'thistle4': (139, 123, 139),
    'tomato': (255, 99, 71),
    'tomato1': (255, 99, 71),
    'tomato2': (238, 92, 66),
    'tomato3': (205, 79, 57),
    'tomato4': (139, 54, 38),
    'turquoise': (64, 224, 208),
    'turquoise1': (0, 245, 255),
    'turquoise2': (0, 229, 238),
    'turquoise3': (0, 197, 205),
    'turquoise4': (0, 134, 139),
    'violet': (238, 130, 238),
    'violetred': (208, 32, 144),
    'violetred1': (255, 62, 150),
    'violetred2': (238, 58, 140),
    'violetred3': (205, 50, 120),
    'violetred4': (139, 34, 82),
    'wheat': (245, 222, 179),
    'wheat1': (255, 231, 186),
    'wheat2': (238, 216, 174),
    'wheat3': (205, 186, 150),
    'wheat4': (139, 126, 102),
    'white': (255, 255, 255),
    'whitesmoke': (245, 245, 245),
    'yellow': (255, 255, 0),
    'yellow1': (255, 255, 0),
    'yellow2': (238, 238, 0),
    'yellow3': (205, 205, 0),
    'yellow4': (139, 139, 0),
    'yellowgreen': (154, 205, 50),
}


_ALL_COLORS = tuple(Color(name) for name in _COLOR_TABLE)

# from pydraw.errors import *
# from pydraw.serial import serializable
# from pydraw.util import verify_keywords
from typing import Tuple, overload as _overload
import math


@serializable
class Location:
    """A two-dimensional coordinate.

    Locations can be constructed from two numbers, a ``Location``, a two-value
    tuple, or partial coordinate keywords such as ``Location(x=10)`` and
    ``Location(y=20)``. An omitted keyword coordinate defaults to zero.
    """

    __slots__ = ('_x', '_y', '_before_change')

    @classmethod
    def _raw(cls, x, y):
        """
        Fast internal constructor: build a Location from two numbers without any
        argument parsing. For hot paths (e.g. per-vertex construction in
        Renderable._update_coords) where the inputs are already known to be
        numbers. Not part of the public API.
        """
        location = cls.__new__(cls)
        location._before_change = None
        location._x = x
        location._y = y
        return location

    @_overload
    def __init__(self, x: float, y: float) -> None: ...

    @_overload
    def __init__(self, location: 'Location') -> None: ...

    @_overload
    def __init__(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def __init__(self, *, x: float) -> None: ...

    @_overload
    def __init__(self, *, y: float) -> None: ...

    @_overload
    def __init__(self, *, x: float, y: float) -> None: ...

    def __init__(self, *args, **kwargs):
        self._before_change = None
        # Fast path: Location(x, y) with two numbers is by far the most common
        # (and hottest) construction, so handle it before the general parsing.
        if len(args) == 2 and not kwargs:
            x, y = args
            if (type(x) is float or type(x) is int) and \
                    (type(y) is float or type(y) is int):
                self._x = x
                self._y = y
                return

        location = (0, 0)

        if len(args) > 0:
            if len(args) == 1 and type(args[0]) is tuple:
                if len(args[0]) != 2 or not all(type(value) in (int, float) for value in args[0]):
                    raise InvalidArgumentError(
                        'Location(): expected a tuple/Location or two numbers (x, y).'
                    )
                location = (args[0][0], args[0][1])
            elif len(args) == 1 and type(args[0]) is Location:
                location = (args[0][0], args[0][1])
            elif len(args) == 2 and all(type(arg) is float or type(arg) is int for arg in args):
                location = (args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Location(): expected a tuple/Location or two numbers (x, y).'
                )
        elif len(kwargs) == 0:
            raise InvalidArgumentError(
                'Location(): expected a tuple/Location or two numbers (x, y).'
            )

        verify_keywords(kwargs, ('x', 'y'), 'Location()', case_sensitive=False)
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Location(): expected a tuple/Location or two numbers (x, y).'
                )

            name = name.lower()
            if name == 'x':
                location = (value, location[1])
            elif name == 'y':
                location = (location[0], value)

        self._x = location[0]
        self._y = location[1]

    @_overload
    def move(self, dx: float, dy: float) -> 'Location': ...

    @_overload
    def move(self, location: 'Location') -> 'Location': ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> 'Location': ...

    @_overload
    def move(self, *, dx: float) -> 'Location': ...

    @_overload
    def move(self, *, dy: float) -> 'Location': ...

    @_overload
    def move(self, *, dx: float, dy: float) -> 'Location': ...

    def move(self, *args, **kwargs) -> 'Location':
        """
        Moves the location by a specified difference.

        Can take two numbers (dx, dy), a tuple, a Location, or at least one
        coordinate keyword (dx and/or dy).

        :param dx: the dx to move by
        :param dy: the dy to move by
        :return: the location (after change)
        """

        if self._before_change is not None:
            self._before_change()

        # Hot paths: avoid tuple construction, keyword verification, and the
        # general parser for the overwhelmingly common complete-coordinate
        # forms used by animation loops.
        if not kwargs:
            if len(args) == 2:
                dx, dy = args
                if ((type(dx) is float or type(dx) is int)
                        and (type(dy) is float or type(dy) is int)):
                    self._x += dx
                    self._y += dy
                    return self
            elif len(args) == 1:
                value = args[0]
                if type(value) is Location:
                    self._x += value._x
                    self._y += value._y
                    return self
                if (type(value) is tuple and len(value) == 2
                        and (type(value[0]) is float or type(value[0]) is int)
                        and (type(value[1]) is float or type(value[1]) is int)):
                    self._x += value[0]
                    self._y += value[1]
                    return self

        # Reuse constructor validation for mixed arguments and malformed
        # tuples before either coordinate can change.
        diff = Location(*args) if args or not kwargs else (0, 0)

        verify_keywords(kwargs, ('dx', 'dy'), 'Location#move()', case_sensitive=False)
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Location#move(): expected a tuple/Location or two numbers (dx, dy).'
                )

            name = name.lower()
            if name == 'dx':
                diff = (value, diff[1])
            elif name == 'dy':
                diff = (diff[0], value)

        self._x += diff[0]
        self._y += diff[1]

        return self

    @_overload
    def moveto(self, x: float, y: float) -> 'Location': ...

    @_overload
    def moveto(self, location: 'Location') -> 'Location': ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> 'Location': ...

    @_overload
    def moveto(self, *, x: float) -> 'Location': ...

    @_overload
    def moveto(self, *, y: float) -> 'Location': ...

    @_overload
    def moveto(self, *, x: float, y: float) -> 'Location': ...

    def moveto(self, *args, **kwargs) -> 'Location':
        """
        Moves the location to a new location!

        Can take two coordinates (x, y), a tuple, a Location, or at least one
        coordinate keyword (x and/or y).

        :param x: the x to move to
        :param y: the y to move to
        :return: the location (after change)
        """

        if self._before_change is not None:
            self._before_change()

        # See move(): complete positional forms dominate sprite placement and
        # can update the two slots directly without allocating an intermediate
        # tuple or running keyword validation.
        if not kwargs:
            if len(args) == 2:
                x, y = args
                if ((type(x) is float or type(x) is int)
                        and (type(y) is float or type(y) is int)):
                    self._x = x
                    self._y = y
                    return self
            elif len(args) == 1:
                value = args[0]
                if type(value) is Location:
                    self._x = value._x
                    self._y = value._y
                    return self
                if (type(value) is tuple and len(value) == 2
                        and (type(value[0]) is float or type(value[0]) is int)
                        and (type(value[1]) is float or type(value[1]) is int)):
                    self._x = value[0]
                    self._y = value[1]
                    return self

        # Reuse constructor validation for mixed arguments and malformed
        # tuples before either coordinate can change.
        location = Location(*args) if args or not kwargs else (self._x, self._y)

        verify_keywords(kwargs, ('x', 'y'), 'Location#moveto()', case_sensitive=False)
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Location#moveto(): expected a tuple/Location or two numbers (x, y).'
                )

            name = name.lower()
            if name == 'x':
                location = (value, location[1])
            elif name == 'y':
                location = (location[0], value)

        self._x = location[0]
        self._y = location[1]

        return self

    def x(self, new_x: float = None) -> float:
        """Get or set the horizontal coordinate."""
        if new_x is not None:
            if type(new_x) not in (int, float):
                raise InvalidArgumentError(f'Location.x(): expected a number, received {new_x!r}.')
            if self._before_change is not None:
                self._before_change()
            self._x = new_x

        return self._x

    def y(self, new_y: float = None) -> float:
        """Get or set the vertical coordinate."""
        if new_y is not None:
            if type(new_y) not in (int, float):
                raise InvalidArgumentError(f'Location.y(): expected a number, received {new_y!r}.')
            if self._before_change is not None:
                self._before_change()
            self._y = new_y

        return self._y

    def distance(self, location) -> float:
        """Return the straight-line distance to a point.

        :param location: a numeric ``(x, y)`` tuple or an object with
            ``x()`` and ``y()`` methods, such as a Location
        """
        if isinstance(location, tuple) and len(location) == 2 and all(
                type(value) in (int, float) for value in location):
            x, y = location
        elif callable(getattr(location, 'x', None)) and callable(getattr(location, 'y', None)):
            x, y = location.x(), location.y()
        else:
            raise InvalidArgumentError('Location.distance(): expected a Location or a numeric (x, y) tuple.')
        return math.sqrt((x - self.x()) ** 2 + (y - self.y()) ** 2)

    def clone(self):
        """
        Clone the Location

        :return: a new Location with the same x and y as this one.
        """

        return Location._raw(self._x, self._y)

    def __serialize__(self):
        return [self._x, self._y]

    @classmethod
    def __deserialize__(cls, data):
        # Checked rather than trusted. This is handed whatever arrived under a
        # Location tag, and a string would index just as happily as a pair --
        # 'no' would quietly become Location('n', 'o') instead of being refused.
        if not isinstance(data, (list, tuple)) or len(data) != 2:
            raise ValueError(f'a Location is a pair of numbers; received {data!r}')
        x, y = data
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            raise ValueError(f'a Location is a pair of numbers; received {data!r}')
        return cls._raw(x, y)

    def __str__(self):
        return f'(X: {self._x}, Y: {self._y})'

    def __repr__(self):
        return self.__str__()

    def __iter__(self):
        """
        Allows the location to be accessed as a tuple
        """
        yield self._x
        yield self._y

    def __getitem__(self, item):
        """
        Allows the location to be accessed as a tuple
        """

        if item == 0:
            return self._x
        elif item == 1:
            return self._y
        else:
            raise IndexError(f'Accessed index beyond x and y, index: {item}.')

    def __len__(self):
        return 2  # Always 2!

    def __eq__(self, other):
        if type(other) is not Location and type(other) is not tuple:
            return False

        if len(other) != 2:
            return False

        return self.x() == other[0] and self.y() == other[1]

    def __hash__(self):
        return hash((self._x, self._y))

"""Platform-neutral input events."""

from typing import NamedTuple


class InputEvent(NamedTuple):
    kind: str
    position: object
    button: object
    key: object


__all__ = ['InputEvent']

"""Platform-neutral retained rendering data."""

from collections import OrderedDict
from typing import Callable, NamedTuple, Tuple


class PolylineNode(NamedTuple):
    id: int
    points: Tuple[Tuple[float, float], ...]
    color: Tuple[int, int, int]
    width: float
    dash: object
    visible: bool
    cap: str
    top: bool


class PolygonNode(NamedTuple):
    id: int
    points: Tuple[Tuple[float, float], ...]
    fill: object
    outline: object
    width: float
    visible: bool


class EllipseNode(NamedTuple):
    id: int
    center: Tuple[float, float]
    radius_x: float
    radius_y: float
    rotation: float
    points: Tuple[Tuple[float, float], ...]
    render_as_polygon: bool
    fill: object
    outline: object
    width: float
    visible: bool


class TextNode(NamedTuple):
    id: int
    position: Tuple[float, float]
    text: str
    color: Tuple[int, int, int]
    font: str
    size: int
    align: str
    bold: bool
    italic: bool
    underline: bool
    strikethrough: bool
    rotation: float
    visible: bool


class ImageNode(NamedTuple):
    id: int
    source: str
    position: Tuple[float, float]
    width: float
    height: float
    rotation: float
    tint: object
    tint_alpha: int
    border: object
    smooth: bool
    flip_x: bool
    flip_y: bool
    frame: int
    visible: bool


class RenderBatch(NamedTuple):
    upserts: tuple
    removals: tuple
    fronts: tuple
    backs: tuple
    translations: tuple = ()

    def empty(self):
        return not any(self)


class RenderQueue:

    def __init__(self):
        self._next_id = 1
        self._sources = {}
        self._stack = OrderedDict()
        self._dirty = OrderedDict()
        self._removals = OrderedDict()
        self._fronts = OrderedDict()
        self._backs = OrderedDict()
        self._translations = []

    def allocate(self) -> int:
        render_id = self._next_id
        self._next_id += 1
        return render_id

    def register(self, source: Callable, render_id: int = None) -> int:
        if render_id is None:
            render_id = self.allocate()
        elif render_id >= self._next_id:
            self._next_id = render_id + 1

        self._sources[render_id] = source
        self._removals.pop(render_id, None)
        self._dirty[render_id] = None
        return render_id

    def invalidate(self, render_id: int) -> None:
        if render_id in self._sources:
            self._dirty[render_id] = None

    def remove(self, render_id: int) -> None:
        self._sources.pop(render_id, None)
        self._dirty.pop(render_id, None)
        self._fronts.pop(render_id, None)
        self._backs.pop(render_id, None)
        self._removals[render_id] = None

    def front(self, render_id: int) -> None:
        if render_id in self._sources:
            self._backs.pop(render_id, None)
            self._fronts[render_id] = None
            self._fronts.move_to_end(render_id)

    def back(self, render_id: int) -> None:
        if render_id in self._sources:
            self._fronts.pop(render_id, None)
            self._backs[render_id] = None
            self._backs.move_to_end(render_id)

    def _apply_stacking(self, stack):
        # Match the order of operations in present(), including the creation
        # order of new items and remove/add pairs cancelled within this frame.
        for key in self._removals:
            stack.pop(key, None)
        if len(stack) < len(self._sources):
            for key in self._dirty:
                stack.setdefault(key, None)
        for key in self._backs:
            stack.move_to_end(key, last=False)
        for key in self._fronts:
            stack.move_to_end(key)

    def _preview_stack(self):
        # Preview pending changes without committing them before take().
        stack = self._stack
        if self._fronts or self._backs or self._removals or len(stack) != len(self._sources):
            stack = stack.copy()
            self._apply_stacking(stack)
        return stack

    def front_group(self, render_ids) -> None:
        """Raise the bottommost member first so each member keeps its relative position."""
        members = set(render_ids)
        for render_id in self._preview_stack():
            if render_id in members:
                self.front(render_id)

    def back_group(self, render_ids) -> None:
        """Lower the topmost member first so each member keeps its relative position."""
        members = set(render_ids)
        for render_id in reversed(self._preview_stack()):
            if render_id in members:
                self.back(render_id)

    def translate_group(self, owner, render_ids, dx: float, dy: float) -> None:
        """Queue a relative move for already presented render nodes."""
        self._translations.append((owner, tuple(render_ids), dx, dy))

    def retry(self, batch: RenderBatch) -> None:
        """Rebuild a partially presented frame from current object state."""
        for render_id in batch.removals:
            if render_id not in self._sources:
                self.remove(render_id)
        for node in batch.upserts:
            self.invalidate(node.id)
        # A move might already have succeeded. Redraw at the absolute position
        # so retrying the frame cannot move the same objects twice.
        for _, ids, _, _ in batch.translations:
            for render_id in ids:
                self.invalidate(render_id)
        for render_id in batch.backs:
            self.back(render_id)
        for render_id in batch.fronts:
            self.front(render_id)

    def take(self) -> RenderBatch:
        upserts = []
        for render_id in self._dirty:
            source = self._sources.get(render_id)
            if source is None:
                continue
            node = source()
            if node.id != render_id:
                raise ValueError('render source returned the wrong ID')
            upserts.append(node)

        translations = []
        for owner, ids, dx, dy in self._translations:
            active = tuple(render_id for render_id in ids
                           if render_id in self._sources and render_id not in self._dirty)
            if active:
                translations.append((owner, active, dx, dy))

        batch = RenderBatch(
            tuple(upserts),
            tuple(self._removals),
            tuple(self._fronts),
            tuple(self._backs),
            tuple(translations),
        )
        self._apply_stacking(self._stack)
        self._dirty.clear()
        self._removals.clear()
        self._fronts.clear()
        self._backs.clear()
        self._translations.clear()
        return batch


__all__ = [
    'EllipseNode',
    'ImageNode',
    'PolygonNode',
    'PolylineNode',
    'RenderBatch',
    'RenderQueue',
    'TextNode',
]

"""Platform runtime selection and backend contracts.

This module deliberately contains no Tk, Turtle, DOM, or PyScript imports.
Normal applications do not select a runtime.  A host may install one before
the first Screen is created; otherwise Screen supplies the built-in runtime's
lazy factory when it requests its backend.
"""

from abc import ABCMeta, abstractmethod
from typing import Callable, Iterable, NamedTuple, Optional


class ScreenConfig(NamedTuple):
    """Immutable values needed to create a platform screen."""

    width: int
    height: int
    title: str


class ScreenBackend(metaclass=ABCMeta):
    """Platform operations owned by one Screen.

    Backends translate platform input into :class:`pydraw.events.InputEvent`
    values and consume :class:`pydraw.render.RenderBatch` frames. The
    lifecycle boundary is intentionally independent of any one platform.
    """

    # A close may arrive inside a frame or a nested dialog event loop.
    # Backends that never close asynchronously need no extra implementation.
    closed = False

    @abstractmethod
    def poll_events(self) -> Iterable:
        """Return pending normalized ``InputEvent`` values without blocking."""
        raise NotImplementedError

    @abstractmethod
    def listen(self) -> None:
        """Begin collecting platform input events."""
        raise NotImplementedError

    def set_handlers(self, handlers) -> None:
        """Publish the normalized input handlers registered by Screen."""
        pass

    @abstractmethod
    def present(self, frame) -> None:
        """Synchronously present or acknowledge one ``RenderBatch`` frame."""
        raise NotImplementedError

    def supports_group_translation(self) -> bool:
        """Whether ``present`` can apply relative render-node translations."""
        return False

    @abstractmethod
    def set_title(self, title: str) -> None:
        """Apply a platform title when the host supports one."""
        raise NotImplementedError

    @abstractmethod
    def set_background(self, color) -> None:
        """Apply an RGB screen background."""
        raise NotImplementedError

    @abstractmethod
    def set_background_image(self, source: Optional[str]) -> None:
        """Apply a background image, or remove the current image when passed None."""
        raise NotImplementedError

    @abstractmethod
    def canvas_size(self):
        """Return the drawable width and height, using the last known size after closure."""
        raise NotImplementedError

    @abstractmethod
    def window_size(self):
        """Return the host window width and height."""
        raise NotImplementedError

    @abstractmethod
    def resize(self, width: int, height: int) -> None:
        """Resize the drawable area when supported."""
        raise NotImplementedError

    @abstractmethod
    def set_fullscreen(self, fullscreen: bool) -> bool:
        """Apply and return the host fullscreen state."""
        raise NotImplementedError

    @abstractmethod
    def alert(self, text, title, accept_text, cancel_text):
        """Show a host confirmation dialog and return its result."""
        raise NotImplementedError

    @abstractmethod
    def prompt(self, text, title) -> Optional[str]:
        """Show a host text prompt and return its text, or ``None``."""
        raise NotImplementedError

    @abstractmethod
    def grab(self, filename):
        """Capture the drawable area to a PNG and return its filename."""
        raise NotImplementedError

    @abstractmethod
    def measure_text(self, text, font, size, bold, italic):
        """Return the maximum line width and one line's height in pixels."""
        raise NotImplementedError

    @abstractmethod
    def measure_image(self, source):
        """Return an image's intrinsic width and height in pixels."""
        raise NotImplementedError

    @abstractmethod
    def image_frames(self, source):
        """Return an animated image's frame count."""
        raise NotImplementedError

    @abstractmethod
    def run(self, step: Callable[[], None], frame_duration: float) -> None:
        """Run ``step`` repeatedly until the screen closes.

        ``step`` is the owning Screen's frame update and ``frame_duration`` is
        the target time between frame starts, in seconds. Backends account for
        time spent in ``step`` rather than adding a fixed post-frame delay. The
        Screen enforces that both ``update()`` and ``loop()`` are non-reentrant.
        """
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        """Release this screen's platform resources."""
        raise NotImplementedError


class Runtime(metaclass=ABCMeta):
    """Process-wide factory for independent per-Screen backends."""

    @abstractmethod
    def create_screen(self, config: ScreenConfig) -> ScreenBackend:
        """Create a new backend configured for one Screen."""
        raise NotImplementedError


class RuntimeAlreadyConfiguredError(RuntimeError):
    """Raised when code tries to replace the selected runtime."""


class BackendTerminated(RuntimeError):
    """Signal confirmed window closure. Live rendering failures must propagate separately."""


_runtime = None
_runtime_locked = False


def _require_runtime(candidate) -> Runtime:
    if not isinstance(candidate, Runtime):
        raise TypeError('runtime must be an instance of Runtime')
    return candidate


def install_runtime(runtime: Runtime) -> None:
    """Install a host runtime before the first Screen is created.

    Normal local applications never call this function.  It is the extension
    seam used by an external host, such as the website's browser bootstrap.
    """

    global _runtime

    _require_runtime(runtime)
    if _runtime_locked:
        raise RuntimeAlreadyConfiguredError(
            'the runtime is locked because a Screen has already been created'
        )
    if _runtime is not None:
        raise RuntimeAlreadyConfiguredError('a runtime is already installed')
    _runtime = runtime


def _resolve_runtime(default_factory: Callable[[], Runtime]) -> Runtime:
    """Resolve and lock the runtime used by all Screens in this process."""

    global _runtime, _runtime_locked

    if _runtime is None:
        if not callable(default_factory):
            raise TypeError('default runtime factory must be callable')
        _runtime = _require_runtime(default_factory())

    _runtime_locked = True
    return _runtime


def _create_screen_backend(
        config: ScreenConfig,
        default_runtime_factory: Callable[[], Runtime]) -> ScreenBackend:
    """Create a backend through the selected runtime.

    This is internal until Screen is connected to it in the Tk-adapter step.
    Keeping the default factory as an argument lets runtime.py stay entirely
    platform-neutral and ensures an installed host runtime wins without
    importing the local backend.
    """

    if not isinstance(config, ScreenConfig):
        raise TypeError('config must be an instance of ScreenConfig')

    backend = _resolve_runtime(default_runtime_factory).create_screen(config)
    if not isinstance(backend, ScreenBackend):
        raise TypeError('Runtime.create_screen() must return a ScreenBackend')
    return backend


__all__ = [
    'BackendTerminated',
    'Runtime',
    'RuntimeAlreadyConfiguredError',
    'ScreenBackend',
    'ScreenConfig',
    'install_runtime',
]

"""Built-in Tk backend."""

import math
import os
import time
from itertools import count
from weakref import ref

# from pydraw.errors import InvalidArgumentError, PydrawError, UnsupportedError
# from pydraw.runtime import BackendTerminated, Runtime, ScreenBackend
# from pydraw.events import InputEvent
# from pydraw.render import EllipseNode, ImageNode, PolygonNode, PolylineNode, TextNode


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

import inspect
import math
import time
from typing import Optional

# from pydraw import Color
# from pydraw import Location
# from pydraw.events import InputEvent
# from pydraw.render import RenderQueue
# from pydraw.runtime import BackendTerminated, ScreenConfig, _create_screen_backend
# from pydraw.util import *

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
    # from pydraw.backends.tk import TkRuntime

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
        # from pydraw import Line, Text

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
        # from pydraw import Object

        if not isinstance(obj, Object):
            raise InvalidArgumentError(
                f'Screen#front(): expected an Object; received {type(obj)} ({obj!r}).'
            )

        self._render_queue.front(obj._render_id)

    def _back(self, obj) -> None:
        # from pydraw import Object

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
        # from pydraw import Object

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
        # from pydraw import Scene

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

import inspect

# from pydraw import Screen, Location
# from pydraw.errors import PydrawError


class Scene:
    """A reusable Screen state with lifecycle and input hooks.

    ``Screen`` owns the application loop. A Scene creates its objects in
    :meth:`start`, advances one frame in :meth:`update`, and releases any
    external state in :meth:`stop`. Input methods are registered automatically
    when the Scene is applied with ``screen.scene(scene)``.
    """

    def __init__(self):
        self._screen = None
        self._update_accepts_dt = True

    def screen(self):
        """Return the bound Screen, or ``None`` before activation."""

        return self._screen

    def start(self) -> None:
        """Initialize the Scene after it has been bound to a Screen."""

    def update(self, dt: float = None) -> None:
        """Advance the Scene by one frame.

        Subclasses may define either ``update(self)`` or ``update(self, dt)``.

        :param dt: optional elapsed seconds since the previous frame; ``0.0``
                   on the first frame after activation
        """

    def stop(self) -> None:
        """Release Scene state immediately before deactivation."""

    def goto(self, scene: 'Scene') -> 'Scene':
        """Request another Scene.

        During an input callback or frame update, the transition is deferred
        until the safe frame boundary. Outside an update, it is applied
        immediately.

        :param scene: the Scene to activate next
        :return: the requested Scene
        """

        if self._screen is None:
            raise PydrawError('Scene#goto(): the Scene is not active.')
        return self._screen.scene(scene)

    def mousedown(self, location: Location, button: int) -> None:
        """Handle a pointer-button press.

        :param location: the pressed location
        :param button: left, middle, or right button (1-3)
        """

    def mouseup(self, location: Location, button: int) -> None:
        """Handle a pointer-button release.

        :param location: the released location
        :param button: left, middle, or right button (1-3)
        """

    def mousedrag(self, location: Location, button: int) -> None:
        """Handle pointer movement while a button is held.

        :param location: the current pointer location
        :param button: held left, middle, or right button (1-3)
        """

    def mousemove(self, location: Location) -> None:
        """Handle pointer movement without a held button."""

    def keydown(self, key: Screen.Key) -> None:
        """Handle a normalized key press."""

    def keyup(self, key: Screen.Key) -> None:
        """Handle a normalized key release."""

    def _activate(self, screen: Screen) -> None:
        signature = inspect.signature(self.update)
        try:
            signature.bind(0.0)
            self._update_accepts_dt = True
        except TypeError:
            try:
                signature.bind()
                self._update_accepts_dt = False
            except TypeError as error:
                raise PydrawError(
                    'Scene#update(): expected update(self) or update(self, dt).'
                ) from error

        self._screen = screen
        self.start()

    def _step(self, dt: float) -> None:
        if self._update_accepts_dt:
            self.update(dt)
        else:
            self.update()

    def _deactivate(self) -> None:
        try:
            self.stop()
        finally:
            self._screen = None

"""
Objects in the PyDraw library

(Author: Noah Coetsee)
"""

import math
from typing import TYPE_CHECKING, NoReturn, Optional, Tuple, Union, List, overload as _overload
# import asyncio

# from pydraw.errors import *  # util gives us our errors for us :)
# from pydraw.util import *

# from pydraw import Screen
# from pydraw import Location
# from pydraw import Color
# from pydraw.render import EllipseNode, ImageNode, PolygonNode, PolylineNode, TextNode

# from pydraw.overload import overload

if TYPE_CHECKING:
    from .compound import CompoundObject

_NORMALIZED_SHAPE_SIZE = 20
NoneType = type(None)


class Pen:
    """Draw a trail by moving the pen between points.

    A standalone pen starts paused. Move it to the desired starting point,
    then call :meth:`start` to draw. A pen returned by :meth:`Object.pen`
    starts drawing automatically.
    """

    def __init__(self, screen: Screen, x: float, y: float, color: Color = Color('black'), width: int = 2, top: bool = False):
        verify(screen, Screen, width, int, top, bool)
        Color._require_solid(color, 'Pen()')
        self._screen = screen
        self._coordinates = []
        self._location = Location(x, y)  # used for when _drawing = False

        self._color = color
        self._width = width
        self._top = top

        self._drawing = False

        self._ref = None  # currentLine
        self._strokes = {}
        self._stroke_visibility = {}

    def location(self) -> Location:
        """Return the pen's current position."""
        if self._drawing and len(self._coordinates) > 0:
            return self._coordinates[-1]

        return self._location

    @_overload
    def move(self, dx: float, dy: float) -> Location: ...

    @_overload
    def move(self, location: Location) -> Location: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> Location: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> Location: ...

    def move(self, *args, **kwargs):
        """Move by an offset and return the new position. A paused pen leaves no mark."""
        return self._move_to(self.location().clone().move(*args, **kwargs))

    @_overload
    def moveto(self, x: float, y: float) -> Location: ...

    @_overload
    def moveto(self, location: Location) -> Location: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> Location: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> Location: ...

    def moveto(self, *args, **kwargs):
        """Move to a point and return the new position. A paused pen leaves no mark."""
        return self._move_to(self.location().clone().moveto(*args, **kwargs))

    def _move_to(self, location):
        if self._drawing:
            self._coordinates.append(location)
            self._update()
        else:
            self._location = location
        return location

    def coordinates(self, *coords: Union[Location, Tuple[float, float]]) -> List[Location]:
        """Get the current stroke's points or replace them with the supplied points."""

        if len(coords) > 0:
            if self._ref is None:
                raise PydrawError('Pen#coordinates(): Pen has not been started.')

            parsed = []
            for pos in coords:
                if type(pos) is tuple or type(pos) is Location:
                    parsed.append(Location(pos))
                else:
                    raise InvalidArgumentError(
                        'Pen#coordinates(): expected only tuples or Locations.'
                    )

            self._coordinates = parsed
            self._update()

        return self._coordinates

    def start(self):
        """Begin a new stroke at the current position if drawing is paused."""
        if self._drawing:
            return

        self._drawing = True
        self._coordinates = [Location(self._location)]

        self._setup()

    def stop(self):
        """Pause drawing and leave completed strokes on the screen."""
        if not self._drawing:
            return

        if len(self._coordinates) > 0:
            self._location = self._coordinates[-1]
            # don't clear coordinates in case they get altered after we are done drawing

        self._drawing = False

    def drawing(self, drawing: bool = None) -> bool:
        """Get or set whether moving the pen draws a stroke."""
        if drawing is not None:
            if drawing and not self._drawing:
                self.start()
            elif not drawing and self._drawing:
                self.stop()

        return self._drawing

    def toggle(self) -> bool:
        """Switch drawing on or off and return the new state."""
        if self._drawing:
            self.stop()
        else:
            self.start()

        return self._drawing

    # noinspection PyProtectedMember
    def clear(self):
        """Erase all strokes while preserving the current position and drawing state."""
        self._location = self.location().clone()
        for render_id in tuple(self._strokes):
            if self._drawing and render_id == self._ref:
                continue
            self._remove_stroke(render_id)

        if self._drawing:
            self._coordinates = [self._location.clone()]
            self._strokes[self._ref] = self._coordinates
            self._stroke_visibility[self._ref] = False
            self._screen._invalidate_render(self._ref)
        else:
            self._coordinates = []
            self._ref = None
            self._screen._pens.discard(self)

    def color(self, color: Color = None) -> Color:
        """Get or set the color of the pen's strokes."""
        if color is not None:
            Color._require_solid(color, 'Pen.color()')

            if self._color == color:
                return self._color

            self._color = color
            if self._ref is not None:
                self._update_all()

        return self._color

    def width(self, width: int = None) -> int:
        """Get or set the stroke width in pixels."""
        if width is not None:
            verify(width, int)
            self._width = width
            if self._ref is not None:
                self._update_all()

        return self._width

    def top(self, top: bool = None) -> bool:
        """Get or set whether to draw the pen's strokes above other objects."""
        if top is not None:
            verify(top, bool)
            self._top = top
            if self._ref is not None:
                self._update_all()

        return self._top

    def _setup(self):
        self._screen._pens.add(self)
        render_id = self._screen._allocate_render_id()
        self._ref = render_id
        self._strokes[render_id] = self._coordinates
        self._stroke_visibility[render_id] = True
        self._screen._register_render_source(
            lambda render_id=render_id: self._render_stroke(render_id),
            render_id,
        )

    def _render_stroke(self, render_id):
        return PolylineNode(
            render_id,
            tuple((point.x(), point.y()) for point in self._strokes[render_id]),
            self._color.rgb(),
            self._width,
            None,
            self._stroke_visibility[render_id],
            'round',
            self._top,
        )

    def _remove_stroke(self, render_id):
        self._screen._remove_render(render_id)
        self._strokes.pop(render_id, None)
        self._stroke_visibility.pop(render_id, None)

    # noinspection PyProtectedMember
    def _update(self):
        if self._ref is None:
            raise PydrawError('Pen#update(): Pen has not been started.')

        self._strokes[self._ref] = self._coordinates
        self._stroke_visibility[self._ref] = True
        self._screen._invalidate_render(self._ref)

    def _update_all(self):
        for render_id in self._strokes:
            self._screen._invalidate_render(render_id)


class Object:
    """
    A base object containing a location and screen. This ensures coordinates are
    done with the root in the top left corner, and not at the center.
    """

    _PEN_SUPPORTED = True
    _parents = None  # Allocated only when this object joins a compound.

    def _invalidate_compounds(self):
        if self._parents:
            for parent in self._parents:
                parent._invalidate_bounds()

    def __init__(self, screen: Screen, x: float = 0, y: float = 0, location: Location = None):
        verify(screen, Screen, x, (float, int), y, (float, int), location, (Location, None))

        self._screen = screen
        self._location = location if location is not None else Location(x, y)

        # noinspection PyProtectedMember
        self._screen._add(self)

        # Most objects never draw trails, so avoid creating an unused Pen and
        # canvas line until pen() is actually called.
        self._pen = None

    def x(self, x: float = None) -> float:
        """Get or set the horizontal position in pixels."""
        if x is not None:
            verify(x, (float, int))
            self.moveto(x, self.y())

        return self._location.x()

    def y(self, y: float = None) -> float:
        """Get or set the vertical position in pixels."""
        if y is not None:
            verify(y, (float, int))
            self.moveto(self.x(), y)

        return self._location.y()

    def location(self) -> Location:
        """Return the object's position. Use :meth:`moveto` to reposition it."""
        return self._location

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs) -> None:
        """
        Can take either a tuple, Location, or two numbers (dx, dy)

        :return: None
        """

        self._location.move(*args, **kwargs)
        self.update()
        self._sync_pen()

    @_overload
    def moveto(self, x: float, y: float) -> None: ...

    @_overload
    def moveto(self, location: Location) -> None: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> None: ...

    def moveto(self, *args, **kwargs) -> None:
        """
        Move to a new location takes a Location, tuple, or two numbers (x, y)

        :return: None
        """

        self._location.moveto(*args, **kwargs)
        self.update()
        self._sync_pen()

    def front(self) -> None:
        """
        Brings the object to the front of the Screen
        (Imagine moving forward on the Z axis)

        :return: None
        """

        # noinspection PyProtectedMember
        self._screen._front(self)

    def back(self) -> None:
        """
        Brings the object to the back of the Screen
        (Imagine moving backward on the Z axis)

        :return: None
        """

        # noinspection PyProtectedMember
        self._screen._back(self)

    def remove(self) -> None:
        """Remove the object from its screen."""
        self._screen.remove(self)

    # Pen methods
    def _check_pen_supported(self, method: str = 'pen()') -> None:
        if not self._PEN_SUPPORTED:
            raise UnsupportedError(
                f'{type(self).__name__}#{method}: Pens are unsupported for this object.'
            )

    def _require_pen(self, method: str) -> Pen:
        self._check_pen_supported(method)
        if self._pen is None:
            raise PydrawError(
                f'{type(self).__name__}#{method}: this object has not started a Pen.'
            )

        return self._pen

    def _pen_location(self) -> Location:
        return Location(self.x(), self.y())

    def _sync_pen(self) -> None:
        pen = getattr(self, '_pen', None)
        if pen is None or not pen.drawing():
            return

        location = self._pen_location()
        if pen.location() != location:
            pen.moveto(location)

    def pen(self, color: Color = Color('black'), width: int = 2, top: bool = False) -> Pen:
        """Start or resume a trail and return its pen. Shapes draw from their center."""
        self._check_pen_supported('pen()')
        Color._require_solid(color, 'Object.pen()')
        verify(width, int, top, bool)

        if self._pen is None:
            location = self._pen_location()
            self._pen = Pen(
                self._screen, location.x(), location.y(), color, width, top
            )
        else:
            self._pen.color(color)
            self._pen.width(width)
            self._pen.top(top)
            if not self._pen.drawing():
                self._pen.moveto(self._pen_location())

        self._pen.drawing(True)
        return self._pen

    def pen_clear(self) -> None:
        """Erase all strokes drawn by this object's pen."""
        self._require_pen('pen_clear()').clear()

    def pen_stop(self) -> bool:
        """Stop drawing a trail and return the pen's drawing state."""
        return self._require_pen('pen_stop()').drawing(False)

    def pen_width(self, width: int = None) -> int:
        """Get or set the width of this object's pen in pixels."""
        return self._require_pen('pen_width()').width(width)

    def pen_top(self, top: bool = None) -> bool:
        """Get or set whether the trail is drawn above other objects."""
        return self._require_pen('pen_top()').top(top)

    # # noinspection PyProtectedMember
    # def add(self) -> None:
    #     """
    #     Should only be used to add an object that has been removed (via .remove() or Screen.clear()
    #     :return: None
    #     """
    #     if self in self._screen.objects():
    #         raise PydrawError('Error adding object: Object already in Screen.objects()')
    #
    #     self._setup()
    #     self._screen._add(self)

    def _setup(self):
        """
        To be overriden.
        """
        pass

    # noinspection PyProtectedMember
    def _check(self) -> None:
        if self._screen is None:
            return

        if not self._screen.contains(self):
            if self in self._screen._gridlines or self in self._screen._helpers:
                return

            raise PydrawError(
                f'{type(self).__name__}#update(): object is not on its Screen.'
            )

    def update(self) -> None:
        """
        To be overriden.
        """
        pass


class Renderable(Object):
    """
    Base class for drawable, transformable shapes.

    Dimensions are signed. Before rotation, a negative width extends left
    of the anchor and a negative height extends upward. Use :meth:`bounds`
    for the enclosing box with nonnegative dimensions.

    Subclasses provide their own geometry and rendering details. ``update()``
    synchronizes the rendered object with its current state; subclasses may
    rebuild geometry when a change cannot be applied in place.
    """

    # bounds() cache. Class-level defaults so every subclass inherits them, even
    # ones like CustomPolygon that build their state without calling __init__.
    # Keyed on the transform parameters (see bounds()); the first compute on an
    # instance shadows these with per-instance values.
    _bounds_sig = None
    _bounds_cache = None

    def _pen_location(self) -> Location:
        return self.center()

    def _render_color(self, color):
        return None if color == Color.NONE else color.rgb()

    def _render_node(self):
        return PolygonNode(
            self._render_id,
            tuple((vertex.x(), vertex.y()) for vertex in self.vertices()),
            self._render_color(self._color) if self._fill else None,
            self._render_color(self._border),
            self._border_width,
            self._visible,
        )

    def _register_render(self):
        self._render_id = self._screen._register_render_source(self._render_node)
        self._ref = self._render_id

    def _restore_render(self):
        self._screen._register_render_source(self._render_node, self._render_id)

    def _invalidate_render(self):
        self._invalidate_compounds()
        self._screen._invalidate_render(self._render_id)

    def __init__(self, screen: Screen, x: float = 0, y: float = 0, width: float = 10, height: float = 10,
                 color: Color = Color('black'),
                 border: Color = Color.NONE,
                 fill: bool = True,
                 rotation: float = 0,
                 visible: bool = True,
                 location: Location = None):
        verify(width, (float, int), height, (float, int), color, Color, border, (Color, None),
               fill, bool, rotation, (float, int), visible, bool)
        super().__init__(screen, x, y, location)
        self._width = width
        self._height = height
        self._color = color
        self._border = border if border is not None else Color('')
        self._border_width = 1
        self._fill = fill
        self._angle = rotation
        self._last_angle = rotation
        self._visible = visible

        self._setup()

    def x(self, x: float = None) -> float:
        if x is not None:
            verify(x, (float, int))
            self.moveto(x, self.y())

        return self._location.x()

    def y(self, y: float = None) -> float:
        if y is not None:
            verify(y, (float, int))
            self.moveto(self.x(), y)

        return self._location.y()

    def location(self) -> Location:
        return self._location

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs) -> None:
        """
        Can take either a tuple, Location, or two numbers (dx, dy)

        :return: None
        """

        before_x = self._location._x
        before_y = self._location._y
        self._location.move(*args, **kwargs)
        self._translate(self._location._x - before_x, self._location._y - before_y)

    @_overload
    def moveto(self, x: float, y: float) -> None: ...

    @_overload
    def moveto(self, location: Location) -> None: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> None: ...

    def moveto(self, *args, **kwargs) -> None:
        """
        Move to a new location takes a Location, tuple, or two numbers (x, y)

        :return: None
        """

        before_x = self._location._x
        before_y = self._location._y
        self._location.moveto(*args, **kwargs)
        self._translate(self._location._x - before_x, self._location._y - before_y)

    def _translate(self, dx: float, dy: float) -> None:
        """
        Shift the object by (dx, dy) without rebuilding its geometry.

        A translation moves every vertex by the same delta and leaves the
        rotation untouched, so we can shift the canvas item relatively (a
        single C-level canvas op) and shift the cached vertices in place,
        rather than re-deriving them from the shape via _update_coords().
        """

        if dx == 0 and dy == 0:
            return

        for vertex in self._vertices:
            vertex._x += dx
            vertex._y += dy

        self._invalidate_render()
        self._sync_pen()

    def width(self, width: float = None) -> float:
        """
        Get or set the width of the Renderable.

        :param width: the width to set to in pixels, if any
        :return: the width of the object
        """

        if width is not None:
            verify(width, (float, int))
            self._width = width
            self._update_coords()

        return self._width

    def height(self, height: float = None) -> float:
        """
        Get or set the height of the Renderable.

        :param height: the height to set to in pixels, if any
        :return: the height of the object
        """

        if height is not None:
            verify(height, (float, int))
            self._height = height
            self._update_coords()

        return self._height

    @_overload
    def center(self, x: float, y: float, *, centroid: bool = ...) -> Location: ...

    @_overload
    def center(self, location: Location, *, centroid: bool = ...) -> Location: ...

    @_overload
    def center(self, *, move_to: Location = ..., x: float = ..., y: float = ..., centroid: bool = ...) -> Location: ...

    def center(self, *args, **kwargs) -> Location:
        """
        Get or set the object's center.

        By default the center is the midpoint of the object's unrotated
        bounding rectangle. With ``centroid=True``, it is the arithmetic mean
        of the current vertices (not an area-weighted polygon centroid).

        :param move_to: if defined, Move the center to a new Location (Easily center objects!)
        :param x: if defined, move the center x-coordinate to the specified value
        :param y: if defined, move the center y-coordinate to the specified value
        :return: Location object representing center of Renderable
        """

        verify_keywords(kwargs, ('move_to', 'x', 'y', 'centroid'), 'Renderable#center()')

        centroid = kwargs.get('centroid', False)
        if type(centroid) is not bool:
            raise InvalidArgumentError(
                'Renderable#center(): centroid must be a bool.'
            )

        has_keyword_move = any(key in kwargs for key in ('move_to', 'x', 'y'))

        # Complete positional setters are the animation hot path. Dispatching
        # directly to _center preserves CustomPolygon specialization while
        # avoiding a current-center lookup, clone, and Location.moveto parse.
        if not has_keyword_move and len(args) == 2:
            x, y = args
            if ((type(x) is float or type(x) is int)
                    and (type(y) is float or type(y) is int)):
                return self._center(Location._raw(x, y), centroid=centroid)

        if not has_keyword_move and len(args) == 1:
            target = args[0]
            if type(target) is Location:
                return self._center(
                    Location._raw(target._x, target._y), centroid=centroid,
                )
            if (type(target) is tuple and len(target) == 2
                    and (type(target[0]) is float or type(target[0]) is int)
                    and (type(target[1]) is float or type(target[1]) is int)):
                return self._center(
                    Location._raw(target[0], target[1]), centroid=centroid,
                )

        # Complete keyword setters can skip the same current-center work. Keep
        # mixed move_to/x/y calls on the compatibility parser below, where the
        # later x/y values intentionally override move_to components.
        if len(args) == 0 and 'move_to' in kwargs \
                and 'x' not in kwargs and 'y' not in kwargs:
            target = kwargs['move_to']
            if type(target) is Location:
                return self._center(
                    Location._raw(target._x, target._y), centroid=centroid,
                )
            if (type(target) is tuple and len(target) == 2
                    and (type(target[0]) is float or type(target[0]) is int)
                    and (type(target[1]) is float or type(target[1]) is int)):
                return self._center(
                    Location._raw(target[0], target[1]), centroid=centroid,
                )

        if len(args) == 0 and 'move_to' not in kwargs \
                and 'x' in kwargs and 'y' in kwargs:
            x, y = kwargs['x'], kwargs['y']
            if ((type(x) is float or type(x) is int)
                    and (type(y) is float or type(y) is int)):
                return self._center(Location._raw(x, y), centroid=centroid)

        if len(args) == 0:
            # centroid is only a getter modifier; without an actual move request
            # (positional args or move_to/x/y) this is a pure getter.
            if not has_keyword_move:
                return self._center(centroid=centroid)

        location = Location(self._center(centroid=centroid))

        if len(args) != 0:
            if len(args) == 1 and (type(args[0]) is Location or type(args[0]) is tuple):
                location.moveto(args[0])
            elif type(args[0]) == float or type(args[0]) is int:
                if len(args) != 2:
                    raise InvalidArgumentError(
                        'Renderable#center(): expected both x and y.'
                    )
                elif type(args[1]) is not float and type(args[1]) is not int:
                    raise InvalidArgumentError(
                        'Renderable#center(): expected a tuple/Location or two numbers (x, y).'
                    )

                location.moveto(args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Renderable#center(): expected a tuple/Location or two numbers (x, y).'
                )

        if len(kwargs) != 0:
            # TODO: Shouldn't this be called "location", not "move_to"
            if 'move_to' in kwargs:
                if type(kwargs['move_to']) is Location or type(kwargs['move_to']) is tuple:
                    location.moveto(kwargs['move_to'])
                else:
                    raise InvalidArgumentError(
                        'Renderable#center(): expected a tuple/Location or two numbers (x, y).'
                    )

            if 'x' in kwargs:
                if type(kwargs['x']) is float or type(kwargs['x']) is int:
                    location.x(kwargs['x'])
                else:
                    raise InvalidArgumentError(
                        'Renderable#center(): expected a tuple/Location or two numbers (x, y).'
                    )
            if 'y' in kwargs:
                if type(kwargs['y']) is float or type(kwargs['y']) is int:
                    location.y(kwargs['y'])
                else:
                    raise InvalidArgumentError(
                        'Renderable#center(): expected a tuple/Location or two numbers (x, y).'
                    )
        return self._center(location, centroid)

    def _center(self, move_to: Location = None, centroid: bool = False):
        if centroid:
            # This remains the historical vertex mean, not an area-weighted
            # polygon centroid.
            center_x = sum(vertex._x for vertex in self._vertices) / len(self._vertices)
            center_y = sum(vertex._y for vertex in self._vertices) / len(self._vertices)
        else:
            center_x = self._location._x + self._width / 2
            center_y = self._location._y + self._height / 2

        if move_to is not None:
            verify(move_to, Location)
            self.move(move_to._x - center_x, move_to._y - center_y)
            return move_to

        return Location._raw(center_x, center_y)

    def rotation(self, angle: float = None) -> float:
        """
        Get or set the rotation of the object.

        :param angle: the angle to set the rotation to in degrees, if any
        :return: the angle of the object's rotation in degrees
        """

        if angle is not None:
            verify(angle, (float, int))
            self._angle = angle
            self._update_coords()

        return self._angle % 360

    def rotate(self, angle_diff: float = 0) -> None:
        """
        Rotate the angle of the object by a difference, in degrees

        :param angle_diff: the angle difference to rotate by
        :return: None
        """

        verify(angle_diff, (float, int))
        self.rotation(self._angle + angle_diff)

    def angleto(self, obj) -> float:
        """
        Retrieve the angle between this object and another (based on 0 degrees at 12 o'clock)

        :param obj: the Object/Location to get the angle to.
        :return: the angle in degrees as a float
        """

        if isinstance(obj, Object):
            obj = obj.location()
        elif type(obj) is not Location and type(obj) is not tuple:
            raise InvalidArgumentError(
                f'Renderable#angleto(): expected a Renderable or Location; received {type(obj)} ({obj!r}).'
            )

        location = Location(obj[0], obj[1])
        # theta = -math.atan2(location.x() - self.x(), location.y() - self.y()) - math.radians(self.rotation())
        theta = math.atan2(location.y() - self.center().y(), location.x() - self.center().x()) \
                - math.radians(self.rotation()) + math.pi / 2
        theta = math.degrees(theta)

        return theta

    def lookat(self, obj) -> None:
        """
        Look at another object (Objects or Locations)

        :param obj: the Object/Location to look at.
        :return: None
        """

        theta = self.angleto(obj)
        self.rotate(theta)

    def forward(self, distance: float) -> None:
        """
        Move the Renderable forward by distance at its current heading (rotation/angle)

        :param distance: the distance to move forward (hypotenuse)
        :return: None
        """

        dx = distance * math.sin(math.radians(self._angle))
        dy = distance * -math.cos(math.radians(self._angle))

        self.move(dx, dy)

    def backward(self, distance: float) -> None:
        """
        Move the Renderable backward by distance at its current heading (rotation/angle)

        :param distance: the distance to move backward (hypotenuse)
        :return: None
        """

        self.forward(-distance)

    def color(self, color: Color = None) -> Color:
        """
        Get or set the color of the object

        :param color: the color to set to, if any
        :return: the color of the object
        """

        if color is not None:
            verify(color, Color)

            if self._color == color:
                return self._color

            self._color = color
            self._invalidate_render()

        return self._color

    def border(self, color: Color = None, width: float = None, fill: bool = None) -> Color:
        """
        Add or get the border of the object

        :param color: the color to set the border too, set to Color.NONE to remove border
        :param width: the width of the border
        :param fill: whether to fill the polygon.
        :return: The Color of the border
        """

        update = False

        if color is not None:
            verify(color, Color)
            self._border = color
            update = True
        if fill is not None:
            verify(fill, bool)
            self._fill = fill
            update = True
        if width is not None:
            verify(width, (float, int))
            self._border_width = width
            update = True

        if update:
            self._invalidate_render()

        return self._border

    def border_width(self, width: float = None) -> float:
        """
        Gets or sets the border width

        :param width: the border width to set to
        :return: the border width
        """

        if width is not None:
            verify(width, (float, int))
            self._border_width = width
            self._invalidate_render()

        return self._border_width

    def fill(self, fill: bool = None) -> bool:
        """
        Returns or sets the current fill boolean

        :param fill: a new fill value, whether to fill the polygon
        :return: the fill value
        """

        if fill is not None:
            verify(fill, bool)
            self._fill = fill
            self._invalidate_render()

        return self._fill

    def distance(self, obj) -> float:
        """
        Return the center-to-center Euclidean distance in pixels.

        A ``Location`` is measured from this object's center; a Renderable is
        measured from the other object's reported center. This is not an
        edge-to-edge or collision distance.

        :param obj: the Renderable/location to check distance between
        :return: the distance between this obj and the passed Renderable/Location.
        """

        if type(obj) is not Location and not isinstance(obj, Renderable):
            raise InvalidArgumentError(
                f'Renderable#distance(): expected a Renderable or Location; '
                f'received {type(obj)} ({obj!r}).'
            )

        location = obj if type(obj) is Location else obj.center()

        return math.sqrt((location.x() - self.center().x()) ** 2 + (location.y() - self.center().y()) ** 2)

    def visible(self, visible: bool = None) -> bool:
        """
        Get or set the visibility of the renderable.

        :param visible: the new visibility value, if any
        :return: the visibility value
        """

        if visible is not None:
            verify(visible, bool)
            self._visible = visible
            self._invalidate_render()

        return self._visible

    def transform(self, transform: tuple = None) -> tuple:
        """
        Get or set the transform of the Renderable.
        Transforms represent the width, height, and rotation of Renderables.

        You can retrieve a Transform from a Renderable with this method and set the transform the same way.

        :param transform: the transform to set to, if any.
        :return: the transform
        """

        if transform is not None:
            verify(transform, tuple)
            if not len(transform) == 3:
                raise InvalidArgumentError(
                    'Renderable#transform(): expected (width, height, rotation).'
                )
            verify(transform[0], (float, int), transform[1], (float, int), transform[2], (float, int))

            update_width = transform[0] != self._width
            update_height = transform[1] != self._height
            update_rotation = transform[2] % 360 != self._angle % 360

            if not update_width and not update_height and not update_rotation:
                return self._width, self._height, self._angle % 360

            self._width = transform[0]
            self._height = transform[1]
            self._angle = transform[2]

            self._update_coords()

        return self._width, self._height, self._angle % 360

    def clone(self):
        """Create an independent shape with the same geometry and appearance."""
        clone = type(self)(self._screen, self.x(), self.y(), self.width(), self.height(),
                           self.color(), self.border(), self.fill(),
                           rotation=self.rotation(), visible=self.visible())
        clone.border_width(self.border_width())
        return clone

    def vertices(self) -> list:
        """
        Return the shape's vertices as ``Location`` objects.

        Vertex count and ordering are subclass-specific; callers should not
        assume that every Renderable starts at the top-left corner or uses the
        same winding order.

        :return: a list of Locations representing the vertices
        """

        return self._get_vertices()

    # noinspection PyProtectedMember
    def bounds(self) -> (Location, float, float):
        """
        Get the location and dimensions of a bounding box that contains the entire shape

        :return: a tuple containing the Location, width, and height.
        """

        # Bounds only change when the object is moved/rotated/resized, so key a
        # cache on those transform parameters. Repeated queries between moves --
        # e.g. the same object across an all-pairs or one-vs-many overlaps() sweep
        # -- then reuse the result instead of re-querying the canvas each time.
        loc = self._location
        sig = (loc._x, loc._y, self._angle, self._width, self._height)
        if sig == self._bounds_sig:
            return self._bounds_cache

        vertices = self.vertices()
        x_values = [vertex.x() for vertex in vertices]
        y_values = [vertex.y() for vertex in vertices]
        result = (
            Location(min(x_values), min(y_values)),
            max(x_values) - min(x_values),
            max(y_values) - min(y_values),
        )

        self._bounds_sig = sig
        self._bounds_cache = result
        return result

    @_overload
    def contains(self, __x: float, __y: float) -> bool: ...

    @_overload
    def contains(self, __location: Location) -> bool: ...

    @_overload
    def contains(self, __xy: Tuple[float, float]) -> bool: ...

    def contains(self, *args) -> bool:
        """
        Returns whether a Location is contained within the object.

        :param args: You may pass in either two numbers, a Location, or a tuple containing and x and y point.
        :return: a boolean value representing whether the point is within the vertices of the object.
        """

        if len(args) == 2 and all(type(value) in (int, float) for value in args):
            x, y = args
        else:
            x, y = Location(*args)

        # A polygon's vertices can extend outside its nominal dimensions.
        # The anchor can be either end of each axis when dragging or resizing.
        if not isinstance(self, (CustomRenderable, Polygon)) and self._angle == 0:
            x1, y1 = self.x(), self.y()
            x2, y2 = x1 + self.width(), y1 + self.height()
            if not (x1 <= x <= x2 or x2 <= x <= x1):
                return False
            if not (y1 <= y <= y2 or y2 <= y <= y1):
                return False

        # Pre-extract raw (x, y) floats once so the ray-cast loop does pure
        # float math instead of calling Location.x()/.y() on every vertex, every
        # pass. This is the single biggest cost for high-vertex shapes.
        vertices = [(vertex.x(), vertex.y()) for vertex in self.vertices()]
        return self._contains_point(vertices, x, y)

    @staticmethod
    def _contains_point(vertices: list, x: float, y: float) -> bool:
        """
        Test whether raw coordinates contain a point.

        This internal form skips public argument validation and lets collision
        checks reuse vertices that have already been converted to numeric tuples.
        """

        count = 0
        n = len(vertices)

        p1x, p1y = vertices[0]
        for i in range(1, n + 1):
            # A cool trick that gets the next index in an array, or the first index if i is the last index.
            # (since we start at index 1)
            p2x, p2y = vertices[i % n]

            # make sure we're in the ballpark on the y-axis (actually able to intersect on the x-axis)
            if y > (p1y if p1y < p2y else p2y):

                # Same thing as above
                if y <= (p1y if p1y > p2y else p2y):

                    # Make sure our x is at least less than the max x of this line. (since we're travelling right)
                    if x <= (p1x if p1x > p2x else p2x):

                        # If our y's are equal, that means this line is flat on the x, which makes us tricked until now.
                        # We now realize we were never in the ballpark in the first place.
                        if p1y != p2y:

                            # Now we get a possible intersection point from left to right.
                            intersects_x = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x

                            # if the line was vertical or we actually intersected it
                            if p1x == p2x or x <= intersects_x:
                                count += 1

            # move up the ladder next vertices and edge
            p1x, p1y = p2x, p2y

        return not (count % 2 == 0)

    def overlaps(self, other: 'Union[Renderable, CompoundObject]') -> bool:
        """Test for contact with a shape or any renderable member of a group."""

        if not isinstance(other, Renderable):
            # CompoundObject imports Renderable. Defer this import until both exist.
            # from pydraw.compound import CompoundObject

            if isinstance(other, CompoundObject):
                return other.overlaps(self)
            raise InvalidArgumentError(
                f'Renderable.overlaps(): expected a Renderable or CompoundObject, received {type(other).__name__}.'
            )

        # Visibility only controls drawing. Collisions use the same live geometry.
        bounds = self.bounds()
        other_bounds = other.bounds()

        min_ax = bounds[0].x()
        max_ax = min_ax + bounds[1]

        min_bx = other_bounds[0].x()
        max_bx = min_bx + other_bounds[1]

        min_ay = bounds[0].y()
        max_ay = min_ay + bounds[2]

        min_by = other_bounds[0].y()
        max_by = min_by + other_bounds[2]

        a_left_b = max_ax < min_bx
        a_right_b = min_ax > max_bx
        a_above_b = min_ay > max_by
        a_below_b = max_ay < min_by

        if a_left_b or a_right_b or a_above_b or a_below_b:
            return False

        vertices1 = None
        vertices2 = None
        shape1 = None
        shape2 = None

        # Check if one shape is entirely inside the other shape
        if (min_ax >= min_bx and max_ax <= max_bx) and (min_ay >= min_by and max_ay <= max_by):
            vertices1 = self.vertices()
            point = vertices1[0]
            vertices2 = other.vertices()
            shape2 = [(vertex.x(), vertex.y()) for vertex in vertices2]
            if self._contains_point(shape2, point.x(), point.y()):
                return True

        if (min_bx >= min_ax and max_bx <= max_ax) and (min_by >= min_ay and max_by <= max_ay):
            if vertices2 is None:
                vertices2 = other.vertices()
            point = vertices2[0]
            if vertices1 is None:
                vertices1 = self.vertices()
            shape1 = [(vertex.x(), vertex.y()) for vertex in vertices1]
            if self._contains_point(shape1, point.x(), point.y()):
                return True

        # Next we are going to use a sweeping line algorithm.
        # Essentially we will process the lines on the x-axis, one coordinate at a time (imagine a vertical line scan).
        # Then we will look for their orientations. We will essentially make sure its impossible they do not cross.
        # Pre-extract raw (x, y) floats once. The edge-vs-edge test below is
        # O(n*m) and previously called Location.x()/.y() millions of times on
        # high-vertex shapes; from here on we work on plain float tuples instead.
        if shape1 is None:
            if vertices1 is None:
                vertices1 = self.vertices()
            shape1 = [(vertex.x(), vertex.y()) for vertex in vertices1]
        if shape2 is None:
            if vertices2 is None:
                # noinspection PyProtectedMember
                vertices2 = other.vertices()
            shape2 = [(vertex.x(), vertex.y()) for vertex in vertices2]

        # Orientation method that will determine if it is a triangle (and in what direction [cc or ccw]) or a line.
        def orientation(point1, point2, point3) -> int:
            """
            Internal method that will determine the orientation of three points. They can be a clockwise triangle,
            counterclockwise triangle, or a co-linear line segment.

            :param point1: the first point of the main line segment
            :param point2: the second point of the main line segment
            :param point3: the third point to check from another line segment
            :return: the orientation of the passed points (1 clockwise, -1 counter-clockwise, 0 co-linear)
            """
            result = (float(point2[1] - point1[1]) * (point3[0] - point2[0])) - \
                     (float(point2[0] - point1[0]) * (point3[1] - point2[1]))

            if result > 0:
                return 1
            elif result < 0:
                return -1
            else:
                return 0

        def point_on_segment(point1, point2, point3) -> bool:
            """
            Returns if point3 lies on the segment formed by point1 and point2.
            """

            return max(point1[0], point3[0]) >= point2[0] >= min(point1[0], point3[0]) \
                   and max(point1[1], point3[1]) >= point2[1] >= min(point1[1], point3[1])

        # Okay to begin actually detecting orientations, we want to loop through some edges. But only ones that are
        # relevant. In order to do this we will first have to turn the list of vertices into a list of edges.
        # Then we will look through the lists of edges and find the ones closest to each other.

        shape1_edges = []
        shape2_edges = []

        shape1 = tuple(shape1[:]) + (shape1[0],)
        shape2 = tuple(shape2[:]) + (shape2[0],)

        shape1_point1 = shape1[0]
        for i in range(1, len(shape1)):
            shape1_point2 = shape1[i % len(shape1)]  # 1, 2, 3, 3 % 5
            shape1_edges.append((shape1_point1, shape1_point2))
            shape1_point1 = shape1_point2

        shape2_point1 = shape2[0]
        for i in range(1, len(shape2)):
            shape2_point2 = shape2[i % len(shape2)]
            shape2_edges.append((shape2_point1, shape2_point2))
            shape2_point1 = shape2_point2

        # Now we are going to test the four orientations that the segments form.
        # For each edge of shape1 we compute its bounding box once, then skip any
        # edge of shape2 whose bounding box cannot touch it -- this prunes the vast
        # majority of the O(n*m) pairs when the shapes only meet (or miss) in a
        # small region, which is the common case.
        for edge1 in shape1_edges:
            p1, p2 = edge1
            e1_min_x = p1[0] if p1[0] < p2[0] else p2[0]
            e1_max_x = p1[0] if p1[0] > p2[0] else p2[0]
            e1_min_y = p1[1] if p1[1] < p2[1] else p2[1]
            e1_max_y = p1[1] if p1[1] > p2[1] else p2[1]

            for edge2 in shape2_edges:
                p3, p4 = edge2

                # Reject this pair if the two edges' bounding boxes don't overlap;
                # disjoint boxes can neither cross nor share a co-linear point.
                if e1_max_x < (p3[0] if p3[0] < p4[0] else p4[0]) or \
                        (p3[0] if p3[0] > p4[0] else p4[0]) < e1_min_x or \
                        e1_max_y < (p3[1] if p3[1] < p4[1] else p4[1]) or \
                        (p3[1] if p3[1] > p4[1] else p4[1]) < e1_min_y:
                    continue

                orientation1 = orientation(edge1[0], edge1[1], edge2[0])
                orientation2 = orientation(edge1[0], edge1[1], edge2[1])
                orientation3 = orientation(edge2[0], edge2[1], edge1[0])
                orientation4 = orientation(edge2[0], edge2[1], edge1[1])

                # If orientations 1 and 2 are strictly opposite as well as 3 and 4 then they intersect!
                # (Strict opposite signs -- a plain != would count a co-linear 0 as a crossing and
                # mis-fire on floating-point-collinear edges that don't actually touch.)
                if orientation1 * orientation2 < 0 and orientation3 * orientation4 < 0:
                    return True

                # There's some special cases we should check where a point from one segment is on the other segment
                if orientation1 == 0 and point_on_segment(edge1[0], edge2[0], edge1[1]):
                    return True

                if orientation2 == 0 and point_on_segment(edge1[0], edge2[1], edge1[1]):
                    return True

                if orientation3 == 0 and point_on_segment(edge2[0], edge1[0], edge2[1]):
                    return True

                if orientation4 == 0 and point_on_segment(edge2[0], edge1[1], edge2[1]):
                    return True

        # If none of the above conditions were ever met we just return False. Hopefully we are correct xD.
        return False

    def _get_vertices(self):
        real_shape = self._vertices
        return real_shape

    def _setup(self):
        if not hasattr(self, '_shape'):
            raise AttributeError('An error occurred while initializing a Renderable: '
                                 'Is _shape set? (Advanced Users Only)')

        shape = self._shape  # List of normal vertices.

        width = self._width
        height = self._height

        scale_factor = (
            width / _NORMALIZED_SHAPE_SIZE,
            height / _NORMALIZED_SHAPE_SIZE,
        )

        cx = 0
        cy = 0

        vertices = [Location(vertex[0], vertex[1]) for vertex in shape]

        for vertex in vertices:
            vertex.moveto(scale_factor[0] * (vertex.x() - cx) + cx, -scale_factor[1] * (vertex.y() - cy) + cy)

            vertex.move(self.x() + width / 2, self.y() + height / 2)

        self._vertices = vertices

        self._vertices = self._rotate(self._vertices, self._angle)
        self._register_render()

    def _rotate(self, vertices: list, angle: float, pivot: Location = None) -> list:
        # We have to update here since we cannot remember previous rotations (update method call won't cut it)!
        # vertices = self._vertices

        # First get some values that we're going to use later
        theta = math.radians(angle)
        cosine = math.cos(theta)
        sine = math.sin(theta)

        if pivot is None:
            centroid_x = self.center().x()
            centroid_y = self.center().y()
        else:
            centroid_x = pivot.x()
            centroid_y = pivot.y()

        new_vertices = []
        for vertex in vertices:
            # We have to create these separately because they're ironically used in each other's calculations xD
            old_x = vertex.x() - centroid_x
            old_y = vertex.y() - centroid_y

            new_x = (old_x * cosine - old_y * sine) + centroid_x
            new_y = (old_x * sine + old_y * cosine) + centroid_y
            new_vertices.append(Location(new_x, new_y))

        return new_vertices

    def _update_coords(self):
        shape = self._shape  # List of normal vertices.

        # Hoist per-object constants out of the vertex loops. (cx/cy were always
        # 0, so the old `(v - c) + c` was a no-op.)
        scale_x = self._width / _NORMALIZED_SHAPE_SIZE
        scale_y = self._height / _NORMALIZED_SHAPE_SIZE
        offset_x = self.x() + self._width / 2
        offset_y = self.y() + self._height / 2

        # Build the final vertices directly, instead of creating each Location
        # and then re-parsing args through moveto()/move() per vertex.
        vertices = [Location._raw(scale_x * vertex[0] + offset_x,
                                  -scale_y * vertex[1] + offset_y) for vertex in shape]

        if self._angle % 360 != 0:
            vertices = self._rotate(vertices, self._angle)
        self._vertices = vertices
        self._invalidate_render()

    def update(self):
        self._check()
        self._update_coords()
        self._last_angle = self._angle


class CustomRenderable(Renderable):
    """Base class for renderables that provide their own geometry or drawing behavior."""
    pass


class RoundedRectangle(CustomRenderable):
    """
    A rectangle with rounded corners.

    The requested radius is retained by :meth:`radius`, while the effective
    geometry clamps it to half the rectangle's width and height.
    """

    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ..., radius: float = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, location: Location, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ..., radius: float = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, (int, float), (int, float), (int, float), (int, float),
                  Color, Color, bool, (int, float), bool, (int, float))
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True,
                     radius: float = 10):
            self._radius = self._validate_radius(radius)
            super().__init__(screen, x, y, width, height, color, border,
                             fill, rotation, visible)

        @overload(Screen, Location, (int, float), (int, float), Color, Color,
                  bool, (int, float), bool, (int, float))
        def __init__(self, screen: Screen, location: Location, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True,
                     radius: float = 10):
            self._radius = self._validate_radius(radius)
            super().__init__(screen, location.x(), location.y(), width, height,
                             color, border, fill, rotation, visible)

    def radius(self, radius: float = None) -> float:
        """
        Get or set the requested corner radius in pixels.

        The rendered radius is clamped to no more than half the current width
        and height, so a requested value can be larger than the effective
        corner radius.

        :param radius: the radius to set
        :return: the radius
        """

        if radius is not None:
            self._radius = self._validate_radius(radius)
            self._bounds_sig = None
            self._update_coords()

        return self._radius

    @staticmethod
    def _validate_radius(radius):
        verify(radius, (float, int))
        if radius < 0:
            raise InvalidArgumentError(
                'RoundedRectangle#radius(): radius must be non-negative.'
            )
        return radius

    def clone(self) -> 'RoundedRectangle':
        clone = RoundedRectangle(
            self._screen,
            self.x(),
            self.y(),
            self.width(),
            self.height(),
            self.color(),
            self.border(),
            self.fill(),
            self.rotation(),
            self.visible(),
            self.radius(),
        )
        clone.border_width(self.border_width())
        return clone

    def _setup(self):
        self._rebuild_vertices()
        self._register_render()

    def _rebuild_vertices(self):
        radius = min(self._radius, abs(self._width) / 2, abs(self._height) / 2)
        x = self.x()
        y = self.y()
        width = self._width
        height = self._height

        if radius == 0:
            vertices = [
                Location._raw(x, y),
                Location._raw(x + width, y),
                Location._raw(x + width, y + height),
                Location._raw(x, y + height),
            ]
        else:
            segments = max(2, min(8, int(math.ceil(radius / 4))))
            # Reflect the corner offsets and arcs along with the rectangle.
            rx = math.copysign(radius, width)
            ry = math.copysign(radius, height)
            corners = (
                (x + width - rx, y + ry, -90),
                (x + width - rx, y + height - ry, 0),
                (x + rx, y + height - ry, 90),
                (x + rx, y + ry, 180),
            )
            vertices = []
            for center_x, center_y, start_angle in corners:
                for step in range(segments + 1):
                    angle = math.radians(start_angle + 90 * step / segments)
                    vertices.append(Location._raw(
                        center_x + rx * math.cos(angle),
                        center_y + ry * math.sin(angle),
                    ))

        if self._angle % 360 != 0:
            vertices = self._rotate(vertices, self._angle)
        self._vertices = vertices

    def _update_coords(self):
        self._rebuild_vertices()
        self._invalidate_render()

    def update(self):
        self._check()
        self._update_coords()


# noinspection PyProtectedMember
class CustomPolygon(CustomRenderable):
    """
    An Irregular Polygon that is passed a list of vertices that can be rotated and translated!
    """

    # The below "# noqa" removes a small inspection by pycharm as it complains we do not call the constructor.
    def __init__(self, screen: Screen, vertices: list,  # noqa
                 color: Color = Color('black'),
                 border: Color = None,
                 fill: bool = True,
                 rotation: float = 0,
                 visible: bool = True):
        verify(screen, Screen, color, Color, border, (Color, None), fill, bool,
               rotation, (float, int), visible, bool)
        if not isinstance(vertices, (list, tuple)) or len(vertices) < 3:
            raise InvalidArgumentError(
                'CustomPolygon(): expected at least three vertices.'
            )

        real_vertices = []
        for vertex in vertices:
            if type(vertex) is not Location and type(vertex) is not tuple:
                raise InvalidArgumentError(
                    'CustomPolygon(): each vertex must be a Location or (x, y) tuple.'
                )
            real_vertices.append(Location(vertex))

        self._screen = screen
        self._color = color
        self._border = border if border is not None else Color.NONE
        self._border_width = 1
        self._fill = fill
        self._angle = rotation
        self._visible = visible

        xmin = min(vertex.x() for vertex in real_vertices)
        xmax = max(vertex.x() for vertex in real_vertices)
        ymin = min(vertex.y() for vertex in real_vertices)
        ymax = max(vertex.y() for vertex in real_vertices)

        self._vertices = real_vertices
        self._current_vertices = [vertex.clone() for vertex in real_vertices]

        # Pending translation not yet folded into _current_vertices. move() just
        # accumulates the delta here (O(1)); vertices() applies it once, lazily,
        # collapsing any run of moves into a single pass. See _flush_vertices().
        self._vertex_offset = [0.0, 0.0]

        self._location = Location(xmin, ymin)
        self._base_width = self._width = xmax - xmin
        self._base_height = self._height = ymax - ymin

        self._base_location = self._location.clone()
        mean_x = sum(v.x() for v in real_vertices) / len(real_vertices)
        mean_y = sum(v.y() for v in real_vertices) / len(real_vertices)
        self._pivot_x = (mean_x - xmin) / self._base_width if self._base_width else 0
        self._pivot_y = (mean_y - ymin) / self._base_height if self._base_height else 0

        self._screen._add(self)
        self._register_render()

        if self._angle % 360 != 0:
            self._update_coords()

        self._pen = None

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs):
        """
        Can take either a tuple, Location, or two numbers (dx, dy)

        :return: None
        """

        before_x = self._location._x
        before_y = self._location._y
        self._location.move(*args, **kwargs)  # Does the arg parsing for us

        # Use a relative canvas move (exact) rather than moveto(), which
        # positions by the item's bounding box and lands 1px off because the
        # outline inflates the bbox beyond the geometry coordinates.
        dx = self._location._x - before_x
        dy = self._location._y - before_y
        if dx == 0 and dy == 0:
            return
        self._vertex_offset[0] += dx
        self._vertex_offset[1] += dy
        self._invalidate_render()
        self._sync_pen()

    @_overload
    def moveto(self, x: float, y: float) -> None: ...

    @_overload
    def moveto(self, location: Location) -> None: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> None: ...

    def moveto(self, *args, **kwargs):
        """
        Move to a new location takes a Location, tuple, or two numbers (x, y)

        :return: None
        """

        before_x = self._location._x
        before_y = self._location._y
        self._location.moveto(*args, **kwargs)

        # Relative canvas move by the delta (see move() for why not moveto()).
        dx = self._location._x - before_x
        dy = self._location._y - before_y
        if dx == 0 and dy == 0:
            return
        self._vertex_offset[0] += dx
        self._vertex_offset[1] += dy
        self._invalidate_render()
        self._sync_pen()

    def width(self, width: float = None) -> float:
        """
        Get the width of the CustomPolygon

        :param width: the new width to scale to in pixels, if any
        :return: the width of the object
        """

        if width is not None:
            verify(width, (float, int))

            if self._width == width:
                return width

            self._width = width
            self._update_coords()

        return self._width

    def height(self, height: float = None) -> float:
        """
        Get the height of the Polygon

        :param height: The new height to scale to in px.
        :return: the height of the object
        """

        if height is not None:
            verify(height, (float, int))

            if self._height == height:
                return height

            self._height = height
            self._update_coords()

        return self._height

    def rotate(self, angle_diff: float = 0) -> None:
        verify(angle_diff, (float, int))

        if angle_diff == 0:
            return

        self._angle = (self._angle + angle_diff) % 360
        self._update_coords()

    def rotation(self, angle: float = None) -> float:
        """
        Gets or sets the rotation of the CustomPolygon.

        :param angle: the angle to rotate the polygon to
        :return: the angle that was set
        """

        if angle is not None:
            verify(angle, (float, int))

            if angle % 360 == self._angle % 360:
                return self._angle % 360

            self._angle = angle
            self._update_coords()

        return self._angle % 360

    def _center(self, move_to: Location = None, centroid: bool = False) -> Location:
        if not centroid:
            center = Location(
                self._location.x() + self._width / 2,
                self._location.y() + self._height / 2,
            )

            if move_to is not None:
                verify(move_to, Location)
                self.move(move_to.x() - center.x(), move_to.y() - center.y())
                center.moveto(move_to)

            return center

        # Use the arithmetic mean of the vertices so this agrees with the
        # centroid=True contract on Renderable, rather than an area centroid.
        x_list = []
        y_list = []
        for vertex in self.vertices():
            x_list.append(vertex.x())
            y_list.append(vertex.y())

        centroid_x = sum(x_list) / len(y_list)
        centroid_y = sum(y_list) / len(x_list)

        center = Location(centroid_x, centroid_y)

        if move_to is not None:
            verify(move_to, Location)
            self.move(move_to.x() - center.x(), move_to.y() - center.y())
            center.moveto(move_to)

        return center

    def _flush_vertices(self) -> None:
        # Fold any pending translation into the cached vertices. Called by every
        # path that reads live geometry, so a run of moves collapses into a
        # single O(n) pass here instead of one pass per move.
        dx, dy = self._vertex_offset
        if dx or dy:
            for vertex in self._current_vertices:
                vertex._x += dx
                vertex._y += dy
            self._vertex_offset[0] = 0.0
            self._vertex_offset[1] = 0.0

    def vertices(self) -> list:
        # Collision loops (contains/overlaps) call this repeatedly. Moves only
        # accumulate an offset; we apply it here, once, then reuse the cached
        # list until the object moves again.
        self._flush_vertices()
        return self._current_vertices

    def clone(self) -> 'CustomPolygon':
        """
        Clone this CustomPolygon!

        :return: a CustomPolygon
        """

        poly = CustomPolygon(self._screen, self._vertices, self._color, self._border, self._fill, 0,
                             self._visible)
        poly.transform(self.transform())
        poly.moveto(self.location())
        poly.border_width(self.border_width())

        return poly

    def _rotation_center(self):
        """The scaled vertex mean is the pivot used to rebuild this polygon."""
        return Location._raw(self._location._x + self._pivot_x * self._width,
                             self._location._y + self._pivot_y * self._height)

    def _update_coords(self):
        """Rebuild the live geometry from the immutable base vertices and transform."""
        self._check()

        # _location already includes every lazy translation.
        self._vertex_offset[0] = 0.0
        self._vertex_offset[1] = 0.0

        scale_factor = (
            self._width / self._base_width if self._base_width != 0 else 0,
            self._height / self._base_height if self._base_height != 0 else 0,
        )

        centroid_x, centroid_y = self._rotation_center()

        theta = math.radians(self._angle)
        cosine = math.cos(theta)
        sine = math.sin(theta)

        rotated = self._angle % 360 != 0

        for index, vertex in enumerate(self._vertices):
            old_x = self._location.x() + (
                vertex.x() - self._base_location.x()
            ) * scale_factor[0]
            old_y = self._location.y() + (
                vertex.y() - self._base_location.y()
            ) * scale_factor[1]

            if rotated:
                relative_x = old_x - centroid_x
                relative_y = old_y - centroid_y
                new_x = relative_x * cosine - relative_y * sine + centroid_x
                new_y = relative_x * sine + relative_y * cosine + centroid_y
            else:
                new_x = old_x
                new_y = old_y

            current_vertex = self._current_vertices[index]
            current_vertex._x = new_x
            current_vertex._y = new_y

        self._invalidate_render()

    def update(self):
        self._check()
        self._update_coords()


class Rectangle(Renderable):
    """Draw a rectangle from an anchor and a signed width and height."""

    # Two constructor forms: (x, y) and (location). The dispatcher honors
    # default arguments, so each full signature also covers every shorter call
    # that omits trailing optional args (color, border, fill, rotation, visible).
    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, location: Location, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, (int, float), (int, float), (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            self._vertices = [Location(x, y), Location(x + width, y), Location(x + width, y + height),
                              Location(x, y + height)]
            self._shape = ((-10, 10), (10, 10), (10, -10), (-10, -10))
            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)

        @overload(Screen, Location, (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, location: Location, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            x = location.x()
            y = location.y()

            self._vertices = [Location(x, y), Location(x + width, y), Location(x + width, y + height),
                              Location(x, y + height)]
            self._shape = ((-10, 10), (10, 10), (10, -10), (-10, -10))
            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)


class Oval(Renderable):
    """Draw an oval inside a bounding rectangle. Use equal dimensions for a circle."""

    # Only the 20 possible automatic counts (20, 24, ..., 96) are cached.
    # Per-object vertices are built from these immutable normalized points.
    _automatic_outlines = {}

    # Two constructor forms: (x, y) and (location). The dispatcher honors
    # default arguments, so each full signature also covers every shorter call.
    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, location: Location, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, (int, float), (int, float), (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)

        @overload(Screen, Location, (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, location: Location, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            x = location.x()
            y = location.y()

            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)

    def _setup(self):
        self._custom_wedges = False
        self._shape = self._automatic_outline()
        super()._setup()

    def _automatic_outline(self):
        # Square-root growth keeps the maximum chord error roughly constant.
        # Round up per quadrant so every axis endpoint is a vertex.
        diameter = max(abs(self._width), abs(self._height))
        count = 20 if diameter <= 300 else min(96, 4 * math.ceil(5 * math.sqrt(diameter / 300)))
        if count not in self._automatic_outlines:
            self._automatic_outlines[count] = self._generate_vertices(
                _NORMALIZED_SHAPE_SIZE / 2, wedges=count
            )
        return self._automatic_outlines[count]

    def _update_coords(self):
        if not self._custom_wedges:
            self._shape = self._automatic_outline()
        super()._update_coords()

    def wedges(self, wedges: int = None) -> int:
        """Get the number of oval segments or set it to an integer of at least 20.

        Automatic counts range from 20 to 96 and follow the longer absolute
        dimension as the oval is resized. Setting a count draws a polygon
        with exactly that many edges, even above 96 or after resizing.
        """
        if wedges is not None:
            verify(wedges, int)
            if wedges < 20:
                raise InvalidArgumentError('Oval(): wedges must be at least 20.')
            self._shape = self._generate_vertices(_NORMALIZED_SHAPE_SIZE / 2, wedges=wedges)
            self._custom_wedges = True
            self._bounds_sig = None
            self._update_coords()

        return len(self._shape)

    def clone(self) -> 'Oval':
        """Copy the current outline, including the original or custom wedge count."""
        clone = super().clone()
        if self._custom_wedges:
            clone._shape = self._shape
            clone._custom_wedges = True
            clone._update_coords()
        return clone

    def slices(self) -> list:
        """
        Return a list of triangular ``CustomPolygon`` slices for the Oval.

        The returned polygons are independent objects generated from the
        current wedges; they are not kept in sync with the Oval.

        :return: a list of CustomPolygons
        """

        return self._generate_slices()

    def _generate_slices(self) -> list:
        shape = self.vertices()
        shape = tuple(shape[:]) + (shape[0],)

        slices = []
        for i in range(0, len(shape) - 1):
            vertex1 = shape[i]
            vertex2 = self.center()
            vertex3 = shape[i + 1]

            slc = CustomPolygon(self._screen, [vertex1, vertex2, vertex3], self.color())
            slices.append(slc)
        return slices

    def _render_node(self):
        return EllipseNode(
            self._render_id,
            (self.x() + self._width / 2, self.y() + self._height / 2),
            self._width / 2,
            self._height / 2,
            self._angle,
            tuple((vertex.x(), vertex.y()) for vertex in self.vertices()),
            self._custom_wedges,
            self._render_color(self._color) if self._fill else None,
            self._render_color(self._border),
            self._border_width,
            self._visible,
        )

    @staticmethod
    def _generate_vertices(radius, angle: float = 18, wedges: int = None):
        if wedges is not None:
            angles = (math.tau * i / wedges for i in range(wedges))
        else:
            angles = (math.radians(i) for i in range(0, 360, int(angle)))
        return tuple((radius * math.cos(a), radius * math.sin(a)) for a in angles)


class Triangle(Renderable):
    """Draw a triangle inside the rectangle defined by its position, width, and height."""

    # Two constructor forms: (x, y) and (location). The dispatcher honors
    # default arguments, so each full signature also covers every shorter call.
    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, location: Location, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, (int, float), (int, float), (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, x: float, y: float, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            self._shape = ((10, -10), (0, 10), (-10, -10))
            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)

        @overload(Screen, Location, (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, location: Location, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            x = location.x()
            y = location.y()

            self._shape = ((10, -10), (0, 10), (-10, -10))
            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)


class Polygon(Renderable):
    """Draw a polygon with at least three sides, scaled to the requested dimensions."""

    _num_sides: int
    _shape: tuple

    # Two constructor forms: (num_sides, x, y) and (num_sides, location). The
    # dispatcher honors default arguments, so each full signature also covers
    # every shorter call.
    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, num_sides: int, x: float, y: float, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, num_sides: int, location: Location, width: float, height: float, color: Color = ..., border: Optional[Color] = ..., fill: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, int, (int, float), (int, float), (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, num_sides: int, x: float, y: float, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            if num_sides < 3:
                raise InvalidArgumentError('Polygon(): num_sides must be at least 3.')

            self._num_sides = num_sides
            radius = _NORMALIZED_SHAPE_SIZE / 2
            shape_points = []
            for i in range(num_sides):
                shape_points.append((radius * math.sin(2 * math.pi / num_sides * i),
                                     radius * math.cos(2 * math.pi / num_sides * i)))
            self._shape = shape_points

            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)

        @overload(Screen, int, Location, (int, float), (int, float), Color, Color, bool, (int, float), bool)
        def __init__(self, screen: Screen, num_sides: int, location: Location, width: float, height: float,
                     color: Color = Color('black'),
                     border: Color = None,
                     fill: bool = True,
                     rotation: float = 0,
                     visible: bool = True):
            if num_sides < 3:
                raise InvalidArgumentError('Polygon(): num_sides must be at least 3.')

            x = location.x()
            y = location.y()

            self._num_sides = num_sides
            radius = _NORMALIZED_SHAPE_SIZE / 2
            shape_points = []
            for i in range(num_sides):
                shape_points.append((radius * math.sin(2 * math.pi / num_sides * i),
                                     radius * math.cos(2 * math.pi / num_sides * i)))
            self._shape = shape_points

            super().__init__(screen, x, y, width, height, color, border, fill, rotation, visible)

    def _polygon_vertices(self):
        # Preserve the original apothem-based sizing on every transform.
        half_angle = math.pi / self._num_sides
        true_height = _NORMALIZED_SHAPE_SIZE * half_angle / math.tan(half_angle)
        scale_x = self._width / _NORMALIZED_SHAPE_SIZE
        scale_y = self._height / true_height
        cx = self.x() + self._width / 2
        cy = self.y() + self._height / 2 + (_NORMALIZED_SHAPE_SIZE - true_height)
        vertices = [Location._raw(cx + x * scale_x, cy - y * scale_y)
                    for x, y in self._shape]
        return self._rotate(vertices, self._angle) if self._angle % 360 else vertices

    def _setup(self):
        self._vertices = self._polygon_vertices()
        self._register_render()

    def _update_coords(self):
        self._vertices = self._polygon_vertices()
        self._invalidate_render()

    def clone(self) -> 'Polygon':
        """
        Clone this Polygon!

        :return a Polygon
        """
        clone = Polygon(self._screen, self._num_sides, self.x(), self.y(), self.width(), self.height(),
                        self.color(), self.border(), self.fill(), rotation=self.rotation(),
                        visible=self.visible())
        clone.border_width(self.border_width())
        return clone


class Image(Renderable):
    """
    Drawable image supporting the basic PNG, GIF, and PPM formats.

    Displaying those formats and reading intrinsic dimensions use the Tk
    backend directly. Pillow is additionally required for other formats and
    for bitmap operations such as resizing, tinting, rotating, flipping, and
    animated-frame control.
    """

    # (x, y) INITIALIZERS

    # Two constructor forms: (x, y) and (location). The dispatcher honors default
    # arguments, so each full signature also covers every shorter call. Only the
    # screen and image path are required; x, y, width and height all default.
    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, image: str, x: float = ..., y: float = ..., width: Optional[float] = ..., height: Optional[float] = ..., color: Optional[Color] = ..., border: Color = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, image: str, location: Location, width: Optional[float] = ..., height: Optional[float] = ..., color: Optional[Color] = ..., border: Color = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, str, (int, float), (int, float), (int, float), (int, float), Color, Color, (int, float), bool)
        def __init__(self, screen: Screen, image: str, x: float = 0, y: float = 0,
                     width: float = None,
                     height: float = None,
                     color: Color = None,
                     border: Color = Color.NONE,
                     rotation: float = 0,
                     visible: bool = True):
            self._init_image(screen, image, x, y, width, height, color, border, rotation, visible)

        @overload(Screen, str, Location, (int, float), (int, float), Color, Color, (int, float), bool)
        def __init__(self, screen: Screen, image: str, location: Location,
                     width: float = None,
                     height: float = None,
                     color: Color = None,
                     border: Color = Color.NONE,
                     rotation: float = 0,
                     visible: bool = True):
            self._init_image(screen, image, location.x(), location.y(),
                             width, height, color, border, rotation, visible)

    def _init_image(self, screen, image, x, y, width, height, color, border, rotation, visible):
        verify(color, (Color, None), border, (Color, None), rotation, (float, int), visible, bool)
        self._image_name = image

        self._width, self._height = screen._call_backend('measure_image', image)

        if width is not None:
            verify(width, (float, int))
        if height is not None:
            verify(height, (float, int))

        if width is not None and height is None:
            if self._width:
                height = self._height * width / self._width
        elif height is not None and width is None:
            if self._height:
                width = self._width * height / self._height

        if width is not None:
            self._width = width
        if height is not None:
            self._height = height

        self._frame = -1
        self._frames = -1

        self._mask = 123

        # Resample quality for resize/rotate. True (default) keeps the smooth
        # LANCZOS/BILINEAR filters; False uses NEAREST, which is ~13x cheaper on
        # rotation and ideal for pixel-art sprites in a game loop.
        self._smooth = True

        # Flips are retained as source-image state so they survive later image
        # rebuilds caused by resizing, tinting, borders, rotation, or GIF frames.
        self._flip_x = False
        self._flip_y = False

        super().__init__(screen, x, y, self._width, self._height, color=Color.NONE, border=border,
                         rotation=rotation, visible=visible)

        if color is not None:
            self.color(color)

        if border is not None and border != Color.NONE:
            self.border(border)

    # noinspection PyProtectedMember
    def _setup(self):
        self._vertices = self.vertices()
        self._register_render()

    def _render_node(self):
        return ImageNode(
            self._render_id,
            self._image_name,
            (self.x(), self.y()),
            self._width,
            self._height,
            self._angle,
            None if self._color == Color.NONE else self._color.rgb(),
            self._mask,
            None if self._border == Color.NONE else self._border.rgb(),
            self._smooth,
            self._flip_x,
            self._flip_y,
            self._frame,
            self._visible,
        )

    # def moveto(self, *args, **kwargs) -> None:
    #     """
    #     Move to a new location takes a Location, tuple, or two numbers (x, y)
    #     :return: None
    #     """
    #
    #     self._location.moveto(*args, **kwargs)
    #
    #     # self._update_coords()
    #     self.update()

    def width(self, width: float = None) -> float:
        """
        Get or set the image width in pixels.

        Reading the current width does not require Pillow. Setting it rebuilds
        the bitmap and may require Pillow; the Tk backend requires Pillow when
        the displayed size actually changes.

        :param width: the width to set to, if any
        :return: the width of the image
        """

        if width is not None:
            verify(width, (float, int))

            if self._width == width:
                return width

            self._width = width
            self.update(True)

        return self._width

    def height(self, height: float = None) -> float:
        """
        Get or set the height of the image

        :param height: the height to set to, if any
        :return: the height
        """

        if height is not None:
            verify(height, (float, int))

            if self._height == height:
                return height

            self._height = height
            self.update(True)

        return self._height

    def color(self, color: Color = None, alpha: int = 123) -> Color:
        """
        Retrieves or applies a color-mask to the image

        :param color: the color to mask to, if any
        :param alpha: Tint intensity from 0 (original colors) to 255 (full tint), defaults to 123
        :return: the mask-color of the object
        """

        if color is not None:
            verify(color, Color, alpha, int)
            if alpha < 0 or alpha > 255:
                raise InvalidArgumentError(
                    'Image#color(): alpha must be between 0 and 255.'
                )

            if self._color == color and self._mask == alpha:
                return self._color

            self._color = color
            self._mask = alpha
            self.update(True)

        return self._color

    def smooth(self, smooth: bool = None) -> bool:
        """
        Get or set the resampling quality used when resizing/rotating the image.

        True (default) uses smooth filters (LANCZOS/BILINEAR); False uses NEAREST,
        which is dramatically faster (~13x on rotation) and crisp for pixel-art
        sprites - ideal in a game loop.

        :param smooth: True for smooth, False for fast/nearest, if setting
        :return: whether smooth resampling is enabled
        """

        if smooth is not None:
            verify(smooth, bool)
            self._smooth = smooth
            self.update(True)

        return self._smooth

    def rotation(self, angle: float = None) -> float:
        """
        Get or set the rotation of the image.

        :param angle: the angle to set the rotation to in degrees, if any
        :return: the angle of the image's rotation in degrees
        """

        if angle is not None:
            verify(angle, (float, int))

            if self._angle == angle:
                return angle % 360

            self._angle = angle
            self.update(True)

        return self._angle % 360

    # noinspection PyMethodOverriding
    def rotate(self, angle_diff: float) -> None:
        """
        Rotate the angle of the image by a difference, in degrees

        :param angle_diff: the angle difference to rotate by
        :return: None
        """

        if angle_diff != 0:
            verify(angle_diff, (float, int))
            self._angle += angle_diff
            self.update(True)

    def transform(self, transform: tuple = None) -> tuple:
        """
        Get or set the transform of the Image.
        Transforms represent the width, height, and rotation of the Image.

        You can retrieve a Transform from an Image with this method and set the transform the same way.

        :param transform: the transform to set to, if any.
        :return: the transform
        """

        if transform is not None:
            verify(transform, tuple)
            if not len(transform) == 3:
                raise InvalidArgumentError(
                    'Image#transform(): expected (width, height, rotation).'
                )
            verify(transform[0], (float, int), transform[1], (float, int), transform[2], (float, int))

            update_width = transform[0] != self._width
            update_height = transform[1] != self._height
            update_rotation = transform[2] % 360 != self._angle % 360

            if not update_width and not update_height and not update_rotation:
                return self._width, self._height, self._angle % 360

            self._width = transform[0]
            self._height = transform[1]
            self._angle = transform[2]

            self.update(True)

        return self._width, self._height, self._angle % 360



    @_overload
    def center(self, x: float, y: float) -> Location: ...

    @_overload
    def center(self, location: Location) -> Location: ...

    @_overload
    def center(self, *, move_to: Location = ..., x: float = ..., y: float = ...) -> Location: ...

    def center(self, *args, **kwargs) -> Location:
        """
        Returns the location of the center

        :param move_to: if defined, Move the center to a new Location (Easily center objects!)
        :param x: if defined, move the center x-coordinate to the specified value
        :param y: if defined, move the center y-coordinate to the specified value
        :return: Location object representing center of Image
        """

        verify_keywords(kwargs, ('move_to', 'x', 'y'), 'Image#center()')

        if len(args) == 0 and len(kwargs) == 0:
            return self._center()

        location = Location(self._center())
        if len(args) != 0:
            if len(args) == 1 and (type(args[0]) is Location or type(args[0]) is tuple):
                location.moveto(args[0])
            elif type(args[0]) == float or type(args[0]) is int:
                if len(args) != 2:
                    raise InvalidArgumentError('Image#center(): expected both x and y.')
                elif type(args[1]) is not float and type(args[1]) is not int:
                    raise InvalidArgumentError(
                        'Image#center(): expected a tuple/Location or two numbers (x, y).'
                    )

                location.moveto(args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Image#center(): expected a tuple/Location or two numbers (x, y).'
                )

        if len(kwargs) != 0:
            if 'move_to' in kwargs:
                if type(kwargs['move_to']) is Location or type(kwargs['move_to']) is tuple:
                    location.moveto(kwargs['move_to'])
                else:
                    raise InvalidArgumentError(
                        'Image#center(): expected a tuple/Location or two numbers (x, y).'
                    )

            if 'x' in kwargs:
                if type(kwargs['x']) is float or type(kwargs['x']) is int:
                    location.x(kwargs['x'])
                else:
                    raise InvalidArgumentError(
                        'Image#center(): expected a tuple/Location or two numbers (x, y).'
                    )
            if 'y' in kwargs:
                if type(kwargs['y']) is float or type(kwargs['y']) is int:
                    location.y(kwargs['y'])
                else:
                    raise InvalidArgumentError(
                        'Image#center(): expected a tuple/Location or two numbers (x, y).'
                    )

        return self._center(location)

    def _center(self, moveto: Location = None) -> Location:
        if moveto is not None:
            verify(moveto, Location)
            self.moveto(moveto.x() - self.width() / 2, moveto.y() - self.height() / 2)

        return Location(self.x() + self.width() / 2, self.y() + self.height() / 2)

    # noinspection PyMethodOverriding
    def border(self, color: Color = None) -> Color:
        """
        Add or get the border of the image

        :param color: the color to set the border too, set to Color.NONE to remove border
        :return: The Color of the border
        """

        if color is not None:
            verify(color, Color)
            self._border = color
            self.update(True)

        return self._border

    def fill(self, fill: bool = None) -> bool:
        """
        Unsupported: This doesn't make sense for images.
        """

        raise UnsupportedError('Image#fill(): fill is unsupported for images.')

    def vertices(self) -> list:
        """
        Return the four transformed image corners. Before rotation they
        follow the anchor, the width offset, both offsets, and the height
        offset. Negative dimensions reflect the corresponding axis.

        :return: a list of Locations representing the vertices
        """

        # Note: the first vertex is a clone of the location, not self.location()
        # itself - _setup() caches vertices() into self._vertices, and
        # _translate() shifts every cached vertex in place. Aliasing the live
        # location here would let a move shift it twice (once via _location.move,
        # once via the vertex loop), doubling the displacement. The remaining
        # vertices are built from known numbers, so we use the _raw fast path.
        x = self.x()
        y = self.y()
        w = self.width()
        h = self.height()
        vertices = [self.location().clone(), Location._raw(x + w, y),
                    Location._raw(x + w, y + h),
                    Location._raw(x, y + h)]

        if self._angle != 0:

            # First get some values that we're going to use later
            theta = math.radians(self._angle)
            cosine = math.cos(theta)
            sine = math.sin(theta)

            center_x = x + w / 2
            center_y = y + h / 2

            new_vertices = []
            for vertex in vertices:
                # We have to create these separately because they're ironically used in each other's calculations xD
                old_x = vertex.x() - center_x
                old_y = vertex.y() - center_y

                new_x = (old_x * cosine - old_y * sine) + center_x
                new_y = (old_x * sine + old_y * cosine) + center_y
                new_vertices.append(Location._raw(new_x, new_y))

            vertices = new_vertices

        return vertices

    def flip(self, axis: str = 'y') -> None:
        """
        Flip the image across an axis.

        Flipping across the x-axis reverses the image vertically; flipping
        across the y-axis reverses it horizontally. Calling this method again
        with the same axis restores the original orientation.

        Requires PIL/Pillow.

        :param axis: the axis to flip across, either ``'x'`` or ``'y'``
        :return: None
        """

        verify(axis, str)
        axis = axis.lower()
        if axis == 'x':
            self._flip_x = not self._flip_x
        elif axis == 'y':
            self._flip_y = not self._flip_y
        else:
            raise InvalidArgumentError("Image#flip(): axis must be 'x' or 'y'.")

        self.update(True)

    def load(self) -> None:
        """
        Load animated GIF (reads frames)

        :return: None
        """

        self._frames = self._screen._call_backend('image_frames', self._image_name)
        self._frame = 0
        self._invalidate_render()

    def next(self) -> None:
        """
        Advance to the next frame of a successfully loaded animated image.

        Call :meth:`load` first. Raises ``PydrawError`` when no positive frame
        count has been loaded.

        :return: None
        """
        if self._frames <= 0:
            raise PydrawError(
                'Image#next(): load an animated image before advancing frames.'
            )

        self._frame += 1

        if self._frame >= self._frames:
            self._frame = 0

        self.update(True)

    def frame(self, frame: int = None) -> int:
        """Read the current frame or select one after calling :meth:`load`.

        :param frame: an integer from zero through the loaded frame count minus one
        :return: the current frame index, or -1 before loading
        :raises PydrawError: if a frame is selected before loading
        :raises InvalidArgumentError: if the index is invalid
        """

        if frame is not None:
            if self._frames <= 0:
                raise PydrawError('Image.frame(): call load() before selecting a frame.')
            if type(frame) is not int or not 0 <= frame < self._frames:
                raise InvalidArgumentError(
                    f'Image.frame(): expected an integer from 0 to {self._frames - 1}, received {frame!r}.'
                )
            self._frame = frame
            self.update(True)

        return self._frame

    def frames(self) -> int:
        """
        Return the loaded frame count.

        Before :meth:`load`, this returns ``-1``. After a successful load it
        is a positive frame count; errors raised while loading are propagated.

        :return: ``-1`` before loading, otherwise the positive frame count
        """

        return self._frames

    def clone(self) -> 'Image':
        """Copy the image's appearance and current frame. The copies advance independently."""
        clone = type(self)(self._screen, self._image_name, self.x(), self.y(), self.width(), self.height(),
                           self.color(), self.border(), rotation=self.rotation(), visible=self.visible())
        clone._border_width = self._border_width
        clone._mask = self._mask
        clone._smooth = self._smooth
        clone._flip_x = self._flip_x
        clone._flip_y = self._flip_y
        clone._frames = self._frames
        clone._frame = self._frame
        return clone

    def _update_coords(self):
        """
        Usually used to update x/y or vertices, but in this case we just update our width and height
        """
        self._check()
        self._vertices = self.vertices()
        self._invalidate_render()


    # noinspection PyProtectedMember
    def update(self, updated: bool = False):
        self._check()
        self._vertices = self.vertices()
        self._invalidate_render()


class Text(CustomRenderable):
    """Draw text at a position. Use a newline character to start another line."""

    _aligns = ('left', 'center', 'right')

    # Four constructor forms ((x, y)/(location), each with optional Color) defer to _init_text.
    # noinspection PyProtectedMember
    if TYPE_CHECKING:
        @_overload
        def __init__(self, screen: Screen, text: str, x: float, y: float, color: Color = ..., font: str = ..., size: int = ..., align: str = ..., bold: bool = ..., italic: bool = ..., underline: bool = ..., strikethrough: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        @_overload
        def __init__(self, screen: Screen, text: str, location: Location, color: Color = ..., font: str = ..., size: int = ..., align: str = ..., bold: bool = ..., italic: bool = ..., underline: bool = ..., strikethrough: bool = ..., rotation: float = ..., visible: bool = ...) -> None: ...

        def __init__(self, *args, **kwargs) -> None: ...

    else:
        @overload(Screen, str, (int, float), (int, float))
        def __init__(self, screen: Screen, text: str, x: float, y: float, color: Color = Color('black'),  # noqa
                     font: str = 'Arial', size: int = 16, align: str = 'left', bold: bool = False, italic: bool = False,
                     underline: bool = False, strikethrough: bool = False, rotation: float = 0, visible: bool = True):
            self._init_text(screen, text, x, y, color, font, size, align,
                            bold, italic, underline, strikethrough, rotation, visible)

        @overload(Screen, str, (int, float), (int, float), Color)
        def __init__(self, screen: Screen, text: str, x: float, y: float, color: Color = Color('black'),  # noqa
                     font: str = 'Arial', size: int = 16, align: str = 'left', bold: bool = False, italic: bool = False,
                     underline: bool = False, strikethrough: bool = False, rotation: float = 0, visible: bool = True):
            self._init_text(screen, text, x, y, color, font, size, align,
                            bold, italic, underline, strikethrough, rotation, visible)

        @overload(Screen, str, Location)
        def __init__(self, screen: Screen, text: str, location: Location, color: Color = Color('black'),  # noqa
                     font: str = 'Arial', size: int = 16, align: str = 'left', bold: bool = False, italic: bool = False,
                     underline: bool = False, strikethrough: bool = False, rotation: float = 0, visible: bool = True):
            self._init_text(screen, text, location.x(), location.y(), color, font, size, align,
                            bold, italic, underline, strikethrough, rotation, visible)

        @overload(Screen, str, Location, Color)
        def __init__(self, screen: Screen, text: str, location: Location, color: Color = Color('black'),  # noqa
                     font: str = 'Arial', size: int = 16, align: str = 'left', bold: bool = False, italic: bool = False,
                     underline: bool = False, strikethrough: bool = False, rotation: float = 0, visible: bool = True):
            self._init_text(screen, text, location.x(), location.y(), color, font, size, align,
                            bold, italic, underline, strikethrough, rotation, visible)

    # noinspection PyProtectedMember
    def _init_text(self, screen, text, x, y, color, font, size, align,
                   bold, italic, underline, strikethrough, rotation, visible):
        self._screen = screen
        self._location = Location(x, y)

        self._text = text if text is not None else ''
        self._color = color
        self._font = font
        self._size = size
        self._align = align
        self._bold = bold
        self._italic = italic
        self._underline = underline
        self._strikethrough = strikethrough
        self._angle = rotation
        self._visible = visible
        self._pen = None

        verify(screen, Screen, text, str, x, (float, int), y, (float, int), color, Color, font, str, size, int,
               align, str, bold, bool, italic, bool, underline, bool, strikethrough, bool, rotation, (float, int),
               visible, bool)

        Color._require_solid(color, 'Text()')
        if align.lower() not in self._aligns:
            raise InvalidArgumentError(
                f"Text(): expected align 'left', 'center', or 'right'; received {align!r}."
            )
        self._align = align.lower()
        true_width, true_height = self._calculate_transform()
        self._width = true_width
        self._height = true_height * (self._text.count('\n') + 1)
        self._screen._add(self)
        self._register_render()

    def _place(self) -> tuple:
        # Canvas anchor (x, y); the width offset keeps rotation pivoting about the center.
        hypotenuse = self._width / 2
        radians = math.radians(self._angle)
        dx = math.cos(radians) * hypotenuse
        dy = math.sin(radians) * hypotenuse

        return self.x() + self._width / 2 - 1 - dx, self.y() - dy

    def _render_node(self):
        return TextNode(
            self._render_id,
            self._place(),
            self._text,
            self._color.rgb(),
            self._font,
            self._size,
            self._align,
            self._bold,
            self._italic,
            self._underline,
            self._strikethrough,
            self._angle,
            self._visible,
        )

    def text(self, text: str = None) -> str:
        """
        Get or set the text. Use '\\n' to separate lines.

        :param text: text to set to (str), if any
        :return: the text
        """

        if text is not None:
            verify(text, str)
            if self._text == text:
                return self._text
            self._text = text
            self._update_coords()

        return self._text

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs) -> None:
        """
        Can take either a tuple, Location, or two numbers (dx, dy)

        :return: None
        """

        before_x = self._location._x
        before_y = self._location._y
        self._location.move(*args, **kwargs)
        self._translate(self._location._x - before_x, self._location._y - before_y)

    @_overload
    def moveto(self, x: float, y: float) -> None: ...

    @_overload
    def moveto(self, location: Location) -> None: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> None: ...

    def moveto(self, *args, **kwargs) -> None:
        """
        Move to a new location takes a Location, tuple, or two numbers (x, y)

        :return: None
        """

        before_x = self._location._x
        before_y = self._location._y
        self._location.moveto(*args, **kwargs)
        self._translate(self._location._x - before_x, self._location._y - before_y)

    def _translate(self, dx: float, dy: float) -> None:
        """
        Shift the text by (dx, dy) while retaining its geometry.
        """

        if dx == 0 and dy == 0:
            return

        self._invalidate_render()
        self._sync_pen()

    # noinspection PyMethodOverriding
    def width(self) -> float:
        """
        Return the text width (read-only directly).

        The value is derived from the current text, font, size, and font
        styles, so it can change when those properties are modified.

        :return the width of the text
        """

        return self._width

    # noinspection PyMethodOverriding
    def height(self) -> float:
        """
        Return the text height (read-only directly).

        The value is derived from the current text, font, size, and font
        styles, so it can change when those properties are modified.

        :return: the height of the text.
        """

        return self._height

    def color(self, color: Color = None) -> Color:
        """
        Get or set the color of the text

        :param color: the color to set to, if any
        :return: the color of the text
        """

        if color is not None:
            Color._require_solid(color, 'Text.color()')

            if self._color == color:
                return self._color

            self._color = color
            self._invalidate_render()

        return self._color

    def font(self, font: str = None) -> str:
        """
        Get or set the font of the text

        :param font: the font to set to, if any
        :return: the font of the text
        """

        if font is not None:
            verify(font, str)
            self._font = font
            self._update_font()
            # self.update()

        return self._font

    def size(self, size: int = None) -> int:
        """
        Get or set the size of the text

        :param size: the size to set to, if any
        :return: the size of the text
        """

        if size is not None:
            verify(size, int)
            self._size = size
            self._update_font()
            # self.update()

        return self._size

    def align(self, align: str = None) -> str:
        """
        Get or set the alignment of the text, if a new value is passed it must be 'left', 'center', or 'right'.

        :param align: the alignment to set to, if any
        :return: the alignment of the text
        """

        if align is not None:
            verify(align, str)
            if align.lower() not in self._aligns:
                raise InvalidArgumentError(
                    f"Text#align(): expected 'left', 'center', or 'right'; received '{align}'."
                )

            self._align = align.lower()
            self._invalidate_render()

        return self._align

    def bold(self, bold: bool = None) -> bool:
        """
        Get or set the bold status of the text

        :param bold: the bold status to set to, if any
        :return: the bold status of the text
        """

        if bold is not None:
            verify(bold, bool)
            self._bold = bold
            self._update_font()
            # self.update()

        return self._bold

    def italic(self, italic: bool = None) -> bool:
        """
        Get or set the italic status of the text

        :param italic: the italic status to set to, if any
        :return: the italic status of the text
        """

        if italic is not None:
            verify(italic, bool)
            self._italic = italic
            self._update_font()
            # self.update()

        return self._italic

    def underline(self, underline: bool = None) -> bool:
        """
        Get or set the underline status of the text

        :param underline: the underline status to set to, if any
        :return: the underline status of the text
        """

        if underline is not None:
            verify(underline, bool)
            self._underline = underline
            self._update_font()
            # self.update()

        return self._underline

    def strikethrough(self, strikethrough: bool = None) -> bool:
        """
        Get or set the strikethrough status of the text

        :param strikethrough: the strikethrough status to set to, if any
        :return: the strikethrough status of the text
        """

        if strikethrough is not None:
            verify(strikethrough, bool)
            self._strikethrough = strikethrough
            self._update_font()
            # self.update()

        return self._strikethrough

    def rotation(self, rotation: float = None) -> float:
        """
        Get or set the rotation of the text

        :param rotation: the angle to set in degrees, if any
        :return: the rotation of the text
        """

        if rotation is not None:
            verify(rotation, (float, int))
            self._angle = rotation
            self._invalidate_render()

        return self._angle % 360

    def rotate(self, angle_diff: float = 0) -> None:
        """
        Rotate the angle of the text by a difference, in degrees

        :param angle_diff: the angle difference to rotate by
        :return: None
        """

        verify(angle_diff, (float, int))
        self.rotation(self._angle + angle_diff)

    def lookat(self, obj):
        if isinstance(obj, Object):
            obj = obj.location()
        elif type(obj) is not Location and type(obj) is not tuple:
            raise InvalidArgumentError(
                f'Text#lookat(): expected a Renderable or Location; received {type(obj)} ({obj!r}).'
            )

        location = Location(obj[0], obj[1])

        theta = math.atan2(location.y() - self.center().y(), location.x() - self.center().x()) - math.radians(self.rotation())
        theta = math.degrees(theta) + 90

        self.rotate(theta)

    @_overload
    def center(self, x: float, y: float) -> Location: ...

    @_overload
    def center(self, location: Location) -> Location: ...

    @_overload
    def center(self, *, move_to: Location = ..., x: float = ..., y: float = ...) -> Location: ...

    def center(self, *args, **kwargs) -> Location:
        """
        Returns the location of the center

        :param move_to: if defined, Move the center to a new Location (Easily center objects!)
        :param x: if defined, move the center x-coordinate to the specified value
        :param y: if defined, move the center y-coordinate to the specified value
        :return: Location object representing center of Renderable
        """

        verify_keywords(kwargs, ('move_to', 'x', 'y'), 'Text#center()')

        if len(args) == 0 and len(kwargs) == 0:
            return self._center()

        location = Location(self._center())
        if len(args) != 0:
            if len(args) == 1 and (type(args[0]) is Location or type(args[0]) is tuple):
                location.moveto(args[0])
            elif type(args[0]) == float or type(args[0]) is int:
                if len(args) != 2:
                    raise InvalidArgumentError('Text#center(): expected both x and y.')
                elif type(args[1]) is not float and type(args[1]) is not int:
                    raise InvalidArgumentError(
                        'Text#center(): expected a tuple/Location or two numbers (x, y).'
                    )

                location.moveto(args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Text#center(): expected a tuple/Location or two numbers (x, y).'
                )

        if len(kwargs) != 0:
            if 'move_to' in kwargs:
                if type(kwargs['move_to']) is Location or type(kwargs['move_to']) is tuple:
                    location.moveto(kwargs['move_to'])
                else:
                    raise InvalidArgumentError(
                        'Text#center(): expected a tuple/Location or two numbers (x, y).'
                    )

            if 'x' in kwargs:
                if type(kwargs['x']) is float or type(kwargs['x']) is int:
                    location.x(kwargs['x'])
                else:
                    raise InvalidArgumentError(
                        'Text#center(): expected a tuple/Location or two numbers (x, y).'
                    )
            if 'y' in kwargs:
                if type(kwargs['y']) is float or type(kwargs['y']) is int:
                    location.y(kwargs['y'])
                else:
                    raise InvalidArgumentError(
                        'Text#center(): expected a tuple/Location or two numbers (x, y).'
                    )

        return self._center(location)

    def _center(self, move_to: Location = None):
        if move_to is not None:
            verify(move_to, Location)
            self.moveto(move_to.x() - self.width() / 2, move_to.y() - self.height() / 2)

        return Location(self.x() + self.width() / 2, self.y() + self.height() / 2)

    def vertices(self) -> list:
        """
        Return the four transformed corners of the Text's bounding rectangle.

        At zero rotation the order is top-left, top-right, bottom-right,
        bottom-left. Rotation preserves those corner identities and their
        clockwise order; the first point is not necessarily top-leftmost on
        the screen.

        :return: a list of Locations
        """

        vertices = [Location(self.x(), self.y()), Location(self.x() + self.width(), self.y()),
                    Location(self.x() + self.width(), self.y() + self.height()),
                    Location(self.x(), self.y() + self.height())]
        if self._angle != 0:
            # First get some values that we're going to use later
            theta = math.radians(self._angle)
            cosine = math.cos(theta)
            sine = math.sin(theta)

            centroid_x = self.center().x()
            centroid_y = self.center().y()

            new_vertices = []
            for vertex in vertices:
                # We have to create these separately because they're ironically used in each other's calculations xD
                old_x = vertex.x() - centroid_x
                old_y = vertex.y() - centroid_y

                new_x = (old_x * cosine - old_y * sine) + centroid_x
                new_y = (old_x * sine + old_y * cosine) + centroid_y
                new_vertices.append(Location(new_x, new_y))
            vertices = new_vertices

        return vertices

    def visible(self, visible: bool = None) -> bool:
        """
        Get or set the visibility of the text

        :param visible: the visibility to set to, if any
        :return: the visibility of the text
        """

        if visible is not None:
            verify(visible, bool)
            self._visible = visible
            self._invalidate_render()

        return self._visible

    def transform(self, transform: tuple = None) -> tuple:
        """
        Retrieve the transform of the text

        :param transform: Unsupported.
        :return: a tuple with representing: (width, height, angle)
        """

        if transform is not None:
            raise UnsupportedError('Text#transform(): setting transforms is unsupported.')

        return self.width(), self.height(), self.rotation()

    def clone(self):
        """
        Clone this text!

        :return: A cloned text object!
        """

        return Text(self._screen, self._text, self.x(), self.y(), color=self._color, font=self._font, size=self._size,
                    align=self._align, bold=self._bold, italic=self._italic,
                    underline=self._underline, strikethrough=self._strikethrough,
                    rotation=self._angle, visible=self._visible)

    def _update_font(self):
        self._update_coords()

    def _update_coords(self):
        # For Text this just refreshes width/height (position is handled elsewhere).
        self._check()

        true_width, true_height = self._calculate_transform()
        self._width = true_width
        self._height = true_height * (self._text.count('\n') + 1)
        self._invalidate_render()

    # noinspection PyProtectedMember
    def update(self) -> None:
        self._check()
        self._update_coords()

    def _calculate_transform(self):
        return self._screen._call_backend(
            'measure_text',
            self._text,
            self._font,
            self._size,
            self._bold,
            self._italic,
        )

# == NON RENDERABLES == #


class Line(Object):
    """A straight segment between two points on a Screen.

    Supply four coordinates, as in ``Line(screen, 0, 0, 100, 50)``, or two
    points, as in ``Line(screen, (0, 0), (100, 50))``. Each point can be a
    tuple or a :class:`~pydraw.location.Location`.
    """

    _PEN_SUPPORTED = False

    def __init__(self, screen: Screen, *args, color: Color = Color('black'), thickness: int = 1, dashes=None,
                 visible: bool = True):
        if len(args) >= 4 and all(type(arg) is float or type(arg) is int for arg in args[0:4]):
            self._pos1 = Location(args[0], args[1])
            self._pos2 = Location(args[2], args[3])
            excess = args[4:]
        elif len(args) >= 2 and all(type(arg) is tuple or type(arg) is Location for arg in args[0:2]):
            self._pos1 = Location(args[0])
            self._pos2 = Location(args[1])
            excess = args[2:]
        else:
            raise InvalidArgumentError(
                'Line(): expected two tuples/Locations or four numbers (x1, y1, x2, y2).'
            )

        if len(excess) > 4:
            raise InvalidArgumentError('Line(): too many positional arguments.')
        if len(excess) > 0:
            count = 0
            for arg in excess:
                if count == 0:
                    verify(arg, Color)
                    color = arg
                elif count == 1:
                    verify(arg, int)
                    thickness = arg
                elif count == 2:
                    dashes = arg
                elif count == 3:
                    verify(arg, bool)
                    visible = arg
                count += 1

        self._color = color
        self._thickness = thickness
        self._dashes = dashes
        self._visible = visible

        Color._require_solid(color, 'Line()')
        verify(thickness, int, visible, bool)
        if dashes is not None:
            self._validate_dashes(dashes, 'Line()')

        # Register only after both endpoints and all style arguments validate.
        super().__init__(screen)
        self._update_angle()
        self._render_id = self._screen._register_render_source(self._render_node)
        self._ref = self._render_id

    def _render_node(self):
        dash = self._dashes
        if dash is not None and type(dash) is not tuple:
            dash = (dash, dash)
        return PolylineNode(
            self._render_id,
            (
                (self._pos1.x(), self._pos1.y()),
                (self._pos2.x(), self._pos2.y()),
            ),
            self._color.rgb(),
            self._thickness,
            dash,
            self._visible,
            'butt',
            False,
        )

    def _invalidate_render(self):
        self._invalidate_compounds()
        self._screen._invalidate_render(self._render_id)

    def _restore_render(self):
        self._screen._register_render_source(self._render_node, self._render_id)

    def x(self, x: float = None) -> NoReturn:
        """A line has two endpoints. Reading or setting its x coordinate raises ``UnsupportedError``.

        Read ``line.pos1().x()``, ``line.pos2().x()``, or ``line.center().x()``.
        Set an endpoint with ``line.moveto(x1=50)`` or ``line.moveto(x2=50)``.
        """
        raise UnsupportedError(
            'Line#x(): use pos1().x(), pos2().x(), or center().x(). '
            'Set an endpoint with moveto(x1=...) or moveto(x2=...).'
        )

    def y(self, y: float = None) -> NoReturn:
        """A line has two endpoints. Reading or setting its y coordinate raises ``UnsupportedError``.

        Read ``line.pos1().y()``, ``line.pos2().y()``, or ``line.center().y()``.
        Set an endpoint with ``line.moveto(y1=50)`` or ``line.moveto(y2=50)``.
        """
        raise UnsupportedError(
            'Line#y(): use pos1().y(), pos2().y(), or center().y(). '
            'Set an endpoint with moveto(y1=...) or moveto(y2=...).'
        )

    @_overload
    def pos1(self) -> Location: ...

    @_overload
    def pos1(self, __location: Union[Location, Tuple[float, float]]) -> Location: ...

    @_overload
    def pos1(self, __x: float, __y: float) -> Location: ...

    def pos1(self, *args) -> Location:
        """
        Get or set the position of the first endpoint.

        :param args: Either a location or two numbers (x, y) may be passed here.
        :return: the position of the first endpoint.
        """

        if len(args) != 0:
            if len(args) == 1 and (type(args[0]) is Location or type(args[0]) is tuple):
                self._pos1 = Location(args[0])
            elif len(args) == 2 and all(type(arg) is float or type(arg) is int for arg in args):
                self._pos1 = Location(args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Line#pos1(): expected a Location, (x, y) tuple, or two numbers.'
                )

            self._update_angle()
            self._invalidate_render()
        return self._pos1

    @_overload
    def pos2(self) -> Location: ...

    @_overload
    def pos2(self, __location: Union[Location, Tuple[float, float]]) -> Location: ...

    @_overload
    def pos2(self, __x: float, __y: float) -> Location: ...

    def pos2(self, *args) -> Location:
        """
        Get or set the position of the second endpoint.

        :param args: Either a location or two numbers (x, y) may be passed here.
        :return: the position of the second endpoint.
        """

        if len(args) != 0:
            if len(args) == 1 and (type(args[0]) is Location or type(args[0]) is tuple):
                self._pos2 = Location(args[0])
            elif len(args) == 2 and all(type(arg) is float or type(arg) is int for arg in args):
                self._pos2 = Location(args[0], args[1])
            else:
                raise InvalidArgumentError(
                    'Line#pos2(): expected a Location, (x, y) tuple, or two numbers.'
                )

            self._update_angle()
            self._invalidate_render()
        return self._pos2

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs) -> None:
        """
        Move one or both endpoints by a delta.

        Can take either a tuple, Location, or two numbers (dx, dy)

        :param dx: the distance x to move
        :param dy: the distance y to move
        :param point: endpoint to affect: ``1`` moves ``pos1``, ``2`` moves
            ``pos2``, and ``0`` (the default) moves both endpoints.
        :return: None
        """

        if not args:
            diff = (0, 0)
        elif len(args) == 1 and type(args[0]) in (tuple, Location):
            diff = Location(args[0])
        elif len(args) == 2 and all(type(arg) in (int, float) for arg in args):
            diff = args
        else:
            raise InvalidArgumentError(
                'Line#move(): expected a tuple/Location or two numbers (dx, dy).'
            )

        verify_keywords(kwargs, ('dx', 'dy', 'point'), 'Line#move()', case_sensitive=False)
        point = 0
        for (name, value) in kwargs.items():
            if type(value) is not int and type(value) is not float:
                raise InvalidArgumentError(
                    'Line#move(): expected a tuple/Location or two numbers (dx, dy).'
                )

            name = name.lower()
            if name == 'dx':
                diff = (value, diff[1])
            elif name == 'dy':
                diff = (diff[0], value)
            elif name == 'point':
                point = value

        verify(point, int)
        if point == 1:
            self._pos1.move(diff[0], diff[1])
        elif point == 2:
            self._pos2.move(diff[0], diff[1])
        elif point == 0:
            self._pos1.move(diff[0], diff[1])
            self._pos2.move(diff[0], diff[1])
        else:
            raise InvalidArgumentError('Line#move(): point must be 0, 1, or 2.')

        if point != 0:
            self._update_angle()

        self._invalidate_render()

    @_overload
    def moveto(self, __pos1: Union[Location, Tuple[float, float]],
               __pos2: Union[Location, Tuple[float, float]]) -> None: ...

    @_overload
    def moveto(self, __x1: float, __y1: float, __x2: float, __y2: float) -> None: ...

    @_overload
    def moveto(self, *, pos1: Union[Location, Tuple[float, float]] = ...,
               pos2: Union[Location, Tuple[float, float]] = ...,
               x1: float = ..., y1: float = ..., x2: float = ..., y2: float = ...) -> None: ...

    def moveto(self, *args, **kwargs) -> None:
        """Set endpoints using two points, four coordinates, or named components."""
        verify_keywords(kwargs, ('pos1', 'pos2', 'x1', 'y1', 'x2', 'y2'),
                        'Line#moveto()', case_sensitive=False)
        # Validate the entire change before modifying either endpoint.
        if len(args) == 2 and all(type(arg) in (tuple, Location) for arg in args):
            first, second = Location(args[0]), Location(args[1])
        elif len(args) == 4 and all(type(arg) in (int, float) for arg in args):
            first, second = Location(*args[:2]), Location(*args[2:])
        elif not args and kwargs:
            first, second = self._pos1.clone(), self._pos2.clone()
        else:
            raise InvalidArgumentError('Line#moveto(): expected two points or four coordinates.')

        for key, value in kwargs.items():
            key = key.lower()
            if key == 'pos1':
                first = Location(value)
            elif key == 'pos2':
                second = Location(value)
            elif type(value) not in (int, float):
                raise InvalidArgumentError(f'Line#moveto(): {key} must be a number.')
            elif key == 'x1':
                first.x(value)
            elif key == 'y1':
                first.y(value)
            elif key == 'x2':
                second.x(value)
            elif key == 'y2':
                second.y(value)

        self._pos1.moveto(first)
        self._pos2.moveto(second)
        self._update_angle()
        self._invalidate_render()

    @_overload
    def lookat(self, location: Union[Location, Tuple[float, float]], point: int = ...) -> None: ...

    @_overload
    def lookat(self, x: float, y: float, point: int = ...) -> None: ...

    def lookat(self, *args, **kwargs) -> None:
        """
        Rotate the line toward a target while preserving its length.

        ``point=2`` (the default) keeps ``pos1`` as the pivot and aims
        ``pos2`` at the target. ``point=1`` keeps ``pos2`` as the pivot and
        aims ``pos1`` at the target.

        :return: None
        """

        verify_keywords(kwargs, ('point',), 'Line#lookat()', case_sensitive=False)
        point = 2

        if len(args) >= 1 and (type(args[0]) is tuple or type(args[0]) is Location):
            location = Location(args[0])

            if len(args) > 1 and type(args[1]) is int:
                point = args[1]
        elif len(args) >= 2 and all(type(arg) is float or type(arg) is int for arg in args[:2]):
            location = Location(args[0], args[1])

            if len(args) > 2 and type(args[2]) is int:
                point = args[2]
        else:
            raise InvalidArgumentError(
                'Line#lookat(): expected a tuple/Location or two numbers (x, y).'
            )

        for name, value in kwargs.items():
            if type(value) is not int:
                raise InvalidArgumentError('Line#lookat(): point must be an int.')

            if name.lower() == 'point':
                point = value

        # so now we have a location, but we need to shorten it to be the same length of our line right now.
        # slope = (self.pos2().y() - self.pos1().y()) / (self.pos2.x() - self.pos1.x())
        length = self.length()

        if point == 2:
            ray_length = self._length(self.pos1().x(), location.x(), self.pos1().y(), location.y())

            # hypotenuse = (ray_length - length)  # extraneous length (we need to cut this)

            theta = math.atan2(self.pos1().y() - location.y(), self.pos1().x() - location.x()) \
                    - math.atan2(self.pos1().y() - self.pos2().y(), self.pos1().x() - self.pos2().x())
        elif point == 1:
            ray_length = self._length(self.pos2().x(), location.x(), self.pos2().y(), location.y())

            # hypotenuse = (ray_length - length)  # extraneous length (we need to cut this)

            theta = math.atan2(self.pos2().y() - location.y(), self.pos2().x() - location.x()) \
                    - math.atan2(self.pos2().y() - self.pos1().y(), self.pos2().x() - self.pos1().x())
        else:
            raise InvalidArgumentError('Line#lookat(): point must be 1 or 2.')

        pivot = 1 if point == 2 else 2
        self.rotate(math.degrees(theta), point=pivot)

    def rotation(self, angle: float = None):
        """
        Get or set the rotation of the line (works via pos2()).

        :param angle: the angle in degrees to rotate by, if any
        :return: the angle of the line
        """

        if angle is not None:
            if type(angle) not in (int, float):
                raise InvalidArgumentError(
                    f'Line#rotation(): expected a number, received {angle!r}.'
                )
            self.rotate(angle - self._angle)

        return self._angle

    def rotate(self, angle_diff: float, point: int = 1) -> float:
        """
        Rotate the line around one of its vertices (1 by default)

        :param angle_diff: the angle to rotate by
        :param point: the point to serve as the origin.
        :return: the new angle
        """

        if type(angle_diff) not in (int, float):
            raise InvalidArgumentError(
                f'Line#rotate(): expected a number for angle_diff, received {angle_diff!r}.'
            )
        if type(point) is not int or point not in (1, 2):
            raise InvalidArgumentError('Line#rotate(): point must be 1 or 2.')

        origin = self._pos1 if point == 1 else self._pos2
        point = self._pos2 if point == 1 else self._pos1

        theta = math.radians(angle_diff)

        cosine = math.cos(theta)
        sine = math.sin(theta)

        old_x = point.x() - origin.x()
        old_y = point.y() - origin.y()

        new_x = (old_x * cosine - old_y * sine) + origin.x()
        new_y = (old_x * sine + old_y * cosine) + origin.y()

        point.moveto(new_x, new_y)
        self._invalidate_render()

        self._angle += angle_diff
        return self._angle

    def _update_angle(self) -> float:
        """Recalculate the angle from the current endpoint locations."""

        theta = math.atan2(
            self._pos1.y() - self._pos2.y(),
            self._pos1.x() - self._pos2.x(),
        )
        self._angle = math.degrees(theta)
        return self._angle

    def location(self) -> tuple:
        """Return both endpoints as a tuple. Use :meth:`center` for their midpoint."""

        return self._pos1, self._pos2

    def center(self) -> Location:
        """Return the midpoint between :meth:`pos1` and :meth:`pos2`.

        Each call returns a new :class:`~pydraw.location.Location`. Moving
        that location leaves the endpoints unchanged. Call ``center()`` again
        after moving or rotating the line to get its new midpoint.

        .. code-block:: python

            line = Line(screen, 0, 0, 100, 50)
            midpoint = line.center()
            print(midpoint.x(), midpoint.y())  # 50.0 25.0

        .. versionadded:: 3.0a2
        """
        return Location(
            (self._pos1.x() + self._pos2.x()) / 2,
            (self._pos1.y() + self._pos2.y()) / 2,
        )

    def length(self) -> float:
        """
        Get the length of the line

        :return: the length of the line
        """

        return self._length(self.pos1().x(), self.pos2().x(), self.pos1().y(), self.pos2().y())

    @staticmethod
    def _length(x1: float, x2: float, y1: float, y2: float) -> float:
        return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)

    def color(self, color: Color = None) -> Color:
        """
        Get or set the color of the line

        :param color: the color to set to, if any
        :return: the color of the line
        """

        if color is not None:
            Color._require_solid(color, 'Line.color()')

            if self._color == color:
                return self._color

            self._color = color
            self._invalidate_render()

        return self._color

    def thickness(self, thickness: int = None) -> int:
        """
        Get or set the thickness of the line

        :param thickness: the thickness to set to, if any
        :return: the thickness of the line
        """

        if thickness is not None:
            verify(thickness, int)
            self._thickness = thickness
            self._invalidate_render()

        return self._thickness

    @staticmethod
    def _validate_dashes(pattern, method):
        # Tk represents each dash and gap as an unsigned, nonzero byte.
        lengths = pattern if type(pattern) is tuple else (pattern,)
        if not lengths or any(type(length) is not int or not 1 <= length <= 255 for length in lengths):
            raise InvalidArgumentError(
                f'{method}: dash and gap lengths must be integers from 1 to 255 pixels. '
                f'Received {pattern!r}.'
            )

    def dashes(self, dashes: Union[int, tuple] = None) -> Union[int, tuple]:
        """
        Get or set the line's dash pattern.

        An integer is a symmetric dash-and-gap length; an ``(on, off)`` tuple
        supplies the dash and gap lengths in pixels. Each length must be an
        integer from 1 through 255. When no pattern has been configured, the
        getter returns ``None`` and the line is solid. The backend may choose
        the closest supported pattern.

        On systems which support only a limited set of dash patterns, the dash pattern will be displayed as the closest
        dash pattern that is available. For example, on Windows only a few dash patterns are available, most of which
        do not allow for special dash-spacing (if passing in a tuple).

        :param dashes: an integer or dash/gap tuple to set, if any
        :return: the configured pattern, or ``None``
        """

        if dashes is not None:
            self._validate_dashes(dashes, 'Line.dashes()')
            self._dashes = dashes
            self._invalidate_render()

        return self._dashes

    def visible(self, visible: bool = None) -> bool:
        """
        Get or set the visibility of the line

        :param visible: the visibility to set to, if any
        :return: the visibility of the line
        """

        if visible is not None:
            verify(visible, bool)
            self._visible = visible
            self._invalidate_render()

        return self._visible

    def transform(self, transform: tuple = None):
        """
        Return the line's current length in pixels and angle in degrees.

        :param transform: Omit this argument. Setting a line transform is unsupported.
        :return: A tuple of ``(length, rotation)``.
        """

        if transform is not None:
            raise UnsupportedError('Line#transform(): setting transforms is unsupported.')

        return self.length(), self.rotation()

    def clone(self):
        """
        Clone a new line!

        :return: A clone of this line
        """

        return Line(self._screen, self._pos1, self._pos2, color=self._color, thickness=self._thickness,
                    dashes=self._dashes, visible=self._visible)

    def intersects(self, obj) -> bool:
        """
        Check if a line intersects with another line, Renderable, or sequence
        of ``Location`` vertices. Touching an edge or lying entirely inside
        a shape counts as an intersection, even when its fill is off.

        :param obj: Line, Renderable, or list/tuple containing Locations
        :return: Whether the line intersects with the object
        """

        shape1 = (self.pos1(), self.pos2())

        if type(obj) == Line:
            shape2 = (obj.pos1(), obj.pos2())
        elif isinstance(obj, Renderable):
            shape2 = obj.vertices()
        elif type(obj) == list or type(obj) == tuple:
            shape2 = obj
        else:
            raise InvalidArgumentError(
                f'Line#intersects(): expected a Line, Renderable, list, or tuple; '
                f'received {type(obj)} ({obj!r}).'
            )

        if len(shape2) < 2:
            raise InvalidArgumentError(
                'Line#intersects(): expected at least two vertices.'
            )

        # Orientation method that will determine if it is a triangle (and in what direction [cc or ccw]) or a line.
        def orientation(point1: Location, point2: Location, point3: Location) -> str:
            """
            Internal method that will determine the orientation of three points. They can be a clockwise triangle,
            counterclockwise triangle, or a co-linear line segment.

            :param point1: the first point of the main line segment
            :param point2: the second point of the main line segment
            :param point3: the third point to check from another line segment
            :return: the orientation of the passed points
            """
            result = (float(point2.y() - point1.y()) * (point3.x() - point2.x())) - \
                     (float(point2.x() - point1.x()) * (point3.y() - point2.y()))

            if result > 0:
                return 'clockwise'
            elif result < 0:
                return 'counter-clockwise'
            else:
                return 'co-linear'

        def point_on_segment(point1: Location, point2: Location, point3: Location) -> bool:
            """
            Returns if point3 lies on the segment formed by point1 and point2.
            """

            return max(point1.x(), point3.x()) >= point2.x() >= min(point1.x(), point3.x()) \
                   and max(point1.y(), point3.y()) >= point2.y() >= min(point1.y(), point3.y())

        # Okay to begin actually detecting orientations, we want to loop through some edges. But only ones that are
        # relevant. In order to do this we will first have to turn the list of vertices into a list of edges.
        # Then we will look through the lists of edges and find the ones closest to each other.

        shape1_edges = []
        shape2_edges = []

        shape1 = tuple(shape1[:]) + (shape1[0],)
        shape2 = tuple(shape2[:]) + (shape2[0],)

        shape1_point1 = shape1[0]
        for i in range(1, len(shape1)):
            shape1_point2 = shape1[i % len(shape1)]  # 1, 2, 3, 3 % 5
            shape1_edges.append((shape1_point1, shape1_point2))
            shape1_point1 = shape1_point2

        shape2_point1 = shape2[0]
        for i in range(1, len(shape2)):
            shape2_point2 = shape2[i % len(shape2)]
            shape2_edges.append((shape2_point1, shape2_point2))
            shape2_point1 = shape2_point2

        # Now we are going to test the four orientations that the segments form
        for edge1 in shape1_edges:
            for edge2 in shape2_edges:
                orientation1 = orientation(edge1[0], edge1[1], edge2[0])
                orientation2 = orientation(edge1[0], edge1[1], edge2[1])
                orientation3 = orientation(edge2[0], edge2[1], edge1[0])
                orientation4 = orientation(edge2[0], edge2[1], edge1[1])

                # If orientations 1 and 2 are strictly opposite (both non-co-linear) as well as 3 and 4,
                # then the segments cross. A plain != would treat a co-linear result as a crossing and
                # mis-fire on floating-point-collinear edges that don't actually touch.
                if orientation1 != orientation2 and orientation1 != 'co-linear' and orientation2 != 'co-linear' \
                        and orientation3 != orientation4 and orientation3 != 'co-linear' and orientation4 != 'co-linear':
                    return True

                # There's some special cases we should check where a point from one segment is on the other segment
                if orientation1 == 'co-linear' and point_on_segment(edge1[0], edge2[0], edge1[1]):
                    return True

                if orientation2 == 'co-linear' and point_on_segment(edge1[0], edge2[1], edge1[1]):
                    return True

                if orientation3 == 'co-linear' and point_on_segment(edge2[0], edge1[0], edge2[1]):
                    return True

                if orientation4 == 'co-linear' and point_on_segment(edge2[0], edge1[1], edge2[1]):
                    return True

        # With no edge crossings, a segment can still lie entirely inside.
        if len(shape2_edges) >= 3:
            vertices = [(v.x(), v.y()) for v in shape2[:-1]]
            return Renderable._contains_point(vertices, self._pos1.x(), self._pos1.y())
        return False

    # noinspection PyProtectedMember
    def update(self):
        self._check()
        self._invalidate_render()

from typing import Optional, Tuple, Union, overload as _overload
from weakref import WeakSet

# from pydraw import Object, Renderable, verify
# from pydraw import Location, Color
# from pydraw.objects import CustomPolygon, Text, Rectangle, RoundedRectangle, Oval, Triangle, Polygon, Image, Line
# from pydraw.errors import *

import math


# Repeated fractional moves can round vertex positions and accumulated offsets
# differently. Allow a tiny gap in pixel-space bounds only, never in the final
# shape test.
_BOUNDS_MARGIN = 1e-7


def _collision_box(shape):
    origin, width, height = shape.bounds()
    return origin._x, origin._y, origin._x + width, origin._y + height, shape


class _CollisionNode:
    """A balanced bounding volume hierarchy over distinct renderable children."""

    __slots__ = ('x1', 'y1', 'x2', 'y2', 'count', 'shape', 'left', 'right')

    def __init__(self, boxes):
        self.count = len(boxes)
        if self.count == 1:
            self.x1, self.y1, self.x2, self.y2, self.shape = boxes[0]
            return

        self.x1 = min(box[0] for box in boxes)
        self.y1 = min(box[1] for box in boxes)
        self.x2 = max(box[2] for box in boxes)
        self.y2 = max(box[3] for box in boxes)
        # Split at the median center along the longer axis, even for tied centers.
        axis = 0 if self.x2 - self.x1 >= self.y2 - self.y1 else 1
        boxes.sort(key=lambda box: box[axis] + box[axis + 2])
        mid = self.count // 2
        self.left = _CollisionNode(boxes[:mid])
        self.right = _CollisionNode(boxes[mid:])

    def overlaps(self, other, dx, dy):
        # Translate the other tree into this tree's coordinate space. Equality
        # at an edge must reach the exact test because touching counts.
        if (self.x2 < other.x1 + dx - _BOUNDS_MARGIN or self.x1 > other.x2 + dx + _BOUNDS_MARGIN or
                self.y2 < other.y1 + dy - _BOUNDS_MARGIN or self.y1 > other.y2 + dy + _BOUNDS_MARGIN):
            return False
        if self.count == other.count == 1:
            return self.shape.overlaps(other.shape)
        # Descend the larger subtree first. Stop at the first real collision.
        if self.count >= other.count:
            return self.left.overlaps(other, dx, dy) or self.right.overlaps(other, dx, dy)
        return self.overlaps(other.left, dx, dy) or self.overlaps(other.right, dx, dy)


class CompoundObject(Object):
    """
    A compound group of objects that can be moved or modified together.
    """

    _PEN_SUPPORTED = False

    def __init__(self, *args: Object, **kwargs: Object):
        """
        Pass in the shapes/objects to be used to create the CompoundObject

        :param args: the shapes/objects to use
        :param kwargs: shapes/objects to use that along with identifiers
        """
        self._objects = {}

        for arg in args:
            if not isinstance(arg, Object):
                raise InvalidArgumentError(
                    f'CompoundObject(): expected Object values; received {type(arg)} ({arg!r}).'
                )

            self._objects[str(arg)] = arg

        for (name, arg) in kwargs.items():
            if not isinstance(arg, Object):
                raise InvalidArgumentError(
                    f'CompoundObject(): expected Object values; received {type(arg)} ({arg!r}).'
                )

            self._objects[name] = arg

        if len(self._objects) == 0:
            raise InvalidArgumentError('CompoundObject(): expected at least one Object.')

        self._location, self._end = self._calculate_bounds()

        self._bounds_dirty = False
        self._collision_tree = None
        self._angle = 0
        self._parents = WeakSet()
        for child in self._objects.values():
            self._attach(child)

    def _attach(self, child):
        if child._parents is None:
            child._parents = WeakSet()
        child._parents.add(self)

    def _invalidate_bounds(self):
        if not self._bounds_dirty:
            self._bounds_dirty = True
            self._invalidate_compounds()

    def _ensure_bounds(self):
        if self._bounds_dirty:
            self.update()

    def location(self) -> Location:
        """Return the top-left corner of the group's bounding box."""
        self._ensure_bounds()
        return self._location

    def x(self, x: float = None) -> float:
        """
        Get the x coordinate of the compound system.

        :param x: a new x, if provided
        :return: a float
        """

        self._ensure_bounds()
        if x is not None:
            if type(x) not in (int, float):
                raise InvalidArgumentError(f'CompoundObject#x(): expected a number, received {x!r}.')
            dx = x - self._location.x()
            self.move(dx=dx)

        return self._location.x()

    def y(self, y: float = None) -> float:
        """
        Get the y coordinate of the compound system.

        :param y: a new y, if provided
        :return: a float
        """

        self._ensure_bounds()
        if y is not None:
            if type(y) not in (int, float):
                raise InvalidArgumentError(f'CompoundObject#y(): expected a number, received {y!r}.')
            dy = y - self._location.y()
            self.move(dy=dy)

        return self._location.y()

    @_overload
    def move(self, dx: float, dy: float) -> None: ...

    @_overload
    def move(self, location: Location) -> None: ...

    @_overload
    def move(self, dxy: Tuple[float, float]) -> None: ...

    @_overload
    def move(self, *, dx: float = ..., dy: float = ...) -> None: ...

    def move(self, *args, **kwargs) -> None:
        """
        Move the compound shape by a certain distance (dx, dy)

        :return: None
        """

        if not kwargs and len(args) == 2 and all(type(value) in (int, float) for value in args):
            dx, dy = args
        else:
            delta = Location._raw(0, 0)
            delta.move(*args, **kwargs)
            dx, dy = delta._x, delta._y

        if dx == 0 and dy == 0:
            return

        self._ensure_bounds()
        leaves, compounds = self._transform_members()
        if all(self._batchable(obj) and obj._screen._backend.supports_group_translation()
               for obj in leaves):
            groups = {}
            for obj in leaves:
                groups.setdefault(obj._screen, []).append(obj._render_id)
                self._move_child_cached(obj, dx, dy)
            for screen, render_ids in groups.items():
                screen._translate_render_group(self, render_ids, dx, dy)
        else:
            for obj in leaves:
                obj.move(dx, dy)

        for group in compounds:
            group._shift_bounds(dx, dy)

    @_overload
    def moveto(self, x: float, y: float) -> None: ...

    @_overload
    def moveto(self, location: Location) -> None: ...

    @_overload
    def moveto(self, xy: Tuple[float, float]) -> None: ...

    @_overload
    def moveto(self, *, x: float = ..., y: float = ...) -> None: ...

    def moveto(self, *args, **kwargs) -> None:
        """
        Move the compound shape to a new location (x, y)

        :return: None
        """

        self._ensure_bounds()
        current_x = self._location._x
        current_y = self._location._y

        if not kwargs and len(args) == 2 \
                and all(type(value) is int or type(value) is float for value in args):
            target_x, target_y = args
        else:
            target = Location._raw(current_x, current_y)
            target.moveto(*args, **kwargs)
            target_x, target_y = target._x, target._y

        dx = target_x - current_x
        dy = target_y - current_y
        if dx == 0 and dy == 0:
            return
        self.move(dx, dy)

    def width(self, width: float = None) -> float:
        """
        Return the compound object's bounding width.

        This is a getter only; setting the width is unsupported.

        :param width: unsupported legacy argument; omit it when reading width
        :return: a float
        """

        if width is not None:
            raise UnsupportedError('CompoundObject#width(): setting width is unsupported.')

        self._ensure_bounds()
        return self._end.x() - self._location.x()

    def height(self, height: float = None) -> float:
        """
        Return the compound object's bounding height.

        This is a getter only; setting the height is unsupported.

        :param height: unsupported legacy argument; omit it when reading height
        :return: a float
        """

        if height is not None:
            raise UnsupportedError('CompoundObject#height(): setting height is unsupported.')

        self._ensure_bounds()
        return self._end.y() - self._location.y()

    def rotate(self, angle_diff: float, pivot: Location = None) -> None:
        """
        Rotate the angle of the compound object by a difference, around a pivot point, in degrees

        :param angle_diff: the angle difference to rotate by
        :param pivot: the pivot point to rotate around
        :return: None
        """

        verify(angle_diff, (float, int), pivot, (Location, None))

        if angle_diff == 0:
            return

        pivot = self.center(centroid=True) if pivot is None else pivot
        pivot_x, pivot_y = pivot._x, pivot._y

        # Convert the angle_diff to radians
        angle_diff_rad = math.radians(angle_diff)
        cosine = math.cos(angle_diff_rad)
        sine = math.sin(angle_diff_rad)

        leaves, compounds = self._transform_members()
        for obj in leaves:
            if self._rotation_batchable(obj):
                if isinstance(obj, CustomPolygon):
                    center_x, center_y = obj._rotation_center()
                else:
                    center_x = obj._location._x + obj._width / 2
                    center_y = obj._location._y + obj._height / 2
                dx = center_x - pivot_x
                dy = center_y - pivot_y
                obj._location._x += dx * cosine - dy * sine - dx
                obj._location._y += dx * sine + dy * cosine - dy
                obj.rotate(angle_diff)
                obj._sync_pen()
                continue

            # An object's location is its unrotated top-left anchor, but
            # Object#rotate() spins it around its center.  Revolving that anchor
            # and then spinning around the center applies two incompatible
            # transforms: differently sized children drift apart and the
            # compound no longer behaves as a rigid body.
            #
            # Revolve the same point that the child uses for its own rotation,
            # then translate the rotated child until that point reaches its
            # destination.  Calculating the translation after obj.rotate()
            # also accommodates child implementations whose reported center
            # changes slightly while rebuilding their rotated geometry.
            center = obj.center()
            dx = center.x() - pivot.x()
            dy = center.y() - pivot.y()

            new_center_x = (dx * cosine) - (dy * sine) + pivot.x()
            new_center_y = (dx * sine) + (dy * cosine) + pivot.y()

            obj.rotate(angle_diff)
            rotated_center = obj.center()
            obj.move(new_center_x - rotated_center.x(), new_center_y - rotated_center.y())

        for group in compounds:
            group._angle += angle_diff
            group.update()

    def rotation(self, angle: float = None) -> float:
        """
        Get the rotation of the compound object

        :param angle: a new rotation, if provided
        :return: a float
        """

        if angle is not None:
            if type(angle) not in (int, float):
                raise InvalidArgumentError(f'CompoundObject#rotation(): expected a number, received {angle!r}.')
            self.rotate(angle - self._angle)

        return self._angle

    def center(self, centroid: bool = True) -> Location:
        """
        Calculate the center point of the CompoundObject.

        By default the group rotates around the average of its children's
        rotation centers. A line contributes its :meth:`midpoint
        <pydraw.objects.Line.center>` and a custom polygon contributes the
        average of its vertices. Empty subgroups are ignored.

        :param centroid: Pass ``False`` to use the midpoint of the group's
            axis-aligned bounding box.
        :return: The center as a new Location.
        """

        self._ensure_bounds()
        if not centroid or not self._has_geometry:
            return Location((self._location.x() + self._end.x()) / 2, (self._location.y() + self._end.y()) / 2)

        centers = [obj._rotation_center() if isinstance(obj, CustomPolygon) else obj.center()
                   for obj in self._objects.values()
                   if not isinstance(obj, CompoundObject) or obj._has_geometry]
        center_x = sum(center.x() for center in centers) / len(centers)
        center_y = sum(center.y() for center in centers) / len(centers)

        return Location(center_x, center_y)

    @_overload
    def contains(self, __x: float, __y: float) -> bool: ...

    @_overload
    def contains(self, __location: Location) -> bool: ...

    @_overload
    def contains(self, __xy: Tuple[float, float]) -> bool: ...

    def contains(self, *args) -> bool:
        """
        Check if the CompoundObject contains a certain Location

        :param args: the Location to check
        :return: True if the CompoundObject contains the Location, False otherwise
        """

        point = Location(*args)
        return any(obj.contains(point) for obj in self._leaf_objects()
                   if isinstance(obj, Renderable))

    def overlaps(self, other: 'Union[Renderable, CompoundObject]') -> bool:
        """Test whether any renderable child touches or overlaps a shape or group.

        Nested groups include each shape once. Hidden shapes still count.
        Lines and empty space between children do not.
        """
        if isinstance(other, CompoundObject):
            other._ensure_bounds()
            if not other._has_geometry:
                return False
            x1, y1 = other._location
            x2, y2 = other._end
        elif isinstance(other, Renderable):
            box = _collision_box(other)
            x1, y1, x2, y2, _ = box
        else:
            raise InvalidArgumentError(
                f'CompoundObject.overlaps(): expected a Renderable or CompoundObject, received {type(other).__name__}.'
            )

        # Most groups never get close enough to need a spatial index.
        self._ensure_bounds()
        if (not self._has_geometry or self._end._x < x1 - _BOUNDS_MARGIN or
                self._location._x > x2 + _BOUNDS_MARGIN or self._end._y < y1 - _BOUNDS_MARGIN or
                self._location._y > y2 + _BOUNDS_MARGIN):
            return False

        tree = self._collision_index()
        if tree is None:
            return False
        if isinstance(other, CompoundObject):
            target = other._collision_index()
            if target is None:
                return False
            dx, dy = other._collision_offset
        else:
            target = _CollisionNode([box])
            dx = dy = 0
        return tree.overlaps(target, dx - self._collision_offset[0], dy - self._collision_offset[1])

    def _collision_index(self):
        if self._collision_tree is None:
            leaves, _ = self._transform_members()
            boxes = [_collision_box(obj) for obj in leaves if isinstance(obj, Renderable)]
            if boxes:
                self._collision_tree = _CollisionNode(boxes)
                self._collision_offset = (0, 0)
        return self._collision_tree

    def front(self) -> None:
        """Bring the group in front of other objects, preserving its current stacking order."""
        leaves, _ = self._transform_members()
        groups = {}
        for obj in leaves:
            if type(obj).front is Object.front:
                groups.setdefault(obj._screen, []).append(obj._render_id)
            else:
                obj.front()
        for screen, render_ids in groups.items():
            screen._render_queue.front_group(render_ids)

    def back(self) -> None:
        """Send the group behind other objects, preserving its current stacking order."""
        leaves, _ = self._transform_members()
        groups = {}
        for obj in leaves:
            if type(obj).back is Object.back:
                groups.setdefault(obj._screen, []).append(obj._render_id)
            else:
                obj.back()
        for screen, render_ids in groups.items():
            screen._render_queue.back_group(render_ids)

    def add(self, obj: Object, name=None) -> None:
        """
        Add another Object to the CompoundObject

        :param obj: the Object to add
        :param name: optional registry key; when omitted, ``str(obj)`` is used
        :return: None
        """

        if not isinstance(obj, Object):
            raise InvalidArgumentError(
                f'CompoundObject#add(): expected an Object; received {type(obj)} ({obj!r}).'
            )

        if name is None:
            name = str(obj)

        if isinstance(obj, CompoundObject) and self._has_ancestor(obj):
            raise InvalidArgumentError('CompoundObject#add(): groups cannot contain themselves.')

        self._attach(obj)
        previous = self._objects.get(name)
        self._objects[name] = obj
        self._membership_changed(previous)

    def remove(self, obj: Object = None, name=None) -> Optional[Object]:
        """Remove by name or object identity and return the removed child, if any.

        Removing the last child leaves a zero-sized group at its last position.
        """
        if name is None:
            name = next((key for key, child in self._objects.items() if child is obj), None)
        self._ensure_bounds()
        removed = self._objects.pop(name, None)
        if removed is not None:
            self._membership_changed(removed)
        return removed

    def _has_ancestor(self, group):
        return self is group or any(parent._has_ancestor(group) for parent in self._parents)

    def _membership_changed(self, previous=None):
        if previous is not None and all(obj is not previous for obj in self._objects.values()):
            previous._parents.discard(self)
        self.update()

    def object(self, name) -> Object:
        """
        Retrieve a specific object

        :param name: the registry key. Positional constructor objects and
            unnamed additions are keyed by ``str(obj)``; keyword constructor
            arguments and named additions use the supplied name.
        :return: the registered Object, or ``None`` when the key is absent
        """

        return self._objects.get(name)

    def objects(self) -> tuple:
        """
        Retrieve a tuple of all objects in the compound shape.

        :return: a tuple
        """

        return tuple(self._objects.values())

    def visible(self, visible: bool) -> None:
        """Set the visibility of every child in the compound."""
        if visible is None:
            raise InvalidArgumentError(
                'CompoundObject#visible(): supply True or False; query children individually.'
            )
        for obj in self._objects.values():
            obj.visible(visible)

    def color(self, color: Color):
        """Change the color of all the objects in the compound object."""

        for obj in self._objects.values():
            if not hasattr(obj, 'color'):
                continue

            obj.color(color)

    def update(self):
        """Recalculate the bounding box. Child edits refresh bounds automatically on the next read."""
        self._location, self._end = self._calculate_bounds()
        self._collision_tree = None
        self._bounds_dirty = False
        self._invalidate_compounds()

    def _leaf_objects(self):
        for obj in self._objects.values():
            if isinstance(obj, CompoundObject):
                yield from obj._leaf_objects()
            else:
                yield obj

    @staticmethod
    def _batchable(obj) -> bool:
        return (
            type(obj) in (Renderable, CustomPolygon, Text, Rectangle, RoundedRectangle,
                          Oval, Triangle, Polygon, Image)
            and type(obj).move in (Renderable.move, CustomPolygon.move, Text.move)
            and hasattr(obj, '_render_id')
            and hasattr(obj, '_location')
            and (hasattr(obj, '_vertices') or isinstance(obj, Text))
        )

    @staticmethod
    def _rotation_batchable(obj) -> bool:
        return (
            type(obj) in (Renderable, CustomPolygon, Rectangle, RoundedRectangle,
                          Oval, Triangle, Polygon)
            and hasattr(obj, '_location')
            and hasattr(obj, '_width')
            and hasattr(obj, '_height')
        )

    @staticmethod
    def _move_child_cached(obj, dx, dy):
        obj._location._x += dx
        obj._location._y += dy
        if hasattr(obj, '_vertex_offset'):
            obj._vertex_offset[0] += dx
            obj._vertex_offset[1] += dy
        else:
            for vertex in getattr(obj, '_vertices', ()):
                vertex._x += dx
                vertex._y += dy
        obj._sync_pen()
        # The moving group shifts its own bounds in bulk. Other groups
        # sharing this child may have moved only part of their geometry.
        if len(obj._parents) > 1:
            obj._invalidate_compounds()

    def _transform_members(self):
        """Transform shared objects once and refresh nested bounds from the inside out."""
        leaves = {}
        compounds = {}
        self._collect_members(leaves, compounds)
        return leaves.values(), compounds.values()

    def _collect_members(self, leaves, compounds):
        for obj in self._objects.values():
            if isinstance(obj, CompoundObject):
                if id(obj) not in compounds:
                    obj._collect_members(leaves, compounds)
            else:
                leaves[id(obj)] = obj
        compounds[id(self)] = self

    def _shift_bounds(self, dx, dy):
        # Translation preserves relative positions, so reuse the whole tree.
        if self._collision_tree is not None:
            x, y = self._collision_offset
            self._collision_offset = (x + dx, y + dy)
        self._location._x += dx
        self._location._y += dy
        self._end._x += dx
        self._end._y += dy
        self._bounds_dirty = False
        self._invalidate_compounds()

    def _calculate_bounds(self) -> Tuple[Location, Location]:
        """Return the axis-aligned bounds of the children's live geometry."""

        bounds = []
        for obj in self._objects.values():
            if isinstance(obj, CompoundObject):
                obj._ensure_bounds()
                if not obj._has_geometry:
                    continue
            if isinstance(obj, (Renderable, Line)):
                vertices = obj.location() if isinstance(obj, Line) else obj.vertices()
                if vertices:
                    xs = [vertex.x() for vertex in vertices]
                    ys = [vertex.y() for vertex in vertices]
                    bounds.append((min(xs), min(ys), max(xs), max(ys)))
                    continue

            # CompoundObject and other dimensioned Object implementations do
            # not necessarily expose vertices. Their own location/dimensions
            # are the best available bounds.
            x = obj.x()
            y = obj.y()
            bounds.append((x, y, x + obj.width(), y + obj.height()))

        self._has_geometry = bool(bounds)
        if not bounds:
            anchor = getattr(self, '_location', Location(0, 0))
            return anchor, anchor.clone()

        return (
            Location(min(bound[0] for bound in bounds), min(bound[1] for bound in bounds)),
            Location(max(bound[2] for bound in bounds), max(bound[3] for bound in bounds)),
        )

__version__ = '3.0a3'
__all__ = [
    '__version__',
    'Color',
    'CompoundObject',
    'CustomPolygon',
    'CustomRenderable',
    'Image',
    'InvalidArgumentError',
    'Line',
    'Location',
    'Object',
    'Oval',
    'Pen',
    'Polygon',
    'PydrawError',
    'Rectangle',
    'Renderable',
    'RoundedRectangle',
    'Scene',
    'Screen',
    'Text',
    'Triangle',
    'UnsupportedError',
    'overload',
    'verify',
    'verify_keywords',
    'verify_type',
]
