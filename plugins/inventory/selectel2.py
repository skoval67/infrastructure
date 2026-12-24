# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r'''
name: selectel2
plugin_type: inventory
short_description: Selectel OpenStack dynamic inventory
description:
    - Retrieves virtual machines from Selectel Cloud using OpenStack SDK.
extends_documentation_fragment:
    - constructed
options:
    plugin:
        description:
            - Name of this inventory plugin.
            - Must be C(svkov.infrastructure.selectel2).
        required: true
        choices:
            - svkov.infrastructure.selectel2

    auth:
        description:
            - OpenStack authentication parameters.
            - Uses the authentication options supported by C(openstacksdk).
            - If omitted, the SDK uses its configured credentials, such as environment variables or clouds.yaml.
            - Cannot be used together with C(cloud).
        type: dict
        required: false
        suboptions:
            username:
                description:
                    - OpenStack service user name.
                type: str

            password:
                description:
                    - OpenStack service user password.
                type: str
                no_log: true

            account_id:
                description:
                    - OpenStack project name.
                type: str

    projects:
        description:
            - OpenStack project ID.
        type: list
        elements: str
        required: false

    regions:
        description:
            - OpenStack region names.
            - If omitted, the region configured in clouds.yaml or environment variables is used.
        type: list
        elements: str
        required: false
    use_public_ip:
        description: Use of an external address, if the virtual machine has one.
        type: bool
        default: False
    ansible_user:
        description: User to run playbook from, if not specified run as OS user.
        type: str
        required: false
author:
    - "Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707"
'''

EXAMPLES = r'''
# ~/.config/openstack/clouds.yaml
clouds:
  selectel:
    auth:
      auth_url: https://cloud.api.selcloud.ru/identity/v3
      username: my-user
      password: my-password
      project_name: my-project-id
      user_domain_name: Default
      project_domain_name: Default
    region_name: ru-9
# Inventory
plugin: svkov.infrastructure.selectel
cloud: selectel


# Environment variables
$ source ~/selectel/rc.sh
$ ansible-inventory -i hosts.selectel.yml --list
# Inventory
plugin: svkov.infrastructure.selectel


# Via auth directly into inventory
plugin: svkov.infrastructure.selectel
auth:
  auth_url: https://cloud.api.selcloud.ru/identity/v3
  username: my-user
  password: my-password
  project_name: my-project-id
  user_domain_name: Default
  project_domain_name: Default
regions:
  - ru-9
'''


from ansible.errors import AnsibleParserError, AnsibleError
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
        self.__catalog = response.json().get("token").get("catalog")
        return response.headers["x-subject-token"]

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
        compute = next(s for s in self.__catalog if s["type"] == "compute")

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
            server["tags"] = self.get(url, f"/{project_id}/servers/{server.get('id')}/tags") or []

        return servers


class InventoryModule(BaseInventoryPlugin, Constructable):
    NAME = "svkov.infrastructure.selectel2"

    def verify_file(self, host_path):
        """Проверяет, подходит ли файл конфигурации для этого плагина."""
        if not super().verify_file(host_path):
            return False
        return host_path.endswith(("selectel.yml", "selectel.yaml"))

    def _get_hosts(self):
        servers = []
        use_public_ip = self.get_option("use_public_ip")
        selectel = ApiRequest(self.get_option("auth"))

        try:
            for project in self.get_option("projects") or selectel.get_projects_name():
                selectel.set_header("X-Auth-Token", selectel.get_project_iamtoken(project))
                for url in selectel.get_region_urls(self.get_option("regions")):
                    for server in selectel.servers(url, project):
                        public_ip = None
                        private_ip = None

                        for network_addresses in server.get("addresses").values():
                            for address in network_addresses:
                                addr = address.get("addr")
                                ip_type = address.get("OS-EXT-IPS:type")

                                if ip_type == "floating":
                                    public_ip = addr
                                elif ip_type == "fixed":
                                    private_ip = addr

                        host = {
                            "name": server.get("name"),
                            "ip": (public_ip if use_public_ip and public_ip else private_ip),
                            "groups": server.get("tags") or [],
                            "vars": {
                                "cloud_provider": "selectel",
                                "selectel_server_id": server.get("id"),
                                "selectel_status": server.get("status"),
                                "selectel_name": server.get("name"),
                                "selectel_tags": server.get("tags") or [],
                            }
                        }

                        servers.append(host)
    
        except Exception as err:
            raise AnsibleParserError(f"Cannot retrieve virtual machines from Selectel: {err}") from err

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
