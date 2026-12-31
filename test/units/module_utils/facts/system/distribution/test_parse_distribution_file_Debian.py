# -*- coding: utf-8 -*-
# Copyright: (c) 2026 Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import pytest

from ansible.module_utils.facts.system.distribution import DistributionFiles


@pytest.mark.parametrize(
    ('ubuntu_codename_line', 'expected_ubuntu_codename'),
    (
        ('UBUNTU_CODENAME=noble\n', 'noble'),
        ('UBUNTU_CODENAME="noble"\n', 'noble'),
        ("UBUNTU_CODENAME='noble'\n", 'noble'),
        ('UBUNTU_CODENAME="noble', 'noble'),
        ('UBUNTU_CODENAME=\n', None),
        ('UBUNTU_CODENAME=""\n', None),
        ("UBUNTU_CODENAME=''\n", None),
        ('UBUNTU_CODENAME="   "\n', None),
        ('# UBUNTU_CODENAME=noble\n', None),
        ('OTHER_UBUNTU_CODENAME=noble\n', None),
        ('', None),
    ),
)
def test_parse_distribution_file_debian_linux_mint_ubuntu_codename(mock_module, ubuntu_codename_line, expected_ubuntu_codename):
    data = (
        'NAME="Linux Mint"\n'
        'VERSION="22.1 (Xia)"\n'
        'ID=linuxmint\n'
        'ID_LIKE="ubuntu debian"\n'
        'VERSION_ID="22.1"\n'
        'VERSION_CODENAME=xia\n'
        f'{ubuntu_codename_line}'
    )

    expected_facts = {
        'distribution': 'Linux Mint',
        'distribution_version': '22.1',
        'distribution_major_version': '22',
    }
    if expected_ubuntu_codename is not None:
        expected_facts['distribution_ubuntu_codename'] = expected_ubuntu_codename

    distribution = DistributionFiles(module=mock_module)
    parsed, facts = distribution.parse_distribution_file_Debian('Debian', data, '/etc/os-release', {})
    assert parsed is True
    assert facts == expected_facts


@pytest.mark.parametrize(
    ('data', 'expected_distribution'),
    (
        (
            'PRETTY_NAME="LMDE 6 (faye)"\n'
            'NAME="LMDE"\n'
            'VERSION_ID="6"\n'
            'VERSION="6 (faye)"\n'
            'VERSION_CODENAME=faye\n'
            'ID=linuxmint\n'
            'ID_LIKE=debian\n'
            'DEBIAN_CODENAME=bookworm\n',
            'Linux Mint Debian Edition',
        ),
        (
            'NAME="Ubuntu"\n'
            'VERSION="24.04.1 LTS (Noble Numbat)"\n'
            'ID=ubuntu\n'
            'ID_LIKE=debian\n'
            'VERSION_ID="24.04"\n'
            'VERSION_CODENAME=noble\n'
            'UBUNTU_CODENAME=noble\n',
            'Ubuntu',
        ),
        (
            'PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\n'
            'NAME="Debian GNU/Linux"\n'
            'VERSION_ID="12"\n'
            'VERSION="12 (bookworm)"\n'
            'VERSION_CODENAME=bookworm\n'
            'ID=debian\n',
            'Debian',
        ),
    ),
)
def test_parse_distribution_file_debian_non_mint_no_ubuntu_codename(mock_module, mocker, data, expected_distribution):
    mocker.patch('ansible.module_utils.facts.system.distribution.get_file_lines', return_value=['12.0'])
    distribution = DistributionFiles(module=mock_module)
    parsed, facts = distribution.parse_distribution_file_Debian('Debian', data, '/etc/os-release', {'distribution_release': 'bookworm'})
    assert parsed is True
    assert facts['distribution'] == expected_distribution
    assert 'distribution_ubuntu_codename' not in facts
