#!/usr/bin/env bash

set -eux -o pipefail

# controller-side validation built from module documentation
ansible-playbook argspec_docs.yml -i ../../inventory "$@"

# argument validation is enabled by default for action plugins that opt in
ansible-playbook normal.yml -i ../../inventory "$@"

# ... and can be disabled by configuration
ANSIBLE_VALIDATE_MODULE_ARGS=0 ansible-playbook normal_disabled.yml -i ../../inventory "$@"

# invocation injection honors INJECT_INVOCATION and never exposes documented no_log parameters
ANSIBLE_INJECT_INVOCATION=1 ansible-playbook invocation.yml -i ../../inventory -vvv "$@" > "${OUTPUT_DIR}/invocation-enabled.log" 2>&1

grep -q '"invocation"' "${OUTPUT_DIR}/invocation-enabled.log"
grep -q 'ALPHAVISIBLEVALUE' "${OUTPUT_DIR}/invocation-enabled.log"
[ "$(grep -c 'SUPERSECRETPASSWORDVALUE' "${OUTPUT_DIR}/invocation-enabled.log")" = "0" ]
[ "$(grep -c 'TASKNOLOGVISIBLEVALUE' "${OUTPUT_DIR}/invocation-enabled.log")" = "0" ]

# invocation injection is disabled when requested
ANSIBLE_INJECT_INVOCATION=0 ansible-playbook invocation.yml -i ../../inventory -vvv "$@" > "${OUTPUT_DIR}/invocation-disabled.log" 2>&1

grep -q 'ALPHAVISIBLEVALUE' "${OUTPUT_DIR}/invocation-disabled.log"
[ "$(grep -c '"invocation"' "${OUTPUT_DIR}/invocation-disabled.log")" = "0" ]
[ "$(grep -c 'SUPERSECRETPASSWORDVALUE' "${OUTPUT_DIR}/invocation-disabled.log")" = "0" ]
