import json
import os
import re
import sys
import yaml
from pathlib import Path

input_file = os.getenv('INPUT_FILE', './members-payload.json')
output_file = os.getenv('OUTPUT_FILE', './runtime_setting.yaml')

# Resources which should never appear, or always appear, in the output_file,
# regardless of whether they are in the input_file
denied_resources = json.loads(os.getenv('DENIED_RESOURCES', '[]'))
always_included_resources = json.loads(os.getenv('ALWAYS_INCLUDED_RESOURCES', '[]'))


# Labs that inherit access from another lab's nodeaccess list.
# A user in nodeaccess[primary] is also permitted to spawn on any lab listed here.
LAB_GROUPS = {
    'lobot_blackwell': ['lobot_blackwell', 'bamlab'],
    'lobot_othack': ['digilab', 'lobot_a5000'],
    'digilab_a40': ['digilab', 'lobot_a40'],
    'digilab_a5000': ['digilab', 'lobot_a5000'],
    'digilab_a5000a40': ['digilab', 'lobot_a5000', 'lobot_a40'],
}

# Users who can spawn on any lab. Bypasses nodeaccess checks and sees all labs
# in the Resource Pool dropdown. Independent of JupyterHub admin status.
SUPERUSERS = [
    'wiegerthefarmer',
    'drdoog',
    'jm-janzen',
]

# Per-lab supervisor contacts. Fill in supervisor_name and supervisor_email for each lab
# to automatically CC the supervisor on access requests. Set supervisor_email to '' to omit CC.
LAB_SUPERVISORS = {
    'lobot_a16': {
        'display': 'Lobot Compute Resources (NVIDIA A16 GPU 16GB)',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'lobot_blackwell': {
        'display': 'Lobot Compute Resources (NVIDIA Blackwell 48G MIG)',
        'supervisor_name': 'WiegerTheFarmer',
        'supervisor_email': 'aaron.visser@gmail.com',
    },
    'lobot_problackwell': {
        'display': 'Lobot Compute Resources (NVIDIA Pro Blackwell GPU 96GB)',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'lobot_a40': {
        'display': 'Lobot Compute Resources (NVIDIA A40 GPU 48G)',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'lobot_a5000': {
        'display': 'Lobot Compute Resources (NVIDIA A5000 GPU 24G)',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'lobot_othack': {
        'display': 'Lobot Compute Resources for OT Hackathon',
        'supervisor_name': 'Steven Ding',
        'supervisor_email': 'steven.ding@queensu.ca',
    },
    'bamlab': {
        'display': 'BAMLab Compute Resources (A100 80G)',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'digilab': {
        'display': 'Digilians Group Compute Resources (NVIDIA A16 GPU 16GB x4TS)',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'digilab_individual': {
        'display': 'Digilians Individual Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'mulab': {
        'display': 'MULab Compute Resources',
        'supervisor_name': 'Christian Muise',
        'supervisor_email': 'christian.muise@queensu.ca',
    },
    'riselab': {
        'display': 'RISE Lab Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'quarrglab': {
        'display': 'QUARRG Lab Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'edemsmithbusiness': {
        'display': 'Smith School of Business Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'miblab': {
        'display': 'MIB Lab Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'winemocollab': {
        'display': 'WineMocol Lab Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
    'gandslab': {
        'display': 'GOAL & SWIMS Labs Compute Resources',
        'supervisor_name': '',
        'supervisor_email': '',
    },
}


def main():
    payload = read_payload(input_file, 'users')
    if payload is None:
        print('Empty payload; using existing configuration ...')
        payload = read_existing_config(output_file)

    resource_names = extract_resources_names(payload)
    resources = extract_resources(payload, resource_names)
    resources = sort_resources(resources)

    # Ensure every lab referenced in LAB_GROUPS has an HTML page even if it has
    # no direct nodeaccess members (so dynamic_form can always render it).
    group_labs = {lab for group in LAB_GROUPS.values() for lab in group}
    all_page_names = sorted(set(resource_names) | group_labs)
    pages = get_resource_pages(all_page_names)

    config = {
        'nodeaccess': resources,
        'limits': get_limits(),
        'lab_groups': LAB_GROUPS,
        'superusers': SUPERUSERS,
        'supervisors': LAB_SUPERVISORS,
        **pages,
    }

    yaml.add_representer(str, str_presenter)

    write_out(config, output_file)


def read_payload(path, root_property):
    """
    Expecting file of given name with JSON payload like
    {"users":[{"Username":"isaac","Membership":"ishimura"}, ...]}
    Parses and returns file as a list of dicts. If payload is just 'null'
    then returns that (NoneType), rather than throwing a KeyError.
    """
    try:
        content = Path(path).read_text()
        print('Payload:', content)
        payload = json.loads(content)

        if payload is None:
            return None

        return payload[root_property]

    except FileNotFoundError:
        print(f"No payload file found at '{path}' -- quitting")
        sys.exit(1)
    except KeyError:
        print(f"Payload missing root property '{root_property}' -- quitting")
        sys.exit(1)


def read_existing_config(file):
    """
    Reads in the given file (assumes this is the output_file in format),
    and reverses it into a shape that the rest of this script expects.
    """
    payload = []
    print(f"Reading in '{file}' ...")
    with open(file, 'r') as f:
        y = yaml.safe_load(f)['nodeaccess']
        for resource, members in y.items():
            for member in members:
                payload.append({
                    'Username': member,
                    'Membership': resource,
                })

    return payload


def extract_resources_names(payload):
    names = set()
    for item in payload:
        name = item['Membership']
        if name in denied_resources:
            continue

        names.add(name)

    for name in always_included_resources:
        names.add(name)

    return sorted(list(names))


def extract_resources(payload, resource_names):
    """
    Sorts members by resources. Given input payload of the form
    [
        {"Username":"samus","Membership":"nintendo"},
        {"Username":"mario","Membership":"nintendo"},
        {"Username":"sonic","Membership":"sega"},
    ]
    outputs a dict of the following form
    {
        "nintendo":["samus","mario"],
        "sega":["sonic"],
    }
    """
    resources = {}
    for member in payload:
        res = member['Membership']
        resource_not_allowed = res not in resource_names
        if resource_not_allowed:
            continue

        if res not in resources:
            resources[res] = []

        # Since GitHub usernames are case-insensitive,
        # we always downcase them
        resources[res].append(member['Username'].lower())

    return resources


def sort_resources(resources):
    """
    Alphabetically sort a dict of lists. Sorting both the dict keys,
    and the list values themselves.
    """
    for res, members in resources.items():
        resources[res] = sorted(members)

    return dict(sorted(resources.items()))


def get_limits():
    """
    Derive per-lab resource maximums from the highest option value in each
    lab's spawn form HTML (assets/html/<lab>.html). Used by pre_spawn_hook
    to reject tampered submissions.
    """
    limits = {}
    html_dir = Path('./assets/html')
    for html_file in sorted(html_dir.glob('*.html')):
        limits[html_file.stem] = _parse_limits(html_file.read_text())
    return limits


def _parse_limits(html):
    """Extract max cpu/gpu/mem values from a spawn form HTML fragment."""
    # Strip comments so commented-out options are ignored
    html = re.sub(r'<!--.*?-->', '', html, flags=re.DOTALL)

    def select_max(name, cast, exclude=None):
        m = re.search(rf'<select[^>]+name="{name}"[^>]*>(.*?)</select>', html, re.DOTALL)
        if not m:
            return None
        values = [cast(v) for v in re.findall(r'<option[^>]+value="([^"]*)"', m.group(1))]
        values = [v for v in values if exclude is None or v not in exclude]
        return max(values) if values else None

    return {
        'max_cpu': select_max('cpu_limit', float),
        'max_gpu': select_max('gpu_limit', int, exclude={-1}),
        'max_mem_gb': select_max('mem_limit', lambda v: int(v.rstrip('G'))),
    }


def get_resource_pages(names):
    # Each fragment is embedded verbatim as from_data_<name> and must include
    # <input type="hidden" name="lab" value="<name>"> — pre_spawn_hook reads
    # this as the authoritative lab identity. Required whenever a lab's
    # storage_class isn't 1:1 with its lab name (e.g. digilab_individual
    # shares digilab's storage_class), since storage_class alone can no
    # longer be split to recover the lab in that case.
    pages = {}
    for name in names:
        path = f"./assets/html/{name}.html"
        try:
            with open(path) as f:
                pages[f"from_data_{name}"] = f.read()
        except FileNotFoundError:
            print(f"Warning: no HTML file found for '{name}' at {path}, skipping")
    return pages


def write_out(content, file_path):
    with open(file_path, 'w') as f:
        f.write(get_generated_disclaimer())
        yaml.dump(content, f, indent=2, sort_keys=False, allow_unicode=True)


def get_generated_disclaimer():
    return (
        "###\n"
        "### NOTE THIS FILE IS AUTOMATICALLY GENERATED\n"
        "### ANY MANUAL EDITS WILL BE OVERWRITTEN\n"
        "### EDIT .github/scripts/generate-runtime-config\n"
        "### OR THE SOURCE WHICH TRIGGERS THIS WORKFLOW\n"
        "### TO CHANGE THIS FILE PERMANENTLY\n"
        "###\n"
        "\n"
    )


# Custom multiline implementation to preserve nice HTML strings
# https://github.com/yaml/pyyaml/issues/240#issuecomment-1096224358
def str_presenter(dumper, data):
    if data.count('\n') > 0:
        data = "\n".join([line.rstrip() for line in data.splitlines()])
        return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='|')
    return dumper.represent_scalar('tag:yaml.org,2002:str', data)


if __name__ == "__main__":
    print(
        "NOTE This program is meant to be run non-interactively "
        "from the workflow at '.github/workflows/update-runtime_setting.yml'"
        "\n" + '-' * 80
    )
    main()
