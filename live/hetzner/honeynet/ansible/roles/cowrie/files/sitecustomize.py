from cowrie.core import download
from OpenSSL import SSL
from twisted.internet.interfaces import IOpenSSLClientConnectionCreator
from twisted.web.client import BrowserLikePolicyForHTTPS
from twisted.web.iweb import IPolicyForHTTPS
from zope.interface import implementer


@implementer(IOpenSSLClientConnectionCreator)
class UnverifiedConnectionCreator:
    def __init__(self, verified_creator):
        self._verified_creator = verified_creator

    def clientConnectionForTLS(self, tls_protocol):
        connection = self._verified_creator.clientConnectionForTLS(tls_protocol)
        connection.set_verify(SSL.VERIFY_NONE, lambda *_: True)
        return connection


@implementer(IPolicyForHTTPS)
class UnverifiedPolicyForHTTPS:
    def __init__(self):
        self._verified_policy = BrowserLikePolicyForHTTPS()

    def creatorForNetloc(self, hostname, port):
        return UnverifiedConnectionCreator(self._verified_policy.creatorForNetloc(hostname, port))


# Python runs this file at startup. Only the Cowrie fetch commands read this name, so the
# output plugins still verify certificates.
download.BrowserLikePolicyForHTTPS = UnverifiedPolicyForHTTPS
