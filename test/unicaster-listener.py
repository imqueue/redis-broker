"""Listens to one unicaster broker until it announces `down`, and reports how
many source ports its announcements came from.

    unicaster-listener.py <udp port> <proxy port> <certificate directory>

The module asks https://kubernetes.default.svc for the pods to announce to. This
is also that API, answering with 127.0.0.1 alone. It is reached as an HTTPS proxy,
because the address is fixed and port 443 of the host is not ours to take.
"""
import json
import socket
import ssl
import sys
import threading

udp_port, proxy_port, certs = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]

pods = json.dumps({"items": [{"status": {"phase": "Running", "podIP": "127.0.0.1"}}]})
response = (
    "HTTP/1.1 200 OK\r\nConnection: close\r\n"
    f"Content-Length: {len(pods)}\r\n\r\n{pods}"
).encode()

tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
tls.load_cert_chain(f"{certs}/server.crt", f"{certs}/server.key")


def read_head(conn):
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = conn.recv(4096)
        if not chunk:
            break
        head += chunk


def serve(listener):
    while True:
        conn, _ = listener.accept()
        try:
            read_head(conn)
            conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            with tls.wrap_socket(conn, server_side=True) as api:
                read_head(api)
                api.sendall(response)
        except OSError:
            pass


udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("127.0.0.1", udp_port))
udp.settimeout(15)
threading.Thread(
    target=serve,
    args=(socket.create_server(("127.0.0.1", proxy_port)),),
    daemon=True,
).start()

seen, ports = {"up": 0, "down": 0}, set()

try:
    while not seen["down"]:
        data, source = udp.recvfrom(512)
        seen[data.decode().split("\t")[2]] += 1
        ports.add(source[1])
except TimeoutError:
    pass

up = "several" if seen["up"] > 2 else seen["up"]
print(f"{up} up, {seen['down']} down, source ports: {len(ports)}")
