#!/usr/bin/env bash

set -eux

# the cache plugin is the test, it fails the run when run_once variable data is shared between hosts
export ANSIBLE_CACHE_PLUGIN=xros_host
export ANSIBLE_CACHE_PLUGINS="${PWD}/cache_plugins"

ansible-playbook -i inventory run_once_variables.yml "$@"
