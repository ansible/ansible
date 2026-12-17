#!/usr/bin/env bash

set -eux

# This effectively disables junit callback output by directing the output to
# a directory ansible-test will not look at.
#
# Since the failures in these tests are on the role arg spec validation and the
# name for those tasks is fixed (we cannot add "EXPECTED FAILURE" to the name),
# disabling the junit callback output is the easiest way to prevent these from
# showing up in test run output.
#
# Longer term, an option can be added to the junit callback allowing a custom
# regexp to be supplied rather than the hard coded "EXPECTED FAILURE".
export JUNIT_OUTPUT_DIR="${OUTPUT_DIR}"

# Various simple role scenarios
set -o pipefail
ansible-playbook test.yml -i ../../inventory "$@" | tee "${OUTPUT_DIR}/out.txt"
set +o pipefail
[ "$(grep -c "SECRET" "${OUTPUT_DIR}/out.txt")" = "0" ]
[ "$(grep -cF "\$REDACTED\$ \$REDACTED\$" "${OUTPUT_DIR}/out.txt")" = 1 ]

# More complex role test
ansible-playbook test_complex_role_fails.yml -i ../../inventory "$@"

# Test play level role will fail
set +e
ansible-playbook test_play_level_role_fails.yml -i ../../inventory "$@"
test $? -ne 0
set -e

# Test the validation task is tagged with 'always' by specifying an unused tag.
# The task is tagged with 'foo' but we use 'bar' in the call below and expect
# the validation task to run anyway since it is tagged 'always'.
ansible-playbook test_tags.yml -i ../../inventory "$@" --tags bar | grep "a : Validating arguments against arg spec 'main' - Main entry point for role A."

# Test that the validation task of a tagged role only runs when the role's tags
# are selected, mirroring the behavior of play level arg spec validation.
ansible-playbook test_role_tags.yml -i ../../inventory "$@" --tags mismatch > "${OUTPUT_DIR}/out_role_tags.txt" 2>&1
[ "$(grep -c "Validating arguments against arg spec" "${OUTPUT_DIR}/out_role_tags.txt")" = "0" ]

set +e
ansible-playbook test_role_tags.yml -i ../../inventory "$@" --tags role_level_tag > "${OUTPUT_DIR}/out_role_tags.txt" 2>&1
test $? -ne 0
set -e
grep "a : Validating arguments against arg spec 'main' - Main entry point for role A." "${OUTPUT_DIR}/out_role_tags.txt"
