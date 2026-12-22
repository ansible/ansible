# Security

This document describes the security boundaries and requirements that apply when developing and reviewing ansible-core.
For reporting a vulnerability, see the [security policy](../.github/SECURITY.md).

## Trust model

ansible-core distinguishes trusted content from untrusted data.

Trusted content is anything the user authors or explicitly selects on the controller: playbooks, templates, static inventory, variables files, and configuration.
It executes with the user's authority, so malicious trusted content is not an ansible-core vulnerability.

Everything else is untrusted data, and the boundaries below exist to keep untrusted data from executing as trusted content.

## Boundaries

### Templating

A string renders as a template only when it carries the `TrustedAsTemplate` tag.
Never apply that tag to data from untrusted sources; doing so allows code injection during templating.
Avoid mutating tagged values, since mutations drop tags (see [data-tagging](data-tagging.md)).

### Inventory

Template trust in inventory originates from user configured inventory sources.
These can be static content (user authored) or dynamic from a plugin or script (user configured).
For dynamic sources the plugin or script author is responsible for tagging what content is trusted, possibly giving the user control via configuration.

### Managed host results

Data returned from managed hosts (module results) is not trusted by default. This includes derived data like facts and registered variables and/or projections.
Remote results must never be granted template trust. A compromised managed host whose result data is templated on the controller is a boundary violation.

### Caches

Fact and inventory cache plugins are trusted persistence for controller state.
Preserving tags such as `TrustedAsTemplate`, `Origin`, and vault types across runs through the cache persistence profile is expected behavior.
Cache locations are configured on the controller, an attacker who can modify controller-local cache storage already has control.

### Callbacks

`CallbackTaskResult.result` is the intended native-type boundary for callback plugins.
Tag loss from `transform_to_native_types()` at this boundary is expected and backwards compatible behavior, not a security issue.
Reapplying `TrustedAsTemplate`, or exposing vault or secret data past this boundary, is a boundary bug.

### Galaxy and VCS downloads

Downloaded or cloned roles and collections are hostile until installed.
Install-time handling (archive extraction, path normalization, metadata parsing, signature verification, token forwarding)
must be safe against malicious input, regardless of the named source.
After installation, content executes with the user's authority; malicious behavior at that point is trusted content behavior.

### Filesystem and temporary paths

Default filesystem operations on managed hosts (`remote_tmp`, module temporary directories, recursive directory creation,
`fetch`/`copy` paths, `atomic_move`) must be safe against same-host symlink and path races on hostile hosts.
Path traversal and unsafe multi-depth directory creation are recurring bug classes.
The `unsafe_writes` option is about data integrity, not a security opt-out.
`makedirs_safe` only protects against `EEXIST` races; it is not safe against symlink attacks in world-writable locations with predictable components.
Controller local writes fed by remote data (fetch destinations, callback output, caches, temporary files) are security sensitive surfaces,
but not when the locations are defined from controller defined data.

## Secret disclosure

Unintentional secret disclosure (`no_log`, registered secrets) is treated as a security vulnerability in ansible-core.
All output surfaces are in scope: result dictionaries, failure diagnostics and exception events, warnings and deprecations
(including source-context snippets), tracebacks, diffs, callback artifacts such as JUnit XML, caches, temporary files, and CI artifacts,
with the exception of debug output.

- Tasks with `no_log: true` must censor all task data at all of these surfaces equally, using the standard censored message applied to the result dictionary.
- Module argument-level `no_log: true` must censor only that option's value.
- Registered secrets must be masked inline, not replaced with the task-level censored message.
- Censorship must cover parallel event objects, not only the result dictionary.
  When it applies, `CallbackTaskResult.exception` must return a redacted error summary,
  preserving the summary type and metadata so callbacks keep functioning.
  This is a requirement to enforce, not a guarantee to assume.
- Masking must preserve the shape of callback data (for example, a truthy `exception` marker).
- Assume failure text contains secret material (API responses, command stderr, connection strings, token-derived URLs).
- Trusted content deliberately printing a secret is user behavior, not a framework leak.
- Plugin authors are responsible for following these security practices.
  ansible-core will do its best to avoid accidental disclosures, but it is not required to prevent explicit disclosures by third-party plugins.

## What is not a security issue

- Malicious plugins, playbooks, roles, collections, or inventory scripts behaving as authored (trusted content).
- Expected tag loss at the callback boundary.
- Risks the user explicitly opted into, such as externally modified caches, or executing untrusted content.

## Working on security changes

- Agents recommend, maintainers approve. Fix scope, backports, and disclosure are maintainer decisions.
- Prefer a minimal reproducer over a broad PR: the smallest playbook, module, or plugin showing expected versus actual behavior,
  plus the targeted ansible-test command that proves it and relevant environment details (see [running-tests](running-tests.md)).
- Fix boundary violations with the smallest change that preserves compatibility;
  avoid broad refactors of boundary-holding subsystems (executor, templating, inventory, strategy, loader).
- Characterize existing behavior before changing legacy areas (see [deprecation](deprecation.md)).
- Fixes must include tests for the security behavior, covering both task-level `no_log` and result-level `_ansible_no_log` where applicable,
  plus a changelog fragment (see [writing-tests](writing-tests.md) and [documentation-standards](documentation-standards.md)).
