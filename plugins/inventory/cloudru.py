# SPDX-License-Identifier: MIT-0

DOCUMENTATION = r'''
name: cloudru
plugin_type: inventory
short_description: CloudRu compute inventory source
requirements:
    - grpcio
    - googleapis-common-protos
extends_documentation_fragment:
    - constructed
description:
    - Retrieves virtual machines from CloudRu Compute API
    - Uses a YAML configuration file
options:
    plugin:
        description:
            - Name of this inventory plugin.
            - Must be C(skov.infrastructure.cloudru).
        required: True
        type: string
        choices: ['skov.infrastructure.cloudru']
    projects:
        required: True
        description: Ids of projects to get hosts from
        type: list
    auth_file:
        required: False
        description: The authentication file must contain fields keyId and secret. 
        type: string
    access_token:
        required: False
        description: Cloudru access token. Either auth_file or access_token must be specified.
        type: string
        no_log: true
        env:
            - name: CLOUDRU_TOKEN
    use_public_ip:
        description: Use of an external address, if the virtual machine has one.
        type: bool
        default: False
author:
    - "Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707"
'''

EXAMPLES = r'''
plugin: skov.infrastructure.cloudru

projects:
  - 0923b8a5-***
  - aa765d31-***

auth_file: cloudru_auth.yml
use_public_ip: true

compose:
  ansible_user: "'admin'"

groups:
  db: "'db' in labels"
  prod: "'prod' in labels"
  public_servers: ansible_host is defined
  cloudru: cloud_provider == 'cloudru'
'''

from collections.abc import Iterator
import grpc
from pathlib import Path
import sys
import requests
import yaml

PLUGIN_DIR = str(Path(__file__).resolve().parent)
if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)

import vms_api_pb2 as pb
import vms_api_pb2_grpc as pb_grpc
from ansible.errors import AnsibleError
from ansible.plugins.inventory import BaseInventoryPlugin, Constructable


DEFAULT_ENDPOINT = "compute.api.cloud.ru:443"

class CloudRuVMClient:
    """gRPC-клиент для Cloud.ru Evolution VirtualMachineService."""

    def get_access_token(self, auth_file: str) -> str:
        """Получение access token Cloud.ru"""

        auth_path = Path(auth_file)

        with auth_path.open("r", encoding="utf-8") as file:
            credentials = yaml.safe_load(file) or {}

        key_id = credentials.get("keyId")
        secret = credentials.get("secret")

        if not key_id or not secret:
            raise ValueError(
                f"В файле {auth_path} должны быть указаны keyId и secret"
            )

        try:
            response = requests.post(
                "https://iam.api.cloud.ru/api/v2/auth/token",
                headers={"Content-Type": "application/json"},
                json={"keyId": key_id, "secret": secret},
                timeout=30,
            )
            response.raise_for_status()
        except Exception as err:
            raise AnsibleError(f"Failed to connect to CloudRu: {err}") from err

        token_data = response.json()

        access_token = token_data.get("access_token")
        if not access_token:
            raise ValueError(f"В ответе IAM отсутствует access_token. ")

        return access_token

    def __init__(
        self,
        params: dict,
        endpoint: str = DEFAULT_ENDPOINT,
        timeout: float = 30.0,
    ):
        auth_file = params.get("auth_file")
        access_token = params.get("access_token")

        if auth_file:
            access_token = self.get_access_token(auth_file)

        if not access_token:
            raise ValueError("Укажи auth_file или access_token в конфигурации inventory")

        self.timeout = timeout
        self._metadata = (
            ("authorization", f"Bearer {access_token}"),
        )

        # TLS включён по умолчанию.
        self.channel = grpc.secure_channel(
            endpoint,
            grpc.ssl_channel_credentials(),
        )

    def close(self) -> None:
        self.channel.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def call(self, method: str, request, timeout=None):
        """Универсальный вызов любого RPC-метода stub."""
        rpc = getattr(self.stub, method)

        return rpc(
            request,
            metadata=self._metadata,
            timeout=timeout or self.timeout,
        )

    def get_vm(self, vm_id: str):
        """Получить ВМ по идентификатору."""
        self.stub = pb_grpc.VirtualMachineServiceStub(self.channel)
        request = pb.GetVmRequest(vm_id=vm_id)
        return self.call("Get", request)

    def list_vms(
        self,
        project_id: str,
        page_size: int = 100,
        filter: str = "",
        order_by: str = "",
    ) -> Iterator:
        """Получить все ВМ проекта, проходя по страницам."""
        page_token = ""
        self.stub = pb_grpc.VirtualMachineServiceStub(self.channel)

        while True:
            request = pb.ListVmsRequest(
                project_id=project_id,
                page_size=page_size,
                page_token=page_token,
                filter=filter,
                order_by=order_by,
            )

            response = self.call("List", request)

            yield from response.vms

            page_token = response.next_page_token
            if not page_token:
                break

    def get_interface(self, int_id: str):
        """Получить сетевой интерфейс по его ID."""
        self.stub = pb_grpc.InterfaceServiceStub(self.channel)

        request = pb.GetInterfaceRequest(
            interface_id=int_id,
        )

        return self.call("Get", request)

    def list_interfaces(
        self,
        project_id: str,
        page_size: int = 100,
        filter: str = "",
    ) -> Iterator:
        """Получить все сетевые интерфейсы проекта."""
        page_token = ""
        self.stub = pb_grpc.InterfaceServiceStub(self.channel)

        while True:
            request = pb.ListInterfacesRequest(
                project_id=project_id,
                page_size=page_size,
                page_token=page_token,
                filter=filter,
            )

            response = self.call("List", request)

            yield from response.interfaces

            page_token = response.next_page_token
            if not page_token:
                break


class InventoryModule(BaseInventoryPlugin, Constructable):

    NAME = 'skov.infrastructure.cloudru'

    def __init__(self):
        super(InventoryModule, self).__init__()

    def verify_file(self, path):
        ''' return true/false if this is possibly a valid file for this plugin to consume '''
        valid = False
        if super(InventoryModule, self).verify_file(path):
            # base class verifies that file exists and is readable by current user
            if path.endswith(('cloudru.yaml', 'cloudru.yml')):
                valid = True
        return valid

    def _get_ip_for_vm(self, interfaces=None) -> list[str]:
        addresses = []

        if interfaces is None:
            return addresses
    
        for int in interfaces:
            interface = self.client.get_interface(int_id=int.id)
            ip = ''
            if self.get_option("use_public_ip"):
                ip = interface.external_ip.ip_address
            addresses.append(ip or interface.ip_address)

        return addresses

    def parse(self, inventory, loader, path, cache=True):
        super(InventoryModule, self).parse(inventory, loader, path)
        params = self._read_config_data(path)
        self.client = CloudRuVMClient(params)

        try:
            for project_id in self.get_option("projects"):
                for vm in self.client.list_vms(project_id=project_id):
                    if vm.status != 1:
                        continue

                    addrs = self._get_ip_for_vm(vm.interfaces)
                    if not addrs:
                        continue

                    host_vars = {
                        "labels": [tag.name for tag in vm.tags],
                        "cloudru_project_id": project_id,
                        "cloudru_vm_id": vm.id,
                        "cloudru_ip_addresses": addrs,
                        "cloud_provider": "cloudru",
                    }

                    hostname = vm.name
                    self.inventory.add_host(hostname)
                    self.inventory.set_variable(hostname, "ansible_host", addrs[0])

                    for key, value in host_vars.items():
                        self.inventory.set_variable(hostname, key, value)
                    self._set_composite_vars(self.get_option("compose"), host_vars, hostname)
                    self._add_host_to_composed_groups(self.get_option("groups"), host_vars, hostname)
        finally:
            self.client.close()
