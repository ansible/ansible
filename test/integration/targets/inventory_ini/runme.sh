#!/usr/bin/env bash

set -eux

ansible-playbook -i inventory.ini test_types.yml "${@}"
ansible-playbook -v -i inventory.ini test_ansible_become.yml

ansible-inventory -v -i inventory.ini --list 2> out
test "$(grep -c 'SyntaxWarning' out)" -eq 0

# an extensionless copy of the ini inventory; the ini plugin historically parsed such files
cp inventory.ini inventory-plain
# a .toml copy of the ini inventory; the ini plugin never claims TOML files
cp inventory.ini inventory-copy.toml

# backwards compatibility (default): non-.ini sources are still parsed, with a deprecation warning
env -u ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT ANSIBLE_DEPRECATION_WARNINGS=true ansible-inventory -v -i inventory-plain --list >out 2>&1 || true
test "$(grep -c 'testhost' out)" -ne 0
test "$(grep -c 'strict_extension' out)" -ne 0
test "$(grep -c '2.26' out)" -ne 0

# explicitly disabled: parsed, and no deprecation warning
ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=false ANSIBLE_DEPRECATION_WARNINGS=true ansible-inventory -v -i inventory-plain --list >out 2>&1 || true
test "$(grep -c 'testhost' out)" -ne 0
test "$(grep -c 'strict_extension' out)" -eq 0

# strict mode: extensionless sources are rejected (stdout only, JSON has no 'testhost')
ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=true ansible-inventory -v -i inventory-plain --list >out 2>err || true
test "$(grep -c 'testhost' out)" -eq 0

# strict mode: .ini sources are accepted
ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=true ansible-inventory -v -i inventory.ini --list >out
test "$(grep -c 'testhost' out)" -ne 0

# extension matching is case insensitive, even in strict mode
cp inventory.ini inventory-UPPER.INI
ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=true ansible-inventory -v -i inventory-UPPER.INI --list >out
test "$(grep -c 'testhost' out)" -ne 0

# strict mode: TOML sources are still rejected
ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=true ansible-inventory -v -i inventory-copy.toml --list >out 2>err || true
test "$(grep -c 'testhost' out)" -eq 0

# the ini plugin never claims TOML sources, even when explicitly disabled
ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=false ansible-inventory -v -i inventory-copy.toml --list >out 2>err || true
test "$(grep -c 'testhost' out)" -eq 0

# the default global inventory path is accepted unconditionally, even in strict mode
mkdir -p /etc/ansible
[ -e /etc/ansible/hosts ] && cp /etc/ansible/hosts /etc/ansible/hosts.bak || true
cp inventory.ini /etc/ansible/hosts

# strict mode: default global inventory path accepted, no deprecation warning
ANSIBLE_INVENTORY=/etc/ansible/hosts ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT=true ANSIBLE_DEPRECATION_WARNINGS=true ansible-inventory --list >out 2>&1 || true
test "$(grep -c 'testhost' out)" -ne 0
test "$(grep -c 'strict_extension' out)" -eq 0

# default config: default global inventory path accepted, no deprecation warning
env -u ANSIBLE_INVENTORY_PLUGIN_INI_STRICT_EXT ANSIBLE_INVENTORY=/etc/ansible/hosts ANSIBLE_DEPRECATION_WARNINGS=true ansible-inventory --list >out 2>&1 || true
test "$(grep -c 'testhost' out)" -ne 0
test "$(grep -c 'strict_extension' out)" -eq 0

# restore previous global inventory
if [ -e /etc/ansible/hosts.bak ]; then
    mv /etc/ansible/hosts.bak /etc/ansible/hosts
else
    rm -f /etc/ansible/hosts
fi

rm -f inventory-plain inventory-copy.toml inventory-UPPER.INI err
