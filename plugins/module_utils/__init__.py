from requests import get, exceptions
from backoff import on_exception, expo


def giveup_request_error(error):
    """Не повторять запрос при 400-х ошибках"""
    if isinstance(error, exceptions.HTTPError):
        response = error.response

        if response is not None:
            return (400 <= response.status_code < 500 and response.status_code != 429)

    return False

class GetRequest:
    """
    Класс, вызываемый как функция, реализует GET запрос
    Attributes:
    __apiurl (str): базовый url к серверу api
    """
    def __init__(self, api_host):
        self.__apiurl = api_host.rstrip("/")

    @on_exception(expo, exceptions.RequestException, max_tries=3, giveup=giveup_request_error,)
    def __call__(self, endpoint, headers, params=None):
        response = get(f"{self.__apiurl}{endpoint}",
            headers=headers,
            params=params,
            timeout=(5, 30),
        )
        response.raise_for_status()
        return response.json()
