"""Linux-only network denial for a dedicated local inference process."""

import ctypes
import errno
import socket
import sys


def deny_network():
    """Apply before loading a model runtime. The filter lasts for the process lifetime."""
    if sys.platform != "linux" or "onnxruntime" in sys.modules:
        raise RuntimeError("Start a clean, dedicated Linux interpreter")
    sec = ctypes.CDLL("libseccomp.so.2")
    sec.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(sec.seccomp_init(0x7FFF0000))  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("Cannot initialize the offline filter")
    try:
        if sec.seccomp_attr_set(ctx, 4, 1) != 0:  # SCMP_FLTATR_CTL_TSYNC
            raise RuntimeError("Cannot synchronize worker threads")
        for name in ("socket socketpair connect bind listen accept accept4 sendto sendmsg sendmmsg "
                     "recvfrom recvmsg recvmmsg io_uring_setup io_uring_enter io_uring_register").split():
            code = sec.seccomp_syscall_resolve_name(name.encode("ascii"))
            if code < 0 or sec.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, code, 0):
                raise RuntimeError("Cannot configure the offline filter")
        if sec.seccomp_load(ctx):
            raise RuntimeError("Cannot activate offline execution")
    finally:
        sec.seccomp_release(ctx)
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
        try:
            with socket.socket(family):
                raise RuntimeError("Network isolation check failed")
        except PermissionError as error:
            if error.errno != errno.EPERM:
                raise
