#!/usr/bin/env bash

set -eux

ansible-playbook parsing.yml -i ../../inventory "$@" -e "output_dir=${OUTPUT_DIR}"
ansible-playbook good_parsing.yml -i ../../inventory "$@"

# extra vars which cannot be parsed at all must fail instead of injecting a _raw_params variable
rc=0
out=$(ansible -m debug testhost -i ../../inventory -e 'bad var as string' 2>&1) || rc=$?
if [ "${rc}" -eq 0 ]; then
    echo 'extra vars with only unparsable data should have failed'
    exit 1
fi
grep -q 'Invalid extra vars data supplied' <<< "${out}"
grep -q 'key=value' <<< "${out}"

# and the failure must not be attributed to the parsing of the inventory
if grep -q 'Failed to parse inventory' <<< "${out}"; then
    echo 'extra vars error was incorrectly attributed to inventory parsing'
    exit 1
fi

# a _raw_params variable set explicitly is used, it is only reserved for the free-form data that could not be parsed
out=$(ansible -m debug -a 'var=_raw_params' testhost -i ../../inventory -e '_raw_params=explicit' 2>&1)
grep -q '"explicit"' <<< "${out}"

# but it is ambiguous when combined with free-form data, as that data overwrites the explicit value
rc=0
out=$(ansible -m debug testhost -i ../../inventory -e '_raw_params=explicit junk' 2>&1) || rc=$?
if [ "${rc}" -eq 0 ]; then
    echo 'extra vars combining the _raw_params name with free-form data should have failed'
    exit 1
fi
grep -q 'Invalid extra vars data supplied' <<< "${out}"

# the same ambiguity must be rejected even when other usable data is present
rc=0
out=$(ansible -m debug testhost -i ../../inventory -e 'valid=var _raw_params=explicit junk' 2>&1) || rc=$?
if [ "${rc}" -eq 0 ]; then
    echo 'extra vars combining the _raw_params name with free-form data should have failed'
    exit 1
fi
grep -q 'Invalid extra vars data supplied' <<< "${out}"

# partially unparsable extra vars must warn and still apply the data that could be parsed
out=$(ansible -m debug -a 'var=valid' testhost -i ../../inventory -e 'valid=var inkvalidstring' 2>&1)
grep -q 'Ignoring unparsable data' <<< "${out}"
grep -q '"valid": "var"' <<< "${out}"

# and the unparsable part must not end up in a _raw_params variable either
out=$(ansible -m assert -a 'that="_raw_params is not defined"' testhost -i ../../inventory -e 'valid=var inkvalidstring' 2>&1)
grep -q 'All assertions passed' <<< "${out}"

# whitespace only extra vars must warn instead of failing
out=$(ansible -m debug testhost -i ../../inventory -e ' ' 2>&1)
grep -q 'Ignoring empty extra vars' <<< "${out}"

# surrounding whitespace must not hide the format of the data supplied
out=$(ansible -m debug -a 'var=valid' testhost -i ../../inventory -e ' {"valid": "padded"} ' 2>&1)
grep -q '"valid": "padded"' <<< "${out}"

# but we can still create normally
ansible-playbook valid_extras.yml -i ../../inventory -e 'valid="as string"' "$@"
