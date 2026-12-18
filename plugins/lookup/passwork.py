DOCUMENTATION = """
    name: svkov.infrastructure.passwork
    short_description: Retrieve secrets from Passwork
    description:
      - Retrieve secrets from Passwork API.
    requirements:
      - cryptography
      - backoff
    author:
      - "Sergey Kovalev (svkovalyov@gmail.com) tg: @mirage707"
    options:
      _terms:
        description:
          - Whitespace-separated arguments in key=value format.
          - Supported keys are secret, token, master_key and url.
        type: list
        elements: str
      secret:
        description:
          - Secret identifier in Vault/Item[:Field] format.
          - If the Field is missing, the password is returned.
        type: str
      token:
        description:
          - Passwork API access token.
          - Can also be specified using PASSWORK_TOKEN environment variable.
        type: str
        env:
          - name: PASSWORK_TOKEN
      master_key:
        description:
          - Master key.
          - Can also be specified using PASSWORK_MASTER_KEY environment variable.
        type: str
        env:
          - name: PASSWORK_MASTER_KEY
      url:
        description:
          - Passwork instance URL.
          - Can also be specified using PASSWORK_URL environment variable.
        type: str
        env:
          - name: PASSWORK_URL
"""


EXAMPLES = """
  - name: Get password from Passwork. The secret name contains a space.
    ansible.builtin.debug:
      msg: "{{ lookup('svkov.infrastructure.passwork', 'secret=\"Employee/My Secret\" token=' ~ PASSWORK_TOKEN ~ ' master_key=' ~ PASSWORK_MASTER_KEY ~ ' url=' ~ PASSWORK_URL) }}"

  - name: Get login from Passwork
    ansible.builtin.debug:
      msg: "{{ lookup('svkov.infrastructure.passwork', 'secret=Employee/MySecret:login') }}"
    environment:
      PASSWORK_URL: https://labs.passwork-cloud.ru
      PASSWORK_TOKEN: "{{ PASSWORK_TOKEN }}"
      PASSWORK_MASTER_KEY: "{{ PASSWORK_MASTER_KEY }}"

  - name: Get custom field from Passwork
    ansible.builtin.debug:
      msg: "{{ lookup('svkov.infrastructure.passwork', 'secret=Employee/MySecret:api_token') }}"

  - name: Get secret using named parameters
    ansible.builtin.debug:
      msg: "{{ lookup('svkov.infrastructure.passwork',
                      secret='Employee/MySecret',
                      token=PASSWORK_TOKEN,
                      master_key=PASSWORK_MASTER_KEY,
                      url=PASSWORK_URL) }}"

  - name: Get password using key-value arguments
    ansible.builtin.debug:
      msg: "{{ lookup('svkov.infrastructure.passwork', 'secret=Employee/Database token=' ~ PASSWORK_TOKEN ~ ' master_key=' ~ PASSWORK_MASTER_KEY ~ ' url=' ~ PASSWORK_URL) }}"

  - name: Use Passwork secret in configuration
    ansible.builtin.template:
      src: database.conf.j2
      dest: /etc/myapp/database.conf
      mode: '0600'
    vars:
      database_password: "{{ lookup('svkov.infrastructure.passwork', 'secret=\"Infrastructure/Production DB\"') }}"
"""


from ansible.errors import AnsibleError
from ansible.plugins.lookup import LookupBase
from requests import get, exceptions
from backoff import on_exception, expo
from .crypto import decrypt_aes
from .utils import decrypt_item, get_encryption_key, decrypt_item_customs
from shlex import split
# import os
import hashlib


class GetRequest:
    """
    Класс, вызываемый как функция, реализует GET запрос
    Attributes:
    __apiurl (str): базовый url к серверу api
    """
    def __init__(self, api_host):
        self.__apiurl = f"{api_host}"+"{0}"

    @on_exception(expo, exceptions.RequestException, max_time=5, max_tries=3)
    def __call__(self, data: dict) -> dict:
        # обращение методом GET к API, возвращает словарь, созданый из поля text
        ret = get(self.__apiurl.format(data["endpoint"]), headers=data['headers'], params=data['query_string'], timeout=(5, 30))
        ret.raise_for_status()
        return ret.json()


class ApiRequest:
    """
    Обращение к API Passwork
    Attributes:
    __get (object): ссылка на экземпляр класса, выполняющего GET запросы к API
    __data (dict): словарь с параметрами запроса
    """
    def __init__(self, api_host, access_token, master_key):
        self.__get = GetRequest(api_host)
        self._data = {    
            "headers": {
                "Authorization": f"Bearer {access_token}",
                "Passwork-MasterKeyHash": hashlib.sha256(master_key.encode()).hexdigest(),
                "X-Response-Format": "raw",
            },
            "query_string": dict()
        }
        keys = self.get("/api/v1/users/keys")["keys"]
        self._user_private_key = decrypt_aes(keys["privateEncrypted"], master_key)

    def get(self, endpoint, query_string = None):
        self._data["endpoint"] = endpoint
        self._data["query_string"] = query_string

        return self.__get(self._data)

    def parse_secret_path(self, value):
        try:
            vault, item_path = value.split("/", 1)
        except ValueError:
            raise AnsibleError(f"Invalid Item path '{value}'. Expected format: Vault/Item[:Field]")

        if ":" in item_path:
            item, field = item_path.rsplit(":", 1)
            field = field.strip()
        else:
            item = item_path
            field = 'password'

        vault = vault.strip()
        item = item.strip()

        if not vault or not item or (field is not None and not field):
            raise AnsibleError(f"Invalid Item path '{value}'. Expected format: Vault/Item[:Field]")

        return vault, item, field

    def get_vault_id(self, vault_name):
        vaults = self.get("/api/v1/vaults")

        vault_id = next((vault["id"] for vault in vaults.get("items", []) if vault.get("name") == vault_name), None)

        if vault_id is None:
            raise AnsibleError(f"Vault '{vault_name}' not found")

        return vault_id

    def decrypt_secret(self, item_data, encrypted_key):
        if "passwordEncrypted" in item_data and item_data["passwordEncrypted"]:
            item_data["password"] = decrypt_item(item_data["passwordEncrypted"], encrypted_key)
        if "customs" in item_data and item_data["customs"]:
            for custom in item_data["customs"]:
                decrypt_item_customs(custom, encrypted_key)

    def get_field_value(self, item_data, field):
        # Поиск среди стандартных полей
        if field in item_data:
            return item_data[field]

        # Поиск среди пользовательских полей
        custom = next((item for item in item_data.get("customs", []) if item.get("name") == field), None)

        if custom is not None:
            return custom.get("value")

        raise AnsibleError(f"Field '{field}' not found in Item '{item_data.get('name')}'")

    def get_item(self, vault_name, item_name, field):
        vault_id = self.get_vault_id(vault_name)

        items = self.get("/api/v1/items", query_string={"vaultId": vault_id})

        item = next((s for s in items.get("items", []) if s.get("name") == item_name), None)
        if item is None:
            raise AnsibleError(f"Item '{item_name}' not found in vault '{vault_name}'")
        item_data = self.get(f"/api/v1/items/{item['id']}", query_string={"vaultId": vault_id})
        encrypted_key = get_encryption_key(
            item_data["vaultMasterKeyEncrypted"],
            item_data["keyEncrypted"],
            self._user_private_key
        )
        try:
            self.decrypt_secret(item_data, encrypted_key)
        except Exception as e:
            raise AnsibleError(f"Failed to decrypt item fields: {e}") from e

        return self.get_field_value(item_data, field)


class LookupModule(LookupBase):
    def run(self, terms, variables=None, **kwargs):
        self.set_options(var_options=variables, direct=kwargs)
        
        option_names = ("secret", "token", "master_key", "url")

        # Получаем именованные параметры
        options = { name: self.get_option(name) for name in option_names }

        # Разбиваем terms на отдельные key=value
        for term in terms:
            for argument in split(term):
                if "=" not in argument:
                    raise AnsibleError(f"Invalid argument '{argument}'. Expected key=value format.")

                name, value = argument.split("=", 1)

                if name not in option_names:
                    raise AnsibleError(f"Unknown parameter '{name}'. Allowed parameters: {', '.join(option_names)}")

                if options[name] is not None:
                    raise AnsibleError(f"Parameter '{name}' specified more than once")

                options[name] = value

        # Проверяем обязательные параметры
        missing = [name for name, value in options.items() if value is None or value == ""]

        if missing:
            raise AnsibleError(f"Missing required parameter(s): {', '.join(missing)}")

        api = ApiRequest(options["url"], options["token"], options["master_key"])
        vault, item, field = api.parse_secret_path(options["secret"])

        return [api.get_item(vault, item, field)]
