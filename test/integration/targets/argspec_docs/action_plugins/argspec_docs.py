from __future__ import annotations

from ansible.plugins.action import ActionBase


class ActionModule(ActionBase):
    """Build and validate an argument spec from the argspec_docs module documentation."""

    def run(self, tmp=None, task_vars=None):
        result = super(ActionModule, self).run(tmp, task_vars)

        spec_info = self._get_argspec_from_docs('argspec_docs')

        if spec_info is None:
            result.update(failed=True, msg='Could not build an argspec from the argspec_docs documentation.')
            return self._ensure_invocation(result, task_vars=task_vars)

        argspec, restrictions = spec_info
        validation = self._validate_args('argspec_docs', self._task.args)

        result.update(
            argspec=argspec,
            restrictions=restrictions,
            validation_errors=validation.error_messages if validation else [],
            validated_parameters=validation.validated_parameters if validation else {},
        )

        return self._ensure_invocation(result, task_vars=task_vars)
