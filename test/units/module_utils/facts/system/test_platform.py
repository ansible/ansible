# Copyright: (c) 2027, Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import pytest

from ansible.module_utils.facts.system.platform import PlatformFactCollector


@pytest.mark.parametrize('machine', ['mips', 'mips64', 'mipsel', 'mips64el'])
@pytest.mark.parametrize(
    ('bits', 'byteorder', 'expected'),
    [
        ('32bit', 'big', 'mips'),
        ('32bit', 'little', 'mipsel'),
        ('64bit', 'big', 'mips64'),
        ('64bit', 'little', 'mips64el'),
    ],
)
def test_mips_userspace_architecture(machine: str, bits: str, byteorder: str, expected: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('platform.system', lambda: 'Linux')
    monkeypatch.setattr('platform.machine', lambda: machine)
    monkeypatch.setattr('platform.architecture', lambda: (bits, 'ELF'))
    monkeypatch.setattr('sys.byteorder', byteorder)

    facts = PlatformFactCollector().collect()

    assert facts['machine'] == machine
    assert facts['architecture'] == machine
    assert facts['userspace_bits'] == bits.removesuffix('bit')
    assert facts['userspace_architecture'] == expected


@pytest.mark.parametrize(
    ('machine', 'bits', 'architecture', 'userspace_architecture'),
    [
        ('x86_64', '32bit', 'x86_64', 'i386'),
        ('x86_64', '64bit', 'x86_64', 'x86_64'),
        ('i686', '32bit', 'i386', 'i386'),
        ('i86pc', '64bit', 'i386', 'x86_64'),
        ('aarch64', '64bit', 'aarch64', None),
        ('riscv64', '64bit', 'riscv64', None),
        ('mips64', '', 'mips64', None),
    ],
)
def test_platform_architecture_unchanged(
    machine: str, bits: str, architecture: str, userspace_architecture: str | None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr('platform.system', lambda: 'Linux')
    monkeypatch.setattr('platform.machine', lambda: machine)
    monkeypatch.setattr('platform.architecture', lambda: (bits, 'ELF'))

    facts = PlatformFactCollector().collect()

    assert facts['machine'] == machine
    assert facts['architecture'] == architecture
    assert facts['userspace_bits'] == bits.removesuffix('bit')
    if userspace_architecture is None:
        assert 'userspace_architecture' not in facts
    else:
        assert facts['userspace_architecture'] == userspace_architecture
