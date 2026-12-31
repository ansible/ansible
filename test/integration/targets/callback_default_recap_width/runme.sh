#!/usr/bin/env bash

set -eux

source virtualenv.sh

pip install pexpect==4.9.0

python test_recap_width.py "$@"
