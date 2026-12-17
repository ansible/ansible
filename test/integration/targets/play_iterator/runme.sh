#!/usr/bin/env bash

set -eux

ansible-playbook playbook.yml --start-at-task 'task 2' "$@"

ansible-playbook playbook.yml --start-at-task 'task 2' \
    --extra-vars 'setup="{{ True }}" spec="test"' "$@" | tee out.txt

grep "TASK \[Gathering Facts\]" out.txt
grep "TASK \[Validating arguments against arg spec test\]" out.txt
grep "TASK \[task 2\]" out.txt

# A --start-at-task name that matches no task must exit non-zero (#87951)
if ansible-playbook playbook.yml --start-at-task 'nonexistent task' "$@" > start_at_task_no_match.txt 2>&1; then
    echo "expected a non-zero exit code when --start-at-task matches no task"
    cat start_at_task_no_match.txt
    exit 1
fi
grep 'No matching task "nonexistent task" found' start_at_task_no_match.txt
