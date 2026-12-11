"""
Decide whether an automated config PR should be merged without a person:
it does if it ADDS or REMOVES any user in nodeaccess.lobot_othack. Other
changes in the same PR (other labs, group-roles.yaml, ...) ride along.

Usage: othack-members-changed.py <base_runtime_setting.yaml> <head_runtime_setting.yaml>
Exit 0 = lobot_othack membership changed (merge), 1 = unchanged (leave for review).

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
    before, after = members(sys.argv[1]), members(sys.argv[2])
    added, removed = sorted(after - before), sorted(before - after)
    if not added and not removed:
        print(f'No membership change in {GROUP}: leaving for review')
        sys.exit(1)
    print(f'{GROUP} changed: added {added}, removed {removed}')
