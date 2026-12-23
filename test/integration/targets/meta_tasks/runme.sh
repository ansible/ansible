#!/usr/bin/env bash

set -eux

# test end_host meta task, with when conditional
for test_strategy in linear free; do
  out="$(ansible-playbook test_end_host.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  grep -q "META: end_host conditional evaluated to False, continuing execution for testhost" <<< "$out"
  grep -q "META: ending play for testhost2" <<< "$out"
  grep -q 'META: end_host conditional evaluated to False, continuing execution for testhost' <<< "$out"
  grep -q "play not ended for testhost" <<< "$out"
  grep -qv "play not ended for testhost2" <<< "$out"

  out="$(ansible-playbook test_end_host_fqcn.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  grep -q "META: end_host conditional evaluated to False, continuing execution for testhost" <<< "$out"
  grep -q "META: ending play for testhost2" <<< "$out"
  grep -q 'META: end_host conditional evaluated to False, continuing execution for testhost' <<< "$out"
  grep -q "play not ended for testhost" <<< "$out"
  grep -qv "play not ended for testhost2" <<< "$out"
done

# test end_host meta task, on all hosts
for test_strategy in linear free; do
  out="$(ansible-playbook test_end_host_all.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  grep -q "META: ending play for testhost" <<< "$out"
  grep -q "META: ending play for testhost2" <<< "$out"
  grep -qv "play not ended for testhost" <<< "$out"
  grep -qv "play not ended for testhost2" <<< "$out"

  out="$(ansible-playbook test_end_host_all_fqcn.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  grep -q "META: ending play for testhost" <<< "$out"
  grep -q "META: ending play for testhost2" <<< "$out"
  grep -qv "play not ended for testhost" <<< "$out"
  grep -qv "play not ended for testhost2" <<< "$out"
done

# test end_play meta task
for test_strategy in linear free; do
  # $@ omitted to avoid additional verbosity, which will line-break and indent the JSON output we need to check
  out="$(ansible-playbook test_end_play.yml -i inventory.yml -e test_strategy=$test_strategy -vv)"

  grep -q "skipping:.*end_play conditional evaluated to False, continuing play" <<< "$out"
  grep -q "META: ending play" <<< "$out"
  grep -qv 'Failed to end using end_play' <<< "$out"

  out="$(ansible-playbook test_end_play_fqcn.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  grep -q "META: ending play" <<< "$out"
  grep -qv 'Failed to end using end_play' <<< "$out"

  out="$(ansible-playbook test_end_play_serial_one.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  [ "$(grep -c "Testing end_play on host" <<< "$out" )" -eq 1 ]
  grep -q "META: ending play" <<< "$out"
  grep -qv 'Failed to end using end_play' <<< "$out"

  out="$(ansible-playbook test_end_play_multiple_plays.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  grep -q "META: ending play" <<< "$out"
  grep -q "Play 1" <<< "$out"
  grep -q "Play 2" <<< "$out"
  grep -qv 'Failed to end using end_play' <<< "$out"
done

# test end_batch meta task
for test_strategy in linear free; do
  out="$(ansible-playbook test_end_batch.yml -i inventory.yml -e test_strategy=$test_strategy -vv "$@")"

  [ "$(grep -c "Using end_batch" <<< "$out" )" -eq 2 ]
  [ "$(grep -c "META: ending batch" <<< "$out" )" -eq 2 ]
  grep -qv 'Failed to end_batch' <<< "$out"
done

# test that a per host meta task is reported for each host, and one that applies to all hosts for none
for test_strategy in linear free; do
  out="$(ANSIBLE_SHOW_PER_HOST_START=1 ansible-playbook test_report.yml -i inventory.yml -e test_strategy=$test_strategy "$@")"

  [ "$(grep -c "\[started TASK: meta (.*) on testhost\]" <<< "$out" )" -eq 3 ]
  [ "$(grep -c "\[started TASK: meta (.*) on testhost2\]" <<< "$out" )" -eq 3 ]
  [ "$(grep -c "^ok: \[testhost\]" <<< "$out" )" -eq 3 ]
  [ "$(grep -c "^ok: \[testhost2\]" <<< "$out" )" -eq 4 ]
  [ "$(grep -c "^skipping: \[testhost\]" <<< "$out" )" -eq 1 ]
  grep -q "RUNNING HANDLER \[reset the connection\]" <<< "$out"
done

# test that the linear strategy starts a meta task once, not once per host
out="$(ansible-playbook test_report.yml -i inventory.yml -e test_strategy=linear "$@")"

[ "$(grep -c "TASK \[flush handlers on all hosts\]" <<< "$out" )" -eq 1 ]
[ "$(grep -c "RUNNING HANDLER \[reset the connection\]" <<< "$out" )" -eq 1 ]
[ "$(grep -c "TASK \[end one host\]" <<< "$out" )" -eq 1 ]

# test refresh
ansible-playbook -i inventory_refresh.yml refresh.yml "$@"
ansible-playbook -i inventory_refresh.yml refresh_preserve_dynamic.yml "$@"

# test rc when end_host in the rescue section
ANSIBLE_FORCE_HANDLERS=0 ansible-playbook test_end_host_rescue_rc.yml

# test end_role meta task
for test_strategy in linear free; do
  out="$(ansible-playbook test_end_role.yml -i inventory.yml -e test_strategy=$test_strategy -e end_role_cond=1 -vv "$@")"

  grep -q "META: end_role conditional evaluated to False," <<< "$out"

  out="$(ansible-playbook test_end_role.yml -i inventory.yml -e test_strategy=$test_strategy -e end_role_cond=2 -vv "$@")"

  grep -q "META: ending role end_role_sample for testhost2" <<< "$out"
  # the debug task of the role and end_role, nothing for the implicit tasks
  [ "$(grep -c "^ok: \[testhost\]" <<< "$out" )" -eq 2 ]
done
