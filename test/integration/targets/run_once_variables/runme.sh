#!/usr/bin/env bash

set -eux

# the cache plugin is the test, it fails the run when run_once variable data is shared between hosts
export ANSIBLE_CACHE_PLUGIN=xros_host

ansible-playbook -i inventory run_once_variables.yml "$@"
