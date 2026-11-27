#!/usr/bin/env bash

set -eux

# typo'd --check is parsed as '-c heck' (https://github.com/ansible/ansible/issues/79618)
for cmd in "ansible-playbook play.yml" "ansible testhost -m ping"; do
    if $cmd -i inventory -check "$@" > out.txt 2>&1; then
        echo "'$cmd -check' unexpectedly succeeded"
        exit 1
    fi
    grep 'Unknown connection plugin "heck". Did you mean to run --check?' out.txt
done

# other connection values are not validated up front, as plugins may still be loaded later (e.g. from roles)
ansible-playbook play.yml -i inventory -c local "$@"
ansible-playbook play.yml -i inventory -c not_loaded_yet "$@"
