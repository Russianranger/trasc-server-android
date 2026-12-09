"""Execute a Linux build command with network syscalls denied in its process tree."""
import ctypes
import errno
import os
import platform
import socket
import sys

# Native 64-bit ARM for the handset, x86-64 for host qualification. Deny
# alternate syscall ABIs as well. seccomp_data.arch and nr are 32-bit words.
ARCHITECTURES = {
    'aarch64': (0xc00000b7, 198, 203),
    'x86_64': (0xc000003e, 41, 42),
}

class Instruction(ctypes.Structure):
    _fields_ = [('code', ctypes.c_ushort), ('jt', ctypes.c_ubyte),
                ('jf', ctypes.c_ubyte), ('k', ctypes.c_uint32)]

class Program(ctypes.Structure):
    _fields_ = [('length', ctypes.c_ushort), ('instructions', ctypes.POINTER(Instruction))]


def restrict():
    machine = platform.machine()
    if machine not in ARCHITECTURES or sys.byteorder != 'little':
        raise RuntimeError('The offline compiler needs the supported 64-bit Linux runtime')
    arch, socket_nr, connect_nr = ARCHITECTURES[machine]
    deny = 0x00050000 | errno.EPERM  # SECCOMP_RET_ERRNO
    allow = 0x7fff0000
    code = [
        (0x20, 0, 0, 4),              # LD W ABS seccomp_data.arch
        (0x15, 1, 0, arch),           # JEQ
        (0x06, 0, 0, deny),
        (0x20, 0, 0, 0),              # LD W ABS seccomp_data.nr
        (0x35, 0, 1, 0x40000000),     # JGE x32 syscall bit
        (0x06, 0, 0, deny),
    ]
    # Block network sockets, connections over inherited sockets, and asynchronous
    # socket operations via new io_uring instances. Local unnamed pipes and
    # socketpair IPC between compiler processes remain available.
    for number in (socket_nr, connect_nr, 425):
        code.extend([(0x15, 0, 1, number), (0x06, 0, 0, deny)])
    code.append((0x06, 0, 0, allow))
    instructions = (Instruction * len(code))(*(Instruction(*row) for row in code))
    program = Program(len(code), instructions)
    libc = ctypes.CDLL(None, use_errno=True)
    if (libc.prctl(38, 1, 0, 0, 0) != 0 or  # PR_SET_NO_NEW_PRIVS
            libc.prctl(22, 2, ctypes.byref(program), 0, 0) != 0):  # PR_SET_SECCOMP, FILTER
        raise OSError(ctypes.get_errno(), 'Runtime could not enforce offline compilation')
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM):
            raise RuntimeError('The runtime did not enforce the offline compiler policy')
    except PermissionError:
        pass


def main(argv):
    try:
        restrict()
        if argv == ['--probe']:
            return 0
        os.environ['GIT_TERMINAL_PROMPT'] = '0'
        os.environ['GIT_ALLOW_PROTOCOL'] = 'file'
        os.execvp(argv[0], argv)
    except (OSError, RuntimeError, IndexError) as error:
        print(f'Offline compiler: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
