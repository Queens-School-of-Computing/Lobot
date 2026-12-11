"""
Decide whether an automated config PR should be merged without a person:
it does if it ADDS at least one user to nodeaccess.lobot_othack. Other
changes in the same PR (other labs, group-roles.yaml, ...) ride along.

Usage: othack-new-users.py <base_runtime_setting.yaml> <head_runtime_setting.yaml>
Exit 0 = new lobot_othack users (merge), 1 = none (leave for review).

Temporary: delete this and .github/workflows/automerge-othack.yml after the
OT Hackathon.
"""

import sys
import yaml

GROUP = 'lobot_othack'


def members(path):
    with open(path) as f:
        return set((yaml.safe_load(f).get('nodeaccess') or {}).get(GROUP) or [])


if __name__ == '__main__':
    added = sorted(members(sys.argv[2]) - members(sys.argv[1]))
    if not added:
        print(f'No new users in {GROUP}: leaving for review')
        sys.exit(1)
    print(f'New users in {GROUP}: {added}')
