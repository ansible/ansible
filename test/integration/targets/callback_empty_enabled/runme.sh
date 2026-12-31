#!/usr/bin/env bash

set -eux -o pipefail

export ANSIBLE_FORCE_COLOR=0
export ANSIBLE_NOCOLOR=1

# Empty env values used to crash with "A non-empty plugin name is required."
ANSIBLE_CALLBACKS_ENABLED='' ansible localhost -c local -m ping 2>"${OUTPUT_DIR}/adhoc.err" | tee "${OUTPUT_DIR}/adhoc.out"
grep -F 'Skipping empty callback plugin name.' "${OUTPUT_DIR}/adhoc.err"
grep -F 'SUCCESS' "${OUTPUT_DIR}/adhoc.out"

ANSIBLE_CALLBACKS_ENABLED='' ansible-playbook ping.yml 2>"${OUTPUT_DIR}/playbook.err" | tee "${OUTPUT_DIR}/playbook.out"
grep -F 'Skipping empty callback plugin name.' "${OUTPUT_DIR}/playbook.err"
grep -F 'ok=1' "${OUTPUT_DIR}/playbook.out"
