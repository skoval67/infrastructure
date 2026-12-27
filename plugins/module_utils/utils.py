import base64
from .crypto import decrypt_aes, rsa_decrypt


def get_encryption_key(vault_master_key_encrypted: str, key_encrypted: str, user_private_key: str) -> str:
    vault_master_key = rsa_decrypt(vault_master_key_encrypted, user_private_key).decode()
    return decrypt_aes(key_encrypted, vault_master_key)


def decrypt_item(password_encrypted: str, encrypted_key: str) -> str:
    if encrypted_key:
        return decrypt_aes(password_encrypted, encrypted_key)
    else:
        return base64.b64decode(password_encrypted.encode()).decode('utf-8')


def decrypt_item_customs(custom: dict, password_key: str):
    if password_key:
        custom["name"] = decrypt_aes(custom["name"], password_key)
        custom["type"] = decrypt_aes(custom["type"], password_key)
        custom["value"] = decrypt_aes(custom["value"], password_key)
    else:
        custom["name"] = base64.b64decode(custom["name"].encode()).decode('utf-8')
        custom["type"] = base64.b64decode(custom["type"].encode()).decode('utf-8')
        custom["value"] = base64.b64decode(custom["value"].encode()).decode('utf-8')
