import ipaddress
import socket
import requests

from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.util.connection import create_connection


def get_public_ips(host: str) -> list[str]:
    ips = list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(host, None)))
    for ip in ips:
        address = ipaddress.ip_address(ip.split("%")[0])
        if not address.is_global or address.is_multicast:
            raise ValueError("URLs to internal addresses are not allowed!")
    return ips


class SafeConnection:
    def _new_conn(self):
        error = None
        for ip in get_public_ips(self.host):
            try:
                return create_connection((ip, self.port), self.timeout, socket_options=self.socket_options)
            except OSError as e:
                error = e
        raise error


class SafeHTTP(SafeConnection, HTTPConnection):
    pass


class SafeHTTPS(SafeConnection, HTTPSConnection):
    pass


class SafeHTTPPool(HTTPConnectionPool):
    ConnectionCls = SafeHTTP


class SafeHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = SafeHTTPS


class SafeAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": SafeHTTPPool, "https": SafeHTTPSPool}


def safe_get(url: str, **kwargs):
    with requests.Session() as session:
        session.trust_env = False
        session.mount("http://", SafeAdapter())
        session.mount("https://", SafeAdapter())
        return session.get(url, **kwargs)
