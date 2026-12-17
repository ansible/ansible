# Copyright: Contributors to the Ansible project
# Simplified BSD License (see licenses/simplified_bsd.txt or https://opensource.org/licenses/BSD-2-Clause)
"""
Utilities to create module/plugin argument specs from their documentation.

Example usage::

    # prep
    argspec = get_options_from_doc(doc.get('options', {}))
    restrictions = get_restrictions_from_doc(doc.get('restrictions', []))

    # do
    validated = validate_spec(argspec, restrictions, task_params)

    # error handling
    if validated.error_messages:
        raise ActionFail({
            'msg': 'Validation of arguments failed:\\n%s' % '\\n'.join(validated.error_messages),
            'argument_errors': validated.error_messages,
        })

    # get info
    final_params = validated.validated_parameters
    no_log_values = validated._no_log_values
    aliases = validated._aliases

Example of DOCUMENTATION with restrictions::

    options:
        ... option definitions, as usual ...
    notes:
        ...
    requirements:
        ...
    restrictions:
        # mutually_exclusive
        - description: You cannot use 'a' and 'b' at the same time
          exclusive: a, b
        - description: You cannot use 'c' and 'x' at the same time
          exclusive: c, x

        # required_together
        - description: 'a' and 'b' are required together
          together: a, b

        # required_one_of
        - description: at least one of a or b is required
          one_of: a, b

        # required_if
        - description: if x is set to y, a, b and c are required
          required: [a, b, c]
          if: x
          equals: y

        # required_by
        - description: b and c are required if x is set
          required: x
          by: [b, c]

Notes on behavior and limitations::

    The ``apply_defaults`` behavior for suboptions is inferred from the documentation:
    when any suboption documents a ``default`` or a ``fallback``, ``apply_defaults``
    is enabled on the parent option so that validation fills in the documented
    defaults. Since modules decide this in their own argument spec, the inferred
    behavior might diverge from the module's own validation.

    The ``any of`` variant of ``required_if`` (where any one of several parameters
    is sufficient) is not currently expressible with restrictions.
"""
from __future__ import annotations

from collections.abc import Sequence

from ansible.module_utils.common.arg_spec import ArgumentSpecValidator


ARGS_DOCS_KEYS = ("aliases", "choices", "default", "elements", "fallback", "no_log", "required", "type")

# documented restriction key -> ArgumentSpecValidator keyword
RESTRICTION_KEYS = {
    'exclusive': 'mutually_exclusive',
    'together': 'required_together',
    'one_of': 'required_one_of',
}


def _to_list(value, key):
    """ normalize a documented restriction value into a list """
    if isinstance(value, str):
        return [item.strip() for item in value.split(',') if item.strip()]

    if not isinstance(value, Sequence):
        raise TypeError("restriction '%s' must be a string or a list" % key)

    return list(value)


def option_to_spec(option, deprecate=None) -> dict:
    """ convert from doc option entry to spec arg definition """

    # use known common keys to copy data
    spec = {name: option[name] for name in ARGS_DOCS_KEYS if name in option}

    if isinstance(spec.get('choices'), dict):
        # choices can be documented as a mapping of choice to the description of that choice
        spec['choices'] = list(spec['choices'])

    # handle suboptions
    if "suboptions" in option:
        suboptions = option["suboptions"] or {}
        spec["options"] = get_options_from_doc(suboptions, deprecate)

        if any("default" in sub or "fallback" in sub for sub in spec["options"].values()):
            spec["apply_defaults"] = True

    # Use passed-in function to handle deprecations
    if deprecate is not None and 'deprecated' in option:
        deprecate(**option['deprecated'])

    return spec


def restriction_to_spec(r):
    """ read documented restriction, return the spec keyword it maps to and its value """

    if not isinstance(r, dict):
        raise TypeError('restrictions entries must be dictionaries')

    if 'required' in r:
        if 'by' in r:
            return 'required_by', {r['required']: _to_list(r['by'], 'by')}

        if 'if' in r:
            if 'equals' not in r:
                raise TypeError("restriction with 'if' must also provide 'equals': %r" % (r,))

            return 'required_if', [r['if'], r['equals'], _to_list(r['required'], 'required')]

        raise TypeError("restriction with 'required' must also provide 'if' or 'by': %r" % (r,))

    for doc_key, spec_key in RESTRICTION_KEYS.items():
        if doc_key in r:
            rest = _to_list(r[doc_key], doc_key)

            if len(rest) < 2:
                raise TypeError("restriction '%s' must have multiple elements: %r" % (doc_key, r))

            return spec_key, rest

    raise TypeError(
        "unknown restriction, expected one of %s or a 'required' combination: %r" %
        (', '.join("'%s'" % k for k in RESTRICTION_KEYS), r)
    )


def add_options_from_doc(argspec, options, deprecate=None):
    """ Add option doc entries into argspec """
    for n, o in sorted(options.items()):
        argspec[n] = option_to_spec(o, deprecate)

    return argspec


def get_options_from_doc(options, deprecate=None):
    """ Create an argspec from documented options """
    return add_options_from_doc({}, options, deprecate)


def add_restrictions_from_doc(restrictions, restrict_args):
    """ Add documented restriction entries into the restriction keyword arguments """
    for r in restrictions:
        name, value = restriction_to_spec(r)

        # required_by is a single dict, the others are lists of lists
        if name == 'required_by':
            restrict_args.setdefault(name, {}).update(value)
        else:
            restrict_args.setdefault(name, []).append(value)

    return restrict_args


def get_restrictions_from_doc(restrictions):
    """ Create ArgumentSpecValidator restriction keyword arguments from documented restrictions """
    return add_restrictions_from_doc(restrictions or [], {})


def validate_spec(spec, restrictions, task_args):
    """ Validate task arguments against the given argspec and restrictions """
    validator = ArgumentSpecValidator(spec, **restrictions)
    return validator.validate(task_args)
