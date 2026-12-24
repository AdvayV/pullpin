"""Can this runtime complete a TLS handshake using an RSA certificate?"""

import os
import ssl

base = os.path.join(os.environ["PULLPIN_SHARED"], "rsa")
to_server, to_client = ssl.MemoryBIO(), ssl.MemoryBIO()
server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
server_context.load_cert_chain(base + ".pem", base + ".key")
client_context = ssl.create_default_context(cafile=base + ".pem")
client = client_context.wrap_bio(to_client, to_server, server_hostname="localhost")
server = server_context.wrap_bio(to_server, to_client, server_side=True)

waiting = [client, server]
for _ in range(10):
    for side in list(waiting):
        try:
            side.do_handshake()
            waiting.remove(side)
        except ssl.SSLWantReadError:
            pass
assert not waiting, "the handshake never finished"
