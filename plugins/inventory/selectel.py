# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r'''
name: selectel
plugin_type: inventory
short_description: Selectel Cloud dynamic inventory
description:
    - Retrieves virtual machines from Selectel Cloud using the OpenStack Compute API.
    - Authenticates through the Selectel Identity API (Keystone).
    - Automatically discovers available projects and regions. Searching across all projects and regions slows down resource discovery.
    - Uses server tags to create inventory groups.
    - Host names are based on virtual machine names.
    - Users are responsible for ensuring that host names are unique across all selected projects and regions.
    - If multiple virtual machines have the same name, they will be treated as a single inventory host.
extends_documentation_fragment:
    - constructed
author:
    - "Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707"
options:
    plugin:
        description:
            - Name of this inventory plugin.
            - Must be C(svkov.infrastructure.selectel).
        required: true
        choices:
            - svkov.infrastructure.selectel

    auth:
        description:
            - Selectel account authentication credentials.
            - Used to obtain an account-level IAM token and project-scoped IAM tokens.
        type: dict
        required: true
        suboptions:
            username:
                description:
                    - Selectel account username.
                type: str
                required: true

            password:
                description:
                    - Selectel account password.
                type: str
                required: true
                no_log: true

            account_id:
                description:
                    - Selectel account ID.
                    - Used as the domain name during Keystone authentication.
                type: str
                required: true

    projects:
        description:
            - List of Selectel project names to retrieve virtual machines from.
            - If omitted or empty, all available projects are used.
            - Ensure that virtual machine names are unique across all selected projects and regions.
        type: list
        elements: str
        required: false

    regions:
        description:
            - List of Selectel regions to retrieve virtual machines from.
            - Region names must match the region identifiers returned by the Selectel Identity API.
            - If omitted or empty, all available regions are used.
        type: list
        elements: str
        required: false

    use_public_ip:
        description:
            - Use the first available floating IP address as C(ansible_host).
            - If disabled or no floating IP is available, the first fixed IP address is used.
        type: bool
        default: false

    ansible_user:
        description:
            - Remote SSH user to connect to managed hosts.
            - Sets the C(ansible_user) host variable when specified.
        type: str
        required: false
'''

EXAMPLES = r'''
# Example 1: Retrieve all projects and all available regions.
# File: inventory.selectel.yml

plugin: svkov.infrastructure.selectel

auth:
  username: my-selectel-user
  password: my-selectel-password
  account_id: "123456"

# All projects and regions are selected automatically.


# Example 2: Retrieve specific projects and regions.

plugin: svkov.infrastructure.selectel

auth:
  username: my-selectel-user
  password: my-selectel-password
  account_id: "123456"

projects:
  - production
  - development

regions:
  - ru-7
  - ru-9

use_public_ip: true
ansible_user: ubuntu


# Example 3: Use Selectel server tags and constructed features.

plugin: svkov.infrastructure.selectel

auth:
  username: my-selectel-user
  password: my-selectel-password
  account_id: "123456"

projects:
  - production

regions:
  - ru-7

use_public_ip: true
ansible_user: ubuntu

# Create additional groups based on host variables.
keyed_groups:
  - key: labels
    prefix: selectel

# Create groups based on server tags.
# Server tags are already used as inventory groups by default.
groups:
  public_servers: ansible_host is defined
  selectel: cloud_provider == 'selectel'
  appsrvrs: "'app' in labels"

# Compose additional host variables.
compose:
  selectel_hostname: name
  selectel_connection: ansible_host
'''


from ansible.errors import AnsibleError
from ansible.plugins.inventory import BaseInventoryPlugin, Constructable
from ansible_collections.svkov.infrastructure.plugins.module_utils import GetRequest, PostRequest


class ApiRequest:
    """Клиент Selectel API"""
    def __init__(self, auth: dict):
        self.__auth = auth
        self.__catalog = None
        self.__headers = {"Content-Type": "application/json"}
        self.set_header("X-Auth-Token", self._get_account_iamtoken())
        self.set_header("X-OpenStack-Nova-API-Version", "2.26")
        self.__projects = self._get_projects()

    def get(self, api_host, endpoint, query_string=None):
        return GetRequest(api_host)(endpoint, headers=self.__headers, params=query_string)

    def post(self, api_host, endpoint, json=None):
        return PostRequest(api_host)(endpoint, headers=self.__headers, json=json)

    def set_header(self, name, value):
        self.__headers[name] = value

    def _get_account_iamtoken(self):
        auth_data = {
            "auth": {
                "identity": {
                    "methods": ["password"],
                    "password": {
                        "user": {
                            "name": self.__auth["username"],
                            "domain": {"name": str(self.__auth["account_id"])},
                            "password": self.__auth["password"]
                        }
                    }
                },
                "scope": {
                    "domain": {"name": str(self.__auth["account_id"])}
                }
            }
        }
        response = self.post("https://cloud.api.selcloud.ru", "/identity/v3/auth/tokens", json=auth_data)

        try:
            token = response.headers["x-subject-token"]
            self.__catalog = response.json()["token"]["catalog"]
        except (ValueError, KeyError, TypeError) as err:
            raise AnsibleError(f"Invalid Selectel authentication response: {err}") from err

        return token

    def get_project_iamtoken(self, project_name: str):
        auth_data = {
            "auth": {
                "identity": {
                    "methods": ["password"],
                    "password": {
                        "user": {
                            "name": self.__auth["username"],
                            "domain": {"name": str(self.__auth["account_id"])},
                            "password": self.__auth["password"]
                        }
                    }
                },
                "scope": {
                    "project": {
                        "name": project_name,
                        "domain": {"name": str(self.__auth["account_id"])}
                    }
                }
            }
        }

        return self.post("https://cloud.api.selcloud.ru", "/identity/v3/auth/tokens", json=auth_data).headers["x-subject-token"]

    def _get_projects(self):
        """Получение всех доступных проектов"""
        response = self.get("https://api.selectel.ru", "/vpc/resell/v2/projects")
        if not isinstance(response, dict):
            raise AnsibleError(f"Invalid response from Selectel Resell API: {response}")

        projects = response.get("projects", [])
        if not isinstance(projects, list):
            raise AnsibleError(f"Invalid projects response: {response}")

        return projects

    def get_projects_name(self):
        return [project.get("name") for project in self.__projects]

    def get_region_urls(self, regions: list):
        compute = next((s for s in self.__catalog if s["type"] == "compute"), None)
        if not compute:
            raise AnsibleError("Compute service not found in Selectel catalog")

        endpoints = {ep["region"]: ep["url"] for ep in compute["endpoints"] if ep["interface"] == "public"}

        return [url for region, url in endpoints.items() if not regions or region in regions]

    def _get_project_id(self, project_name):
        """Получение ID проекта по его имени"""
        for project in self.__projects:
            if project.get("name") == project_name:
                return project.get("id")

        raise AnsibleError(f"Project '{project_name}' not found in Selectel account")

    def servers(self, url, project):
        project_id = self._get_project_id(project)
        response = self.get(url, f"/{project_id}/servers/detail")
        if not isinstance(response, dict):
            raise AnsibleError(f"Invalid response from Selectel API: {response}")

        servers = response.get("servers", [])
        if not isinstance(servers, list):
            raise AnsibleError(f"Invalid response from Selectel API: {response}")

        for server in servers:
            server["tags"] = self.get(url, f"/{project_id}/servers/{server.get('id')}/tags").get("tags", [])

        return servers


class InventoryModule(BaseInventoryPlugin, Constructable):
    NAME = "svkov.infrastructure.selectel"

    def verify_file(self, host_path):
        """Проверяет, подходит ли файл конфигурации для этого плагина."""
        if not super().verify_file(host_path):
            return False
        return host_path.endswith(("selectel.yml", "selectel.yaml"))

    @staticmethod
    def _get_ip_addresses(server):
        private_ips = []
        public_ips = []

        for addresses in (server.get("addresses") or {}).values():
            for address in addresses:
                addr = address.get("addr")
                ip_type = address.get("OS-EXT-IPS:type")

                if not addr:
                    continue

                if ip_type == "floating" and addr not in public_ips:
                    public_ips.append(addr)
                elif ip_type == "fixed" and addr not in private_ips:
                    private_ips.append(addr)

        return private_ips, public_ips

    def _get_hosts(self):
        servers = []
        use_public_ip = self.get_option("use_public_ip")

        try:
            selectel = ApiRequest(self.get_option("auth"))
            region_urls = selectel.get_region_urls(self.get_option("regions"))

            for project in self.get_option("projects") or selectel.get_projects_name():
                selectel.set_header("X-Auth-Token", selectel.get_project_iamtoken(project))
                for url in region_urls:
                    for server in selectel.servers(url, project):
                        private_ips, public_ips = self._get_ip_addresses(server)

                        host = {
                            "name": server.get("name"),
                            "ip": (public_ips[0] if use_public_ip and public_ips else private_ips[0] if private_ips else None),
                            "groups": server.get("tags", []),
                            "vars": {
                                "cloud_provider": "selectel",
                                "private_ips": private_ips,
                                "public_ips": public_ips,
                                "labels": server.get("tags", []),
                            }
                        }

                        servers.append(host)
    
        except Exception as err:
            raise AnsibleError(f"Cannot retrieve virtual machines from Selectel: {err}") from err

        return servers

    def parse(self, inventory, loader, host_path, cache=True):
        """Читает конфигурацию, получает хосты и наполняет инвентарь."""
        super().parse(inventory, loader, host_path, cache=cache)
        self._read_config_data(host_path)

        hosts_data = self._get_hosts()
        ansible_user = self.get_option("ansible_user")
        for item in hosts_data:
            host_name = item["name"]
            self.inventory.add_host(host_name)

            if item.get("ip"):
                self.inventory.set_variable(host_name, "ansible_host", item["ip"])

            for k, v in item.get("vars", {}).items():
                self.inventory.set_variable(host_name, k, v)

            for group_name in item.get("groups", []):
                self.inventory.add_group(group_name)
                self.inventory.add_child(group_name, host_name)

            if ansible_user:
                self.inventory.set_variable(host_name, "ansible_user", ansible_user)

            # Поддержка групп и переменных из Constructable (compose, groups, keyed_groups)
            strict = self.get_option("strict")
            host_vars = self.inventory.get_host(host_name).get_vars()
            self._set_composite_vars(self.get_option("compose"), host_vars, host_name, strict=strict)
            self._add_host_to_composed_groups(self.get_option("groups"), host_vars, host_name, strict=strict)
            self._add_host_to_keyed_groups(self.get_option("keyed_groups"), host_vars, host_name, strict=strict)
