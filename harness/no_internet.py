"""Run a command that can reach nothing on the network except the given local ports.

    python3 no_internet.py 47811,47812 prime-agent ...

Two kernel features enforce this and are inherited by all child processes:
  - Landlock allows TCP connections to the listed ports only.
  - seccomp denies every non-TCP internet socket (no UDP, no DNS).
"""

import ctypes
import os
import struct
import sys

ports, command = [int(p) for p in sys.argv[1].split(",") if p], sys.argv[2:]
libc = ctypes.CDLL(None, use_errno=True)


def must(result):
    if result < 0:
        sys.exit(f"no_internet failed: {os.strerror(ctypes.get_errno())}")
    return result


# Landlock: syscalls 444/445/446; flag 2 = LANDLOCK_ACCESS_NET_CONNECT_TCP.
must(libc.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
rules = must(libc.syscall(444, struct.pack("QQ", 0, 2), 16, 0))
for port in ports:
    must(libc.syscall(445, rules, 2, struct.pack("QQ", 2, port), 0))
must(libc.syscall(446, rules, 0))

# seccomp BPF filter: allow AF_INET/AF_INET6 only for SOCK_STREAM + TCP (0 or 6).
LOAD, IS, MASK, RETURN = 0x20, 0x15, 0x54, 0x06
steps = [
    ("", LOAD, 4, "", ""), ("", IS, 0xC000003E, "call", "kill"),  # x86_64
    ("call", LOAD, 0, "", ""), ("", IS, 41, "family", "allow"),  # socket()
    ("family", LOAD, 16, "", ""), ("", IS, 2, "type", "ipv6"), ("ipv6", IS, 10, "type", "allow"),
    ("type", LOAD, 24, "", ""), ("", MASK, 0xF, "", ""), ("", IS, 1, "protocol", "deny"),
    ("protocol", LOAD, 32, "", ""), ("", IS, 0, "allow", "tcp"), ("tcp", IS, 6, "allow", "deny"),
    ("allow", RETURN, 0x7FFF0000, "", ""),
    ("deny", RETURN, 0x00050000 | 13, "", ""),  # EACCES
    ("kill", RETURN, 0x80000000, "", ""),
]  # fmt: skip
place = {label: i for i, (label, *_) in enumerate(steps)}
program = b"".join(
    struct.pack("HBBI", op, *(place[to] - i - 1 if to else 0 for to in (yes, no)), value)
    for i, (_, op, value, yes, no) in enumerate(steps)
)
buffer = ctypes.create_string_buffer(program)
must(libc.prctl(22, 2, struct.pack("HxxxxxxQ", len(steps), ctypes.addressof(buffer)), 0, 0))

os.execvp(command[0], command)
