DOCUMENTATION = """
    name: passwork
    short_description: Retrieve secrets from Passwork
    description:
      - Retrieve secrets from Passwork API.
    options:
      _terms:
        description: Secret identifier.
        required: True
      secret:
        description: Secret credentials.
        type: str
        required: True
      token:
        description: Passwork API token.
        type: str
        required: True
      master_key:
        description: Master key
        type: str
        required: True
      url:
        description: Passwork instance URL.
        type: str
        required: True
"""


from ansible.errors import AnsibleError, AnsibleParserError
from ansible.plugins.lookup import LookupBase
from requests import get, exceptions
from backoff import on_exception, expo
from .crypto import decrypt_aes
from .utils import decrypt_item, get_encryption_key, decrypt_item_customs
import os
import hashlib


class GetRequest:
    """
    Класс, вызываемый как функция, реализует GET запрос
    Attributes:
    __apiurl (str): базовый url к серверу api
    """
    def __init__(self, api_host):
        self.__apiurl = f"https://{api_host}"+"{0}"

    @on_exception(expo, exceptions.RequestException, max_time=5, max_tries=3)
    def __call__(self, data: dict) -> dict:
        # обращение методом GET к API, возвращает словарь, созданый из поля text
        ret = get(self.__apiurl.format(data["endpoint"]), headers=data['headers'], params=data['query_string'])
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
        self.user_private_key = decrypt_aes(keys["privateEncrypted"], master_key)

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
            field = None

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

    def get_item(self, vault_name, item_name, field=None):
        vault_id = self.get_vault_id(vault_name)

        items = self.get("/api/v1/items", query_string={"vaultId": vault_id})

        item = next((s for s in items.get("items", []) if s.get("name") == item_name), None)
        if item is None:
            raise AnsibleError(f"Item '{item_name}' not found in vault '{vault_name}'")
        item_data = self.get(f"/api/v1/items/{item['id']}", query_string={"vaultId": vault_id})
        encrypted_key = get_encryption_key(
            item_data["vaultMasterKeyEncrypted"],
            item_data["keyEncrypted"],
            self.user_private_key
        )
        try:
            self.decrypt_secret(item_data, encrypted_key)
        except Exception as e:
            raise AnsibleError(f"Failed to decrypt item fields: {e}") from e

        return self.get_field_value(item_data, field)


class LookupModule(LookupBase):
    def run(self, terms, variables=None, **kwargs):
        self.set_options(var_options=variables, direct=kwargs)

        # Читаем параметры из окружения или переменных плейбука
        api_url = (os.environ.get('PASSWORK_URL') or self.get_option('url'))
        api_token = (os.environ.get('PASSWORK_TOKEN') or self.get_option('token'))
        secret = self.get_option('secret')
        master_key = self.get_option('master_key')

        if not api_url:
            raise AnsibleError("Passwork URL is not defined")
        if not api_token:
            raise AnsibleError("Passwork API token is not defined")
        if not secret:
            raise AnsibleError("Passwork secret is not defined")
        if not master_key:
            raise AnsibleError("Passwork master key is not defined")

        ret = []
        try:
            api = ApiRequest(api_url, api_token, master_key)
            vault, item, field = api.parse_secret_path(secret)
            ret.append(api.get_item(vault, item, field))
        except Exception as e:
            raise AnsibleParserError(f"Cannot make request: {e}") from e

        # for term in terms:
        #     # Отправляем запрос к API Passwork для получения пароля по его ID
        #     # Эндпоинт зависит от версии Passwork (v7 использует api/v1/passwords/...)
        #     req_url = f"{api_url.rstrip('/')}/api/v1/passwords/{term}"
        #     req = urllib.request.Request(req_url)
        #     req.add_header('Authorization', f"Bearer {api_token}")
        #     req.add_header('Accept', 'application/json')
            
        #     try:
        #         with urllib.request.urlopen(req) as response:
        #             data = json.loads(response.read().decode())
        #             # Извлекаем сам пароль из ответа Passwork
        #             password = data.get('data', {}).get('password')
        #             if password:
        #                 ret.append(password)
        #             else:
        #                 raise AnsibleError(f"Пароль с ID {term} не найден в ответе Passwork")
        #     except Exception as e:
        #         raise AnsibleError(f"Ошибка при запросе к Passwork для ID {term}: {str(e)}")
                
        return ret
