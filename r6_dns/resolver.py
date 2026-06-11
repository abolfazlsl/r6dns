import random
import socket
import struct
import time

from r6_dns.config import (
    BLOCKED_IP_PREFIXES,
    KNOWN_BLOCK_IPS,
    TCP_TEST_PORT,
)


def is_blocked_ip(ip: str) -> bool:
    if ip in KNOWN_BLOCK_IPS:
        return True
    return any(ip.startswith(prefix) for prefix in BLOCKED_IP_PREFIXES)


def is_dns_server_ip(ip: str) -> bool:
    """True if ip is a known resolver address (10.x resolvers are valid in Iran)."""
    return bool(ip)


def is_poisoned_resolve(ip: str) -> bool:
    """True when a lookup answer looks like filtering/sinkhole, not the resolver itself."""
    return is_blocked_ip(ip)


def _encode_name(domain: str) -> bytes:
    domain = domain.strip().rstrip(".")
    parts = domain.split(".")
    out = b""
    for part in parts:
        label = part.encode("ascii", errors="ignore")
        if not label or len(label) > 63:
            raise ValueError(f"Invalid DNS label: {part!r}")
        out += struct.pack("B", len(label)) + label
    return out + b"\x00"


def _read_name(data: bytes, offset: int) -> tuple[str, int]:
    labels: list[str] = []
    jumped = False
    jump_offset = offset
    max_jumps = 8

    while True:
        if offset >= len(data):
            break
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0:
            if offset + 1 >= len(data):
                break
            pointer = ((length & 0x3F) << 8) | data[offset + 1]
            if not jumped:
                jump_offset = offset + 2
            offset = pointer
            jumped = True
            max_jumps -= 1
            if max_jumps <= 0:
                break
            continue
        offset += 1
        end = offset + length
        if end > len(data):
            break
        labels.append(data[offset:end].decode("ascii", errors="ignore"))
        offset = end

    name = ".".join(x for x in labels if x)
    return name, (jump_offset if jumped else offset)


def _parse_answers(data: bytes, answer_count: int, offset: int) -> list[str]:
    ips: list[str] = []
    for _ in range(answer_count):
        if offset >= len(data):
            break
        _name, offset = _read_name(data, offset)
        if offset + 10 > len(data):
            break
        rtype, rclass, _ttl, rdlength = struct.unpack("!HHIH", data[offset : offset + 10])
        offset += 10
        rdata = data[offset : offset + rdlength]
        offset += rdlength
        if rtype == 1 and rclass == 1 and len(rdata) == 4:
            ips.append(".".join(str(b) for b in rdata))
    return ips


def resolve_udp(dns_server: str, domain: str, timeout: float = 3.0) -> tuple[float | None, list[str]]:
    dns_server = dns_server.strip()
    domain = domain.strip()
    tid = random.randint(0, 65535)
    header = struct.pack("!HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    packet = header + _encode_name(domain) + struct.pack("!HH", 1, 1)

    start = time.perf_counter()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(timeout)
        sock.sendto(packet, (dns_server, 53))
        data, _addr = sock.recvfrom(4096)
    except Exception:
        return None, []
    finally:
        sock.close()

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    if len(data) < 12:
        return None, []

    resp_tid, flags, _qd, ancount, _ns, _ar = struct.unpack("!HHHHHH", data[:12])
    if resp_tid != tid or (flags & 0x000F) != 0:
        return None, []

    offset = 12
    _qname, offset = _read_name(data, offset)
    if offset + 4 > len(data):
        return None, []
    offset += 4  # qtype + qclass

    ips = _parse_answers(data, ancount, offset)
    if not ips:
        return None, []
    return elapsed_ms, ips


def resolve_with_server(dns_server: str, domain: str, timeout: int = 8) -> tuple[float | None, list[str]]:
    """Resolve A records via direct UDP query to the given resolver."""
    return resolve_udp(dns_server, domain, timeout=float(timeout))


def tcp_connect_ms(ip: str, port: int = TCP_TEST_PORT, timeout: float = 2.5) -> float | None:
    start = time.perf_counter()
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            pass
        return round((time.perf_counter() - start) * 1000.0, 2)
    except Exception:
        return None
