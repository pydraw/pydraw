import json
from pathlib import Path
import subprocess
import sys
import unittest

import pydraw


class PublicApiTest(unittest.TestCase):

    def test_missing_network_extension_is_optional_and_explains_installation(self):
        # Simulate a core-only installation even when both packages are in the checkout.
        probe = """
import sys
sys.modules['pydraw_network'] = None
from pydraw import Screen
try:
    import pydraw.network
except ModuleNotFoundError as error:
    assert error.name == 'pydraw_network'
    print(error)
"""
        result = subprocess.check_output([sys.executable, '-c', probe], text=True)
        self.assertIn('pydraw[network]', result)

    def test_public_exception_hierarchy(self):
        self.assertTrue(issubclass(pydraw.InvalidArgumentError, ValueError))
        for error in (pydraw.PydrawError, pydraw.InvalidArgumentError, pydraw.UnsupportedError):
            with self.subTest(error=error):
                self.assertFalse(issubclass(error, NameError))
                with self.assertRaises(pydraw.PydrawError):
                    raise error('test')

    def test_standalone_wildcard_matches_package(self):
        standalone = Path(__file__).resolve().parents[1] / 'compiled'
        # Keep the checkout and any installed pydraw package out of the import.
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
namespace = {}
exec('from pydraw import *', namespace)
import json
del namespace['__builtins__']
print(json.dumps([sorted(namespace), namespace.get('__version__')]))
"""
        result = subprocess.check_output(
            [sys.executable, '-I', '-S', '-c', probe, str(standalone)], text=True,
        )
        names, version = json.loads(result)
        self.assertEqual(names, sorted(pydraw.__all__))
        header = (standalone / 'pydraw.py').read_text(encoding='utf-8').splitlines()[1]
        self.assertEqual(header, f'pyDraw v{version}')

    def test_root_wildcard_exports_only_the_supported_public_api(self):
        namespace = {}
        exec('from pydraw import *', namespace)

        exported = {name for name in namespace if name != '__builtins__'}
        self.assertEqual(exported, set(pydraw.__all__))

    def test_root_does_not_export_implementation_details(self):
        self.assertFalse(hasattr(pydraw, 'PIXEL_RATIO'))
        self.assertNotIn('PIXEL_RATIO', pydraw.__all__)
        self.assertNotIn('NoneType', pydraw.__all__)
        self.assertNotIn('math', pydraw.__all__)
        self.assertNotIn('PackageNotFoundError', pydraw.__all__)
        self.assertNotIn('RenderBatch', pydraw.__all__)
        self.assertNotIn('ScreenBackend', pydraw.__all__)

    def test_extension_layers_define_their_own_public_apis(self):
        from pydraw import render, runtime

        self.assertIn('RenderBatch', render.__all__)
        self.assertIn('RenderQueue', render.__all__)
        self.assertIn('ScreenBackend', runtime.__all__)
        self.assertIn('install_runtime', runtime.__all__)


if __name__ == '__main__':
    unittest.main()
