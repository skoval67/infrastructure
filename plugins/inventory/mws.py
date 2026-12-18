# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r'''
name: mws
plugin_type: inventory
short_description: MWS Cloud dynamic inventory
description:
    - Retrieves virtual machines from MWS Cloud Platform.
    - Supports multiple projects and network interfaces.
    - Supports public and private IP addresses.
    - Supports grouping hosts using metadata description labels.
extends_documentation_fragment:
    - constructed
author:
    - "Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707"
options:
    plugin:
        description:
            - Name of this inventory plugin.
            - Must be C(svkov.infrastructure.mws).
        required: true
        choices:
            - svkov.infrastructure.mws
    projects:
        description:
            - List of MWS Cloud project IDs.
        type: list
        elements: str
        required: true
    token:
        description:
            - MWS Cloud API access token.
        type: str
        required: true
        no_log: true
        env:
            - name: MWS_TOKEN
    use_public_ip:
        description:
            - Use a public IP address for Ansible connections when available.
            - Falls back to a private IP address if no public IP is available.
        type: bool
        default: false
    use_description:
        description:
            - Parse the VM metadata description as comma-separated labels.
            - Labels are exposed as the C(labels) host variable.
        type: bool
        default: false
    ansible_user:
        description:
            - SSH user used to connect to virtual machines.
            - If omitted, Ansible uses its default SSH user.
        type: str
'''


EXAMPLES = r'''
# mws.yml
plugin: svkov.infrastructure.mws

projects:
  - project-id-1
  - project-id-2

use_public_ip: true
use_description: true

ansible_user: ubuntu

compose:
  mws_connection: ansible_host

keyed_groups:
  - key: labels
    prefix: mws

groups:
  public_servers: ansible_host is defined
  mws: cloud_provider == 'mws'
'''


from ansible.errors import AnsibleParserError, AnsibleError
from ansible.plugins.inventory import BaseInventoryPlugin, Constructable
from ansible_collections.svkov.infrastructure.plugins.module_utils import GetRequest

class ApiRequest:
    """Клиент MWS Cloud Platform API"""
    def __init__(self, api_host, access_token):
        self.__get = GetRequest(api_host)
        self.__headers = {
            "Authorization": f"Bearer {access_token}",
        }

    def get(self, endpoint, query_string=None):
        return self.__get(endpoint, headers=self.__headers, params=query_string)

    def servers(self, project):
        response = self.get(f"/compute/v1/projects/{project}/virtualMachines")

        if not isinstance(response, dict):
            raise AnsibleError(f"Invalid response from MWS API: {response}")

        items = response.get("items", [])

        if not isinstance(items, list):
            raise AnsibleError(f"Invalid response from MWS API: {response}")

        return items


class InventoryModule(BaseInventoryPlugin, Constructable):
    NAME = "svkov.infrastructure.mws"

    def verify_file(self, host_path):
        """Проверяет, подходит ли файл конфигурации для этого плагина."""
        if not super().verify_file(host_path):
            return False
        return host_path.endswith(("mws.yml", "mws.yaml"))

    def _get_hostname(self, server):
            fqdn = (server.get("status", {}).get("os", {}).get("fqdn"))

            if not isinstance(fqdn, str) or not fqdn.strip():
                return None

            return fqdn.split(".", 1)[0]

    def _get_ip_addresses(self, server):
        private_ips = []
        public_ips = []
        interfaces = (server.get("status", {}).get("network", {}).get("networkInterfaces", []))

        for interface in interfaces:
            for address in interface.get("addresses", []) or []:
                if not isinstance(address, dict):
                    continue
                private_ip = address.get("ipAddress")

                if private_ip and private_ip not in private_ips:
                    private_ips.append(private_ip)

                nat = address.get("oneToOneNat") or {}
                external = nat.get("external") or {}
                public_ip = external.get("ipAddress")

                if public_ip and public_ip not in public_ips:
                    public_ips.append(public_ip)

        return private_ips, public_ips

    def _get_labels(self, desc: str) -> list:
        if not isinstance(desc, str) or not desc.strip():
            return []

        return [label.strip() for label in desc.split(",") if label.strip()]

    def _get_hosts(self):
        token = self.get_option("token")
        projects = self.get_option("projects")
        mws = ApiRequest("https://compute.mwsapis.ru", token)

        servers = []
        use_public_ip = self.get_option("use_public_ip")
        use_description = self.get_option("use_description")

        try:
            for project in projects:
                for server in mws.servers(project):
                    hostname = self._get_hostname(server)
                    if not hostname:
                        continue

                    private_ips, public_ips = self._get_ip_addresses(server)

                    host = {
                        "name": hostname,
                        "ip": (public_ips[0] if use_public_ip and public_ips else private_ips[0] if private_ips else None),
                        "vars": {
                            "cloud_provider": "mws",
                            "private_ips": private_ips,
                            "public_ips": public_ips,
                        }
                    }
                    if use_description:
                        host["vars"]["labels"] = self._get_labels(server.get("metadata", {}).get("description"))

                    servers.append(host)
    
        except Exception as err:
            raise AnsibleParserError(f"Cannot retrieve virtual machines from MWS: {err}") from err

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

            if ansible_user:
                self.inventory.set_variable(host_name, "ansible_user", ansible_user)

            # Поддержка групп и переменных из Constructable (compose, groups, keyed_groups)
            strict = self.get_option("strict")
            host_vars = self.inventory.get_host(host_name).get_vars()
            self._set_composite_vars(self.get_option("compose"), host_vars, host_name, strict=strict)
            self._add_host_to_composed_groups(self.get_option("groups"), host_vars, host_name, strict=strict)
            self._add_host_to_keyed_groups(self.get_option("keyed_groups"), host_vars, host_name, strict=strict)
