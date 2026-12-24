# Local multiplayer builds

The repository builds two independently versioned distributions. The commands
below build and test them locally. They never upload a release.

| Distribution | Metadata | Contents | Dependency |
| --- | --- | --- | --- |
| `pydraw` 3.0a3 | [setup.py](../setup.py) | Drawing library and the `pydraw.network` wrapper | Pillow, plus `pydraw-network>=0.1.0a1,<0.2` when the `network` extra is selected |
| `pydraw-network` 0.1.0a1 | [setup.cfg](../pydraw_network/setup.cfg) | The `pydraw_network` implementation | `pydraw>=3.0a3,<4` |

Core 3.0a2 lacks the extension hooks. The lower bound lets later compatible
3.x builds work with the same extension. Games keep importing
`from pydraw.network import Network, Room`. The extension and wrapper
expose the same classes. Installing or removing the extension never
replaces the wrapper.

## Build both distributions

Run these commands from the repository root in a development environment
with [build](https://pypi.org/project/build/) and Twine installed.
Use a fresh output directory when changing versions. Each build creates a
source archive and then builds its wheel from that archive.

```sh
out="$PWD/dist/3.0a3"
python3 -m build --outdir "$out" .
python3 -m build --outdir "$out" ./pydraw_network
python3 -m twine check --strict "$out"/*.whl "$out"/*.tar.gz
```

## Test the wheels without an index

Run outside the checkout so Python cannot import the development sources.
These commands use a temporary directory on macOS or Linux. The initial
download fetches the Pillow wheel for your platform. You can also supply
an existing Pillow wheel in the dependencies directory.

```sh
root="$PWD"
out="$root/dist/3.0a3"
work=$(mktemp -d)
python3 -m pip download --only-binary=:all: --dest "$work/deps" pillow
cd "$work"
export PIP_NO_INDEX=1
export PIP_FIND_LINKS="$out $work/deps"

python3 -m venv core
core/bin/python -m pip install pydraw
core/bin/python -c "from pydraw import Screen; from importlib.util import find_spec; assert find_spec('pydraw_network') is None"

python3 -m venv extra
extra/bin/python -m pip install 'pydraw[network]'
extra/bin/python -m pip check
extra/bin/python -m pydraw.network

python3 -m venv direct
direct/bin/python -m pip install pydraw-network
direct/bin/python -m pip check
direct/bin/python -c "from pydraw.network import Room; import pydraw_network; assert Room is pydraw_network.Room"
direct/bin/python -m pip uninstall -y pydraw-network
direct/bin/python -c "from pydraw import Screen"

cp -R "$root/tests" "$root/compiled" "$root/examples" .
extra/bin/python tests/run_tests.py headless
unset PIP_NO_INDEX PIP_FIND_LINKS
cd "$root"
```

The server command without arguments prints usage. In the core-only
environment it explains how to install multiplayer. For visual checks,
run the [seven demos](../examples/network/readme.md) from the temporary
directory using `extra/bin/python` in place of `python3`.

## Future core changes

Keep the version in `setup.py` and regenerate the single-file drawing build
with `python3 tools/compile.py` when changing the core. Recheck the extension
against the new wheels, especially after changes to Screen callbacks,
Location mutation tracking or serialization. Raise the minimum core version
in `pydraw_network/setup.cfg` when the extension starts requiring a newer
core feature. Keep the MIT license copies in sync. Change the network
protocol number only for incompatible changes to messages.
