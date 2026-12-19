# (c) 2012-2014, Michael DeHaan <michael.dehaan@gmail.com>
#
# This file is part of Ansible
#
# Ansible is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Ansible is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Ansible.  If not, see <http://www.gnu.org/licenses/>.


from __future__ import annotations

import os
import sys
import tempfile

import unittest
from unittest.mock import patch, MagicMock
from ansible.module_utils.common.text.converters import to_bytes
from ansible.plugins import MODULE_CACHE, PATH_CACHE, PLUGIN_PATH_CACHE
from ansible.plugins.loader import PluginLoadContext, PluginLoader, PluginPathContext


class TestErrors(unittest.TestCase):

    @patch.object(PluginLoader, '_get_paths')
    def test_print_paths(self, mock_method):
        mock_method.return_value = ['/path/one', '/path/two', '/path/three']
        pl = PluginLoader('foo', 'foo', '', 'test_plugins')
        paths = pl.print_paths()
        expected_paths = os.pathsep.join(['/path/one', '/path/two', '/path/three'])
        self.assertEqual(paths, expected_paths)

    def test_plugins__get_package_paths_no_package(self):
        pl = PluginLoader('test', '', 'test', 'test_plugin')
        self.assertEqual(pl._get_package_paths(), [])

    def test_plugins__get_package_paths_with_package(self):
        # the _get_package_paths() call uses __import__ to load a
        # python library, and then uses the __file__ attribute of
        # the result for that to get the library path, so we mock
        # that here and patch the builtin to use our mocked result
        foo_pkg = MagicMock()
        bar_pkg = MagicMock()
        bam = MagicMock()
        bam.__file__ = '/path/to/my/foo/bar/bam/__init__.py'
        bar_pkg.bam = bam
        foo_pkg.bar = bar_pkg
        pl = PluginLoader('test', 'foo.bar.bam', 'test', 'test_plugin')
        sys.modules['foo'] = foo_pkg
        sys.modules['foo.bar'] = bar_pkg
        sys.modules['foo.bar.bam'] = bam
        self.assertEqual(pl._get_package_paths(), ['/path/to/my/foo/bar/bam'])

    def test_plugins__get_paths(self):
        pl = PluginLoader('test', '', 'test', 'test_plugin')
        pl._paths = [PluginPathContext('/path/one', False),
                     PluginPathContext('/path/two', True)]
        self.assertEqual(pl._get_paths(), ['/path/one', '/path/two'])

        # NOT YET WORKING
        # def fake_glob(path):
        #     if path == 'test/*':
        #         return ['test/foo', 'test/bar', 'test/bam']
        #     elif path == 'test/*/*'
        # m._paths = None
        # mock_glob = MagicMock()
        # mock_glob.return_value = []
        # with patch('glob.glob', mock_glob):
        #     pass

    def assertPluginLoaderConfigBecomes(self, arg, expected):
        pl = PluginLoader('test', '', arg, 'test_plugin')
        self.assertEqual(pl.config, expected)

    def test_plugin__init_config_list(self):
        config = ['/one', '/two']
        self.assertPluginLoaderConfigBecomes(config, config)

    def test_plugin__init_config_str(self):
        self.assertPluginLoaderConfigBecomes('test', ['test'])

    def test_plugin__init_config_none(self):
        self.assertPluginLoaderConfigBecomes(None, [])

    def test__load_module_source_no_duplicate_names(self):
        """
        This test simulates importing 2 plugins with the same name,
        and validating that the import is short circuited if a file with the same name
        has already been imported
        """

        fixture_path = os.path.join(os.path.dirname(__file__), 'loader_fixtures')

        pl = PluginLoader('test', '', 'test', 'test_plugin')
        one = pl._load_module_source(python_module_name='import_fixture', path=os.path.join(fixture_path, 'import_fixture.py'))
        # This line wouldn't even succeed if we didn't short circuit on finding a duplicate name
        two = pl._load_module_source(python_module_name='import_fixture', path='/path/to/import_fixture.py')

        self.assertEqual(one, two)

    @patch('ansible.plugins.loader.glob')
    @patch.object(PluginLoader, '_get_paths_with_context')
    def test_all_no_duplicate_names(self, gp_mock, glob_mock):
        """
        This test goes along with ``test__load_module_source_no_duplicate_names``
        and ensures that we ignore duplicate imports on multiple paths
        """

        fixture_path = os.path.join(os.path.dirname(__file__), 'loader_fixtures')

        gp_mock.return_value = [
            MagicMock(path=fixture_path),
            MagicMock(path='/path/to'),
        ]

        glob_mock.glob.side_effect = [
            [os.path.join(fixture_path, 'import_fixture.py')],
            ['/path/to/import_fixture.py']
        ]

        pl = PluginLoader('test', '', 'test', 'test_plugins')
        # Aside from needing ``list()`` so we can do a len, ``PluginLoader.all`` returns a generator
        # so ``list()`` actually causes ``PluginLoader.all`` to run.
        plugins = list(pl.all())
        self.assertEqual(len(plugins), 1)

        self.assertIn(os.path.join(fixture_path, 'import_fixture.py'), pl._module_cache)
        self.assertNotIn('/path/to/import_fixture.py', pl._module_cache)


class TestFindPluginLegacyUnreadableDir(unittest.TestCase):
    def _make_loader(self) -> PluginLoader:
        class_name = f'_TestUnreadableDir_{self._testMethodName}'
        self.addCleanup(MODULE_CACHE.pop, class_name, None)
        self.addCleanup(PATH_CACHE.pop, class_name, None)
        self.addCleanup(PLUGIN_PATH_CACHE.pop, class_name, None)
        return PluginLoader(
            class_name=class_name,
            package='ansible.plugins.action',
            config=None,
            subdir='action_plugins',
        )

    def test_unreadable_first_dir_continues_to_second(self) -> None:
        real_listdir = os.listdir
        with tempfile.TemporaryDirectory() as tmpdir:
            unreadable_dir = os.path.join(tmpdir, 'unreadable')
            readable_dir = os.path.join(tmpdir, 'readable')
            os.mkdir(unreadable_dir)
            os.mkdir(readable_dir)
            plugin_path = os.path.join(readable_dir, 'target_plugin.py')
            with open(plugin_path, 'w', encoding='utf-8') as f:
                f.write('')

            b_unreadable = to_bytes(unreadable_dir)

            def fake_listdir(path: bytes) -> list[bytes]:
                if path == b_unreadable:
                    raise PermissionError('Permission denied')
                return real_listdir(path)

            loader = self._make_loader()
            plugin_load_context = PluginLoadContext(
                plugin_type='action',
                legacy_package_name='ansible.plugins.action',
            )
            path_contexts = [
                PluginPathContext(unreadable_dir, False),
                PluginPathContext(readable_dir, False),
            ]

            with (
                patch.object(loader, '_get_paths_with_context', return_value=path_contexts),
                patch('ansible.plugins.loader.os.listdir', side_effect=fake_listdir),
                patch('ansible.plugins.loader.display.warning') as mock_warning,
            ):
                result = loader._find_plugin_legacy('target_plugin', plugin_load_context)

            self.assertTrue(result.resolved)
            self.assertEqual(result.plugin_resolved_path, plugin_path)
            self.assertNotIn(unreadable_dir, loader._searched_paths)
            self.assertIn(readable_dir, loader._searched_paths)
            mock_warning.assert_called_once()
            self.assertIn('Error accessing plugin paths', mock_warning.call_args.args[0])
            self.assertIn('Permission denied', mock_warning.call_args.args[0])

    def test_readable_then_unreadable_then_readable_resolves_third(self) -> None:
        real_listdir = os.listdir
        with tempfile.TemporaryDirectory() as tmpdir:
            first_dir = os.path.join(tmpdir, 'first')
            unreadable_dir = os.path.join(tmpdir, 'unreadable')
            third_dir = os.path.join(tmpdir, 'third')
            os.mkdir(first_dir)
            os.mkdir(unreadable_dir)
            os.mkdir(third_dir)

            other_path = os.path.join(first_dir, 'other_plugin.py')
            with open(other_path, 'w', encoding='utf-8') as f:
                f.write('')

            plugin_path = os.path.join(third_dir, 'target_plugin.py')
            with open(plugin_path, 'w', encoding='utf-8') as f:
                f.write('')

            b_unreadable = to_bytes(unreadable_dir)

            def fake_listdir(path: bytes) -> list[bytes]:
                if path == b_unreadable:
                    raise PermissionError('Permission denied')
                return real_listdir(path)

            loader = self._make_loader()
            plugin_load_context = PluginLoadContext(
                plugin_type='action',
                legacy_package_name='ansible.plugins.action',
            )
            path_contexts = [
                PluginPathContext(first_dir, False),
                PluginPathContext(unreadable_dir, False),
                PluginPathContext(third_dir, False),
            ]

            with (
                patch.object(loader, '_get_paths_with_context', return_value=path_contexts),
                patch('ansible.plugins.loader.os.listdir', side_effect=fake_listdir),
                patch('ansible.plugins.loader.display.warning') as mock_warning,
            ):
                result = loader._find_plugin_legacy('target_plugin', plugin_load_context)

            self.assertTrue(result.resolved)
            self.assertEqual(result.plugin_resolved_path, plugin_path)
            self.assertIn(first_dir, loader._searched_paths)
            self.assertNotIn(unreadable_dir, loader._searched_paths)
            self.assertIn(third_dir, loader._searched_paths)
            mock_warning.assert_called_once()
            self.assertIn('Error accessing plugin paths', mock_warning.call_args.args[0])
            self.assertIn('Permission denied', mock_warning.call_args.args[0])

    def test_only_unreadable_dir_returns_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            unreadable_dir = os.path.join(tmpdir, 'unreadable')
            os.mkdir(unreadable_dir)

            loader = self._make_loader()
            plugin_load_context = PluginLoadContext(
                plugin_type='action',
                legacy_package_name='ansible.plugins.action',
            )
            path_contexts = [PluginPathContext(unreadable_dir, False)]

            with (
                patch.object(loader, '_get_paths_with_context', return_value=path_contexts),
                patch('ansible.plugins.loader.os.listdir', side_effect=OSError('Access denied')),
                patch('ansible.plugins.loader.display.warning') as mock_warning,
            ):
                result = loader._find_plugin_legacy('target_plugin', plugin_load_context)

            self.assertFalse(result.resolved)
            self.assertNotIn(unreadable_dir, loader._searched_paths)
            mock_warning.assert_called_once()
            self.assertIn('Error accessing plugin paths', mock_warning.call_args.args[0])
            self.assertIn('Access denied', mock_warning.call_args.args[0])
