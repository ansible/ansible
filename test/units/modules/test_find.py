# Copyright (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import errno
import os
import stat
import typing as t

from pathlib import Path
from unittest.mock import patch

import pytest

from ansible.module_utils.basic import AnsibleModule
from ansible.modules import find

from .utils import AnsibleExitJson, exit_json, fail_json


class _FakeStat:
    def __init__(self, real_stat: os.stat_result, st_dev: int) -> None:
        self._real = real_stat
        self.st_dev = st_dev

    def __getattr__(self, name: str) -> t.Any:
        return getattr(self._real, name)


def _run_find(
    set_module_args: t.Callable[[dict[str, t.Any] | None], None],
    module_args: dict[str, t.Any],
    device_overrides: t.Mapping[str, int] | None = None,
    lstat_overrides: t.Mapping[str, int] | None = None,
    stat_errors: t.Mapping[str, OSError] | None = None,
) -> dict[str, t.Any]:
    real_stat = os.stat
    real_lstat = os.lstat
    device_map = {os.path.normpath(path_key): device_id for path_key, device_id in (device_overrides or {}).items()}
    lstat_map = {os.path.normpath(path_key): device_id for path_key, device_id in (lstat_overrides or {}).items()}
    error_map = {os.path.normpath(path_key): error for path_key, error in (stat_errors or {}).items()}

    def _resolve(normalized_path: str) -> str:
        current_path = normalized_path
        for _step in range(16):
            current_stat = real_lstat(current_path)
            if not stat.S_ISLNK(current_stat.st_mode):
                return current_path
            link_target = os.readlink(current_path)
            current_path = os.path.normpath(
                link_target if os.path.isabs(link_target) else os.path.join(os.path.dirname(current_path), link_target)
            )
        return current_path

    def fake_stat(path: t.Any, *positional_args: t.Any, **keyword_args: t.Any) -> t.Any:
        normalized_path = os.path.normpath(os.fspath(path))
        if normalized_path in error_map:
            raise error_map[normalized_path]
        stat_result = real_stat(path, *positional_args, **keyword_args)
        if normalized_path in device_map:
            return _FakeStat(stat_result, device_map[normalized_path])
        resolved_path = _resolve(normalized_path)
        if resolved_path in device_map:
            return _FakeStat(stat_result, device_map[resolved_path])
        return stat_result

    def fake_lstat(path: t.Any, *positional_args: t.Any, **keyword_args: t.Any) -> t.Any:
        normalized_path = os.path.normpath(os.fspath(path))
        if normalized_path in error_map:
            raise error_map[normalized_path]
        stat_result = real_lstat(path, *positional_args, **keyword_args)
        if normalized_path in lstat_map:
            return _FakeStat(stat_result, lstat_map[normalized_path])
        if normalized_path in device_map and not stat.S_ISLNK(stat_result.st_mode):
            return _FakeStat(stat_result, device_map[normalized_path])
        return stat_result

    set_module_args(module_args)
    with (
        patch.multiple(AnsibleModule, exit_json=exit_json, fail_json=fail_json),
        patch.object(find.os, 'stat', side_effect=fake_stat),
        patch.object(find.os, 'lstat', side_effect=fake_lstat),
    ):
        with pytest.raises(AnsibleExitJson) as exit_info:
            find.main()
    return exit_info.value.args[0]


def _make_tree(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    root = tmp_path / 'root'
    local_dir = root / 'local'
    mount_dir = root / 'mount'
    mount_nested = mount_dir / 'nested'
    local_dir.mkdir(parents=True)
    mount_nested.mkdir(parents=True)
    (local_dir / 'local.txt').write_text('local\n', encoding='utf-8')
    (mount_dir / 'mounted.txt').write_text('mounted\n', encoding='utf-8')
    (mount_nested / 'nested.txt').write_text('nested\n', encoding='utf-8')
    return root, local_dir, mount_dir, mount_nested


def test_single_filesystem_false_crosses_filesystem(tmp_path: Path, set_module_args: t.Any) -> None:
    root, local_dir, mount_dir, mount_nested = _make_tree(tmp_path)
    devices = {
        str(root): 100,
        str(local_dir): 100,
        str(mount_dir): 200,
        str(mount_nested): 200,
    }
    result = _run_find(set_module_args, {'paths': [str(root)], 'recurse': True}, device_overrides=devices)
    paths = sorted(entry['path'] for entry in result['files'])
    assert paths == sorted([
        str(local_dir / 'local.txt'),
        str(mount_dir / 'mounted.txt'),
        str(mount_nested / 'nested.txt'),
    ])


def test_single_filesystem_true_skips_mountpoint_descent_for_files(tmp_path: Path, set_module_args: t.Any) -> None:
    root, local_dir, mount_dir, mount_nested = _make_tree(tmp_path)
    devices = {
        str(root): 100,
        str(local_dir): 100,
        str(mount_dir): 200,
        str(mount_nested): 200,
    }
    result_cross = _run_find(
        set_module_args,
        {'paths': [str(root)], 'recurse': True, 'single_filesystem': False},
        device_overrides=devices,
    )
    result_single = _run_find(
        set_module_args,
        {'paths': [str(root)], 'recurse': True, 'single_filesystem': True},
        device_overrides=devices,
    )
    assert [entry['path'] for entry in result_single['files']] == [str(local_dir / 'local.txt')]
    assert result_single['examined'] < result_cross['examined']


def test_single_filesystem_true_evaluates_mountpoint_dir_like_posix_xdev(tmp_path: Path, set_module_args: t.Any) -> None:
    root, local_dir, mount_dir, mount_nested = _make_tree(tmp_path)
    devices = {
        str(root): 100,
        str(local_dir): 100,
        str(mount_dir): 200,
        str(mount_nested): 200,
    }
    result = _run_find(
        set_module_args,
        {'paths': [str(root)], 'recurse': True, 'file_type': 'directory', 'single_filesystem': True},
        device_overrides=devices,
    )
    paths = sorted(entry['path'] for entry in result['files'])
    assert paths == sorted([str(local_dir), str(mount_dir)])


def test_single_filesystem_with_follow_skips_cross_filesystem_symlink_only(tmp_path: Path, set_module_args: t.Any) -> None:
    root = tmp_path / 'root'
    same_target = tmp_path / 'same_target'
    other_target = tmp_path / 'other_target'
    root.mkdir()
    same_target.mkdir()
    other_target.mkdir()
    (same_target / 'same.txt').write_text('ok\n', encoding='utf-8')
    (other_target / 'other.txt').write_text('skip\n', encoding='utf-8')
    link_same = root / 'link_same'
    link_other = root / 'link_other'
    link_same.symlink_to(same_target)
    link_other.symlink_to(other_target)

    devices = {
        str(root): 100,
        str(same_target): 100,
        str(other_target): 200,
    }
    lstat_devices = {
        str(link_same): 100,
        str(link_other): 100,
    }
    result = _run_find(
        set_module_args,
        {'paths': [str(root)], 'recurse': True, 'follow': True, 'single_filesystem': True},
        device_overrides=devices,
        lstat_overrides=lstat_devices,
    )
    assert [entry['path'] for entry in result['files']] == [str(link_same / 'same.txt')]


def test_single_filesystem_multiple_paths_use_independent_root_device(tmp_path: Path, set_module_args: t.Any) -> None:
    root, local_dir, mount_dir, mount_nested = _make_tree(tmp_path)
    devices = {
        str(root): 100,
        str(local_dir): 100,
        str(mount_dir): 200,
        str(mount_nested): 200,
    }
    result = _run_find(
        set_module_args,
        {'paths': [str(root), str(mount_dir)], 'recurse': True, 'single_filesystem': True},
        device_overrides=devices,
    )
    paths = sorted(entry['path'] for entry in result['files'])
    assert paths == sorted([
        str(local_dir / 'local.txt'),
        str(mount_dir / 'mounted.txt'),
        str(mount_nested / 'nested.txt'),
    ])


def test_single_filesystem_symlink_search_root_uses_target_device(tmp_path: Path, set_module_args: t.Any) -> None:
    target = tmp_path / 'target'
    subdir = target / 'subdir'
    subdir.mkdir(parents=True)
    (subdir / 'inside.txt').write_text('ok\n', encoding='utf-8')
    root_link = tmp_path / 'root_link'
    root_link.symlink_to(target)

    devices = {
        str(target): 200,
        str(subdir): 200,
        str(root_link / 'subdir'): 200,
    }
    lstat_devices = {
        str(root_link): 100,
    }
    result = _run_find(
        set_module_args,
        {'paths': [str(root_link)], 'recurse': True, 'single_filesystem': True},
        device_overrides=devices,
        lstat_overrides=lstat_devices,
    )
    assert [entry['path'] for entry in result['files']] == [str(root_link / 'subdir' / 'inside.txt')]


def test_single_filesystem_combined_with_prune(tmp_path: Path, set_module_args: t.Any) -> None:
    root, local_dir, mount_dir, mount_nested = _make_tree(tmp_path)
    devices = {
        str(root): 100,
        str(local_dir): 100,
        str(mount_dir): 200,
        str(mount_nested): 200,
    }
    result = _run_find(
        set_module_args,
        {
            'paths': [str(root)],
            'recurse': True,
            'file_type': 'directory',
            'prune': [str(local_dir)],
            'single_filesystem': True,
        },
        device_overrides=devices,
    )
    assert [entry['path'] for entry in result['files']] == [str(mount_dir)]


def test_single_filesystem_stat_oserror_records_skipped_path(tmp_path: Path, set_module_args: t.Any) -> None:
    root, local_dir, mount_dir, _mount_nested = _make_tree(tmp_path)
    devices = {
        str(root): 100,
        str(local_dir): 100,
    }
    errors = {
        str(mount_dir): PermissionError(errno.EACCES, 'Permission denied', str(mount_dir)),
    }
    result = _run_find(
        set_module_args,
        {'paths': [str(root)], 'recurse': True, 'single_filesystem': True},
        device_overrides=devices,
        stat_errors=errors,
    )
    assert [entry['path'] for entry in result['files']] == [str(local_dir / 'local.txt')]
    assert str(mount_dir) in result['skipped_paths']
