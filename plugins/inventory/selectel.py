# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

DOCUMENTATION = r'''
name: selectel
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
            - Must be C(svkov.infrastructure.selectel).
        required: true
        choices:
            - svkov.infrastructure.selectel

    cloud:
        description:
            - Name of the cloud configuration in clouds.yaml.
            - If omitted, the SDK uses environment variables or the default cloud configuration.
        type: str
        required: false

    auth:
        description:
            - OpenStack authentication parameters.
            - Uses the authentication options supported by C(openstacksdk).
            - If omitted, the SDK uses its configured credentials, such as environment variables or clouds.yaml.
            - Cannot be used together with C(cloud).
        type: dict
        required: false
        suboptions:
            auth_url:
                description:
                    - Authentication URL of the OpenStack Identity service.
                type: str

            username:
                description:
                    - OpenStack service user name.
                type: str

            password:
                description:
                    - OpenStack service user password.
                type: str
                no_log: true

            project_id:
                description:
                    - OpenStack project ID.
                type: str

            project_name:
                description:
                    - OpenStack project name.
                type: str

            user_domain_name:
                description:
                    - User domain name.
                type: str
                default: Default

            project_domain_name:
                description:
                    - Project domain name.
                type: str
                default: Default

    region_name:
        description:
            - OpenStack region name.
            - If omitted, the region configured in clouds.yaml or environment variables is used.
        type: str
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
      project_id: my-project-id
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
  project_id: my-project-id
  user_domain_name: Default
  project_domain_name: Default
region_name: ru-9
'''


from ansible.errors import AnsibleParserError
from ansible.plugins.inventory import BaseInventoryPlugin, Constructable
import openstack


class InventoryModule(BaseInventoryPlugin, Constructable):
    NAME = "svkov.infrastructure.selectel"

    def verify_file(self, host_path):
        """Проверяет, подходит ли файл конфигурации для этого плагина."""
        if not super().verify_file(host_path):
            return False
        return host_path.endswith(("selectel.yml", "selectel.yaml"))

    def _connect(self):
        """Create OpenStack SDK connection."""

        cloud = self.get_option("cloud")
        auth = self.get_option("auth")
        region_name = self.get_option("region_name")

        if cloud and auth:
            raise AnsibleParserError("Options 'cloud' and 'auth' cannot be used together.")

        connect_options = {}

        if cloud:
            connect_options["cloud"] = cloud

        if auth:
            connect_options["auth"] = auth

        if region_name:
            connect_options["region_name"] = region_name

        try:
            return openstack.connect(**connect_options)
        except Exception as err:
            raise AnsibleParserError(f"Cannot connect to Selectel Cloud: {err}") from err

    def _get_hosts(self):
        conn = self._connect()

        servers = []
        use_public_ip = self.get_option("use_public_ip")

        try:
            for server in conn.compute.servers():
                public_ip = None
                private_ip = None

                for network_addresses in server.addresses.values():
                    for address in network_addresses:
                        addr = address.get("addr")
                        ip_type = address.get("OS-EXT-IPS:type")

                        if ip_type == "floating":
                            public_ip = addr
                        elif ip_type == "fixed":
                            private_ip = addr

                host = {
                    "name": server.name,
                    "ip": (public_ip if use_public_ip and public_ip else private_ip),
                    "groups": server.tags or [],
                    "vars": {
                        "cloud_provider": "selectel",
                        "selectel_server_id": server.id,
                        "selectel_status": server.status,
                        "selectel_name": server.name,
                        "selectel_tags": server.tags or [],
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
