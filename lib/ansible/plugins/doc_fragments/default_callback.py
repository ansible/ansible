# -*- coding: utf-8 -*-

# Copyright: (c) 2017, Ansible Project
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
from __future__ import annotations


class ModuleDocFragment(object):

    DOCUMENTATION = r"""
    options:
      display_skipped_hosts:
        name: Show skipped hosts
        description: "Toggle to control displaying skipped task/host results in a task."
        type: bool
        default: yes
        env:
          - name: ANSIBLE_DISPLAY_SKIPPED_HOSTS
        ini:
          - key: display_skipped_hosts
            section: defaults
        vars:
          - name: ansible_display_skipped_hosts
            version_added: "2.21"
      display_ok_hosts:
        name: Show 'ok' hosts
        description: "Toggle to control displaying 'ok' task/host results in a task."
        type: bool
        default: yes
        env:
          - name: ANSIBLE_DISPLAY_OK_HOSTS
        ini:
          - key: display_ok_hosts
            section: defaults
        version_added: '2.7'
      display_failed_stderr:
        name: Use STDERR for failed and unreachable tasks
        description: "Toggle to control whether failed and unreachable tasks are displayed to STDERR rather than STDOUT."
        type: bool
        default: no
        env:
          - name: ANSIBLE_DISPLAY_FAILED_STDERR
        ini:
          - key: display_failed_stderr
            section: defaults
        version_added: '2.7'
      display_included_hosts:
        name: Show included hosts
        description: "Toggle to control displaying included task/host results in a task."
        type: bool
        default: yes
        env:
          - name: ANSIBLE_DISPLAY_INCLUDED_HOSTS
        ini:
          - key: display_included_hosts
            section: defaults
        version_added: '2.21'
      show_custom_stats:
        name: Show custom stats
        description: 'This adds the custom stats set via the set_stats plugin to the play recap.'
        type: bool
        default: no
        env:
          - name: ANSIBLE_SHOW_CUSTOM_STATS
        ini:
          - key: show_custom_stats
            section: defaults
      recap_host_min_width:
        name: Minimum width of the host column in the play recap
        description:
          - Minimum width, in terminal columns, of the host name column in the C(PLAY RECAP).
          - The column grows to fit the longest host name in the recap, so host names are never cut.
            Set a larger value to keep the counters at a fixed position across runs.
        type: int
        default: 26
        env:
          - name: ANSIBLE_RECAP_HOST_MIN_WIDTH
        ini:
          - key: recap_host_min_width
            section: defaults
        version_added: '2.23'
      recap_host_max_width:
        name: Maximum width of the host column in the play recap
        description:
          - Maximum width, in terminal columns, of the host name column in the C(PLAY RECAP).
          - Host names wider than this are shown in full and push the counters on their line to the right.
          - If not set, the column has no maximum. If lower than O(recap_host_min_width), the minimum wins.
          - Set to V(26) for the fixed-width host column used before this option was added.
        type: int
        env:
          - name: ANSIBLE_RECAP_HOST_MAX_WIDTH
        ini:
          - key: recap_host_max_width
            section: defaults
        version_added: '2.23'
      show_per_host_start:
        name: Show per host task start
        description: 'This adds output that shows when a task starts to execute for each host.'
        type: bool
        default: no
        env:
          - name: ANSIBLE_SHOW_PER_HOST_START
        ini:
          - key: show_per_host_start
            section: defaults
        version_added: '2.9'
      check_mode_markers:
        name: Show markers when running in check mode
        description:
        - Toggle to control displaying markers when running in check mode.
        - "The markers are C(DRY RUN) at the beginning and ending of playbook execution (when calling C(ansible-playbook --check))
          and C(CHECK MODE) as a suffix at every play and task that is run in check mode."
        type: bool
        default: no
        version_added: '2.9'
        env:
          - name: ANSIBLE_CHECK_MODE_MARKERS
        ini:
          - key: check_mode_markers
            section: defaults
      show_task_path_on_failure:
        name: Show file path on failed tasks
        description:
          - When a task fails, display the path to the file containing the failed task and the line number.
            This information is displayed automatically for every task when running with C(-vv) or greater verbosity.
        type: bool
        default: no
        env:
          - name: ANSIBLE_SHOW_TASK_PATH_ON_FAILURE
        ini:
          - key: show_task_path_on_failure
            section: defaults
        version_added: '2.11'
"""
