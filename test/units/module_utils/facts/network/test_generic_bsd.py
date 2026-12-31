# -*- coding: utf-8 -*-
# Copyright: Contributors to the Ansible project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import annotations

import pytest

from ansible.module_utils.facts.network import generic_bsd


def mock_get_bin_path(command):
    cmds = {
        'ifconfig': 'fake/ifconfig',
        'route': 'fake/route',
    }
    return cmds.get(command, None)


NETBSD_IFCONFIG_A_OUT_7_1 = r"""
lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 33624
        inet 127.0.0.1 netmask 0xff000000
        inet6 ::1 prefixlen 128
        inet6 fe80::1%lo0 prefixlen 64 scopeid 0x1
re0: flags=8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
        capabilities=3f80<TSO4,IP4CSUM_Rx,IP4CSUM_Tx,TCP4CSUM_Rx,TCP4CSUM_Tx>
        capabilities=3f80<UDP4CSUM_Rx,UDP4CSUM_Tx>
        enabled=0
        ec_capabilities=3<VLAN_MTU,VLAN_HWTAGGING>
        ec_enabled=0
        address: 52:54:00:63:55:af
        media: Ethernet autoselect (100baseTX full-duplex)
        status: active
        inet 192.168.122.205 netmask 0xffffff00 broadcast 192.168.122.255
        inet6 fe80::5054:ff:fe63:55af%re0 prefixlen 64 scopeid 0x2
        inet6 2001:db8:cafe:da1:5054:ff:fe63:55af prefixlen 64
"""

NETBSD_IFCONFIG_A_OUT_POST_7_1 = r"""
lo0: flags=0x8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 33624
        inet 127.0.0.1/8 flags 0x0
        inet6 ::1/128 flags 0x20<NODAD>
        inet6 fe80::1%lo0/64 flags 0x0 scopeid 0x1
re0: flags=0x8843<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> mtu 1500
        capabilities=3f80<TSO4,IP4CSUM_Rx,IP4CSUM_Tx,TCP4CSUM_Rx,TCP4CSUM_Tx>
        capabilities=3f80<UDP4CSUM_Rx,UDP4CSUM_Tx>
        enabled=0
        ec_capabilities=3<VLAN_MTU,VLAN_HWTAGGING>
        ec_enabled=0
        address: 52:54:00:63:55:af
        media: Ethernet autoselect (100baseTX full-duplex)
        status: active
        inet 192.168.122.205/24 broadcast 192.168.122.255 flags 0x0
        inet6 fe80::5054:ff:fe63:55af%re0/64 flags 0x0 scopeid 0x2
        inet6 2001:db8:cafe:da1:5054:ff:fe63:55af/64 flags 0x0
"""

NETBSD_EXPECTED = {'all_ipv4_addresses': ['192.168.122.205'],
                   'all_ipv6_addresses': ['fe80::5054:ff:fe63:55af%re0',
                                          '2001:db8:cafe:da1:5054:ff:fe63:55af'],
                   'default_ipv4': {},
                   'default_ipv6': {},
                   'interfaces': ['lo0', 're0'],
                   'lo0': {'device': 'lo0',
                           'flags': ['UP', 'LOOPBACK', 'RUNNING', 'MULTICAST'],
                           'ipv4': [{'address': '127.0.0.1',
                                     'broadcast': '127.255.255.255',
                                     'netmask': '255.0.0.0',
                                     'network': '127.0.0.0'}],
                           'ipv6': [{'address': '::1', 'prefix': '128'},
                                    {'address': 'fe80::1%lo0', 'prefix': '64', 'scope': '0x1'}],
                           'macaddress': 'unknown',
                           'mtu': '33624',
                           'type': 'loopback'},
                   're0': {'device': 're0',
                           'flags': ['UP', 'BROADCAST', 'RUNNING', 'SIMPLEX', 'MULTICAST'],
                           'ipv4': [{'address': '192.168.122.205',
                                     'broadcast': '192.168.122.255',
                                     'netmask': '255.255.255.0',
                                     'network': '192.168.122.0'}],
                           'ipv6': [{'address': 'fe80::5054:ff:fe63:55af%re0',
                                     'prefix': '64',
                                     'scope': '0x2'},
                                    {'address': '2001:db8:cafe:da1:5054:ff:fe63:55af',
                                     'prefix': '64'}],
                           'macaddress': 'unknown',
                           'media': 'Ethernet',
                           'media_options': [],
                           'media_select': 'autoselect',
                           'media_type': '100baseTX',
                           'mtu': '1500',
                           'status': 'active',
                           'type': 'ether'}}


@pytest.mark.parametrize(
    ("test_input", "expected"),
    [
        pytest.param(
            {
                "mock_run_command": [
                    (0, "Foo", ""),
                    (0, "Foo", ""),
                    (0, NETBSD_IFCONFIG_A_OUT_7_1, ""),
                ],
            },
            NETBSD_EXPECTED,
            id="old-ifconfig",
        ),
        pytest.param(
            {
                "mock_run_command": [
                    (0, "Foo", ""),
                    (0, "Foo", ""),
                    (0, NETBSD_IFCONFIG_A_OUT_POST_7_1, ""),
                ],
            },
            NETBSD_EXPECTED,
            id="post-7-1-ifconfig",
        ),
    ],
)
def test_generic_bsd_ifconfig(mocker, test_input, expected):
    module = mocker.MagicMock()
    mocker.patch.object(module, "get_bin_path", side_effect=mock_get_bin_path)
    mocker.patch.object(
        module, "run_command", side_effect=test_input["mock_run_command"]
    )

    bsd_net = generic_bsd.GenericBsdIfconfigNetwork(module)
    res = bsd_net.populate()
    assert res == expected


def test_compare_old_new_ifconfig(mocker):
    old_ifconfig_module = mocker.MagicMock()
    mocker.patch.object(old_ifconfig_module, "get_bin_path", side_effect=mock_get_bin_path)
    mocker.patch.object(
        old_ifconfig_module,
        "run_command",
        side_effect=[
            (0, "Foo", ""),
            (0, "Foo", ""),
            (0, NETBSD_IFCONFIG_A_OUT_7_1, ""),
        ],
    )
    old_bsd_net = generic_bsd.GenericBsdIfconfigNetwork(old_ifconfig_module)
    old_res = old_bsd_net.populate()

    new_ifconfig_module = mocker.MagicMock()
    mocker.patch.object(new_ifconfig_module, "get_bin_path", side_effect=mock_get_bin_path)
    mocker.patch.object(
        new_ifconfig_module,
        "run_command",
        side_effect=[
            (0, "Foo", ""),
            (0, "Foo", ""),
            (0, NETBSD_IFCONFIG_A_OUT_POST_7_1, ""),
        ],
    )
    new_bsd_net = generic_bsd.GenericBsdIfconfigNetwork(new_ifconfig_module)
    new_res = new_bsd_net.populate()
    assert old_res == new_res


@pytest.mark.parametrize(
    ("test_input", "expected"),
    [
        pytest.param(
            "inet 192.168.7.113 netmask 0xffffff00 broadcast 192.168.7.255",
            (
                {
                    'ipv4': [
                        {
                            'address': '192.168.7.113',
                            'netmask': '255.255.255.0',
                            'network': '192.168.7.0',
                            'broadcast': '192.168.7.255',
                        }
                    ]
                },
                {'all_ipv4_addresses': ['192.168.7.113']},
            ),
            id="ifconfig-output-1",
        ),
        pytest.param(
            "inet 10.109.188.206 --> 10.109.188.206 netmask 0xffffe000",
            (
                {
                    'ipv4': [
                        {
                            'address': '10.109.188.206',
                            'netmask': '255.255.224.0',
                            'network': '10.109.160.0',
                            'broadcast': '10.109.191.255',
                        }
                    ]
                },
                {'all_ipv4_addresses': ['10.109.188.206']},
            ),
            id="ifconfig-output-2",
        ),
    ],
)
def test_ensure_correct_netmask_parsing(test_input, expected):
    n = generic_bsd.GenericBsdIfconfigNetwork(None)
    words = test_input.split()
    current_if = {"ipv4": []}
    ips = {"all_ipv4_addresses": []}
    n.parse_inet_line(words, current_if, ips)
    assert current_if == expected[0]
    assert ips == expected[1]


FREEBSD_ROUTE_GET_INET6_DEFAULT = """   route to: ::
destination: ::
       mask: ::
    gateway: fe80::1%em0
        fib: 0
  interface: em0
      flags: <UP,GATEWAY,DONE,STATIC>
"""

# an interface with privacy extensions enabled has a link-local address, a stable
# autoconfigured address and a rotating temporary address, in that order
FREEBSD_IFCONFIG_PRIVACY_EXTENSIONS = r"""
em0: flags=8863<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> metric 0 mtu 1500
        ether 00:1c:42:a1:b2:c3
        inet 192.0.2.32 netmask 0xffffff00 broadcast 192.0.2.255
        inet6 fe80::21c:42ff:fea1:b2c3%em0 prefixlen 64 scopeid 0x1
        inet6 2001:db8::21c:42ff:fea1:b2c3 prefixlen 64 autoconf
        inet6 2001:db8::9f2a:7c11:3e5d:88a1 prefixlen 64 autoconf temporary
        media: Ethernet autoselect (1000baseT <full-duplex>)
        status: active
"""

FREEBSD_IFCONFIG_LINK_LOCAL_ONLY = r"""
em0: flags=8863<UP,BROADCAST,RUNNING,SIMPLEX,MULTICAST> metric 0 mtu 1500
        ether 00:1c:42:a1:b2:c3
        inet 192.0.2.32 netmask 0xffffff00 broadcast 192.0.2.255
        inet6 fe80::21c:42ff:fea1:b2c3%em0 prefixlen 64 scopeid 0x1
        media: Ethernet autoselect (1000baseT <full-duplex>)
        status: active
"""


def _populate(mocker, ifconfig_out, route6_out):
    module = mocker.MagicMock()
    mocker.patch.object(module, "get_bin_path", side_effect=mock_get_bin_path)
    mocker.patch.object(
        module,
        "run_command",
        side_effect=[
            (0, "Foo", ""),
            (0, route6_out, ""),
            (0, ifconfig_out, ""),
        ],
    )
    return generic_bsd.GenericBsdIfconfigNetwork(module).populate()


def test_default_ipv6_skips_link_local_address(mocker):
    """The default IPv6 address must be routable off-link, not the link-local listed first."""
    res = _populate(mocker, FREEBSD_IFCONFIG_PRIVACY_EXTENSIONS, FREEBSD_ROUTE_GET_INET6_DEFAULT)

    assert res['default_ipv6']['address'] == '2001:db8::21c:42ff:fea1:b2c3'
    assert res['default_ipv6']['interface'] == 'em0'
    assert res['default_ipv6']['prefix'] == '64'


def test_default_ipv6_selection_preserves_interface_address_order(mocker):
    """Choosing a routable default must not reorder the addresses reported for the interface."""
    res = _populate(mocker, FREEBSD_IFCONFIG_PRIVACY_EXTENSIONS, FREEBSD_ROUTE_GET_INET6_DEFAULT)

    assert [addr['address'] for addr in res['em0']['ipv6']] == [
        'fe80::21c:42ff:fea1:b2c3%em0',
        '2001:db8::21c:42ff:fea1:b2c3',
        '2001:db8::9f2a:7c11:3e5d:88a1',
    ]
    assert res['all_ipv6_addresses'] == [
        'fe80::21c:42ff:fea1:b2c3%em0',
        '2001:db8::21c:42ff:fea1:b2c3',
        '2001:db8::9f2a:7c11:3e5d:88a1',
    ]


def test_default_ipv6_falls_back_to_link_local(mocker):
    """An interface with only a link-local address still reports it as the default."""
    res = _populate(mocker, FREEBSD_IFCONFIG_LINK_LOCAL_ONLY, FREEBSD_ROUTE_GET_INET6_DEFAULT)

    assert res['default_ipv6']['address'] == 'fe80::21c:42ff:fea1:b2c3%em0'


def test_default_ipv6_honors_address_reported_by_route(mocker):
    """When route reports the source address, it wins even if it is link-local."""
    route_out = FREEBSD_ROUTE_GET_INET6_DEFAULT + 'if address: fe80::21c:42ff:fea1:b2c3%em0\n'
    res = _populate(mocker, FREEBSD_IFCONFIG_PRIVACY_EXTENSIONS, route_out)

    assert res['default_ipv6']['address'] == 'fe80::21c:42ff:fea1:b2c3%em0'


def test_default_ipv4_is_not_filtered(mocker):
    """The link-local preference applies to IPv6 only."""
    res = _populate(mocker, FREEBSD_IFCONFIG_PRIVACY_EXTENSIONS, FREEBSD_ROUTE_GET_INET6_DEFAULT)

    assert res['em0']['ipv4'][0]['address'] == '192.0.2.32'


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ('fe80::1%lo0', True),
        ('fe80::21c:42ff:fea1:b2c3', True),
        ('febf::1', True),
        ('2001:db8::1', False),
        ('::1', False),
        ('169.254.1.1', True),
        ('192.0.2.1', False),
        ('not-an-address', False),
        ('', False),
    ],
)
def test_is_link_local(address, expected):
    assert generic_bsd._is_link_local(address) is expected
