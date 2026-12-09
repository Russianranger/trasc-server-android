"""Run inside the freshly extracted ARM64 server image using the patched Termux PRoot."""
import errno
from pathlib import Path
import platform
import socket
import subprocess
import sys


def check_normal_loopback():
    with socket.socket() as listener, socket.socket() as client:
        listener.settimeout(5)
        client.settimeout(5)
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        client.connect(listener.getsockname())
        with listener.accept()[0] as peer:
            client.sendall(b'local world')
            assert peer.recv(11) == b'local world'


def require_denied_sockets():
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            with socket.socket(family, socket.SOCK_STREAM):
                raise AssertionError(f'Offline compiler descendant could open {family} socket')
        except OSError as error:
            assert error.errno == errno.EPERM, error


if __name__ == '__main__' and sys.argv[1:] == ['--verify-denied']:
    require_denied_sockets()
elif __name__ == '__main__':
    assert platform.machine() == 'aarch64'
    guard = [sys.executable, '-I', '/opt/trasc/offline_exec.py']
    check_normal_loopback()
    subprocess.run([*guard, '--probe'], check=True)

    # Both configure and compile spawn children that test the inherited restriction.
    src = Path('/work/project')
    src.mkdir()
    (src/'CMakeLists.txt').write_text('''cmake_minimum_required(VERSION 3.18)
project(offline_compile_probe LANGUAGES CXX)
execute_process(COMMAND /usr/bin/python3 /tests/integration_offline_proot.py --verify-denied
                COMMAND_ERROR_IS_FATAL ANY)
add_executable(probe probe.cpp)
add_custom_command(TARGET probe POST_BUILD COMMAND $<TARGET_FILE:probe> VERBATIM)
''')
    (src/'probe.cpp').write_text('''#include <sys/socket.h>
#include <cerrno>
int main() {
    const int fd = socket(AF_INET, SOCK_STREAM, 0);
    return fd < 0 && errno == EPERM ? 0 : 1;
}
''')
    build = '/work/build'
    subprocess.run([*guard, 'cmake', '-S', str(src), '-B', build, '-G', 'Ninja'], check=True)
    subprocess.run([*guard, 'cmake', '--build', build], check=True)
    assert Path(build,'probe').is_file()
    check_normal_loopback()
    print('PASS ARM64 PRoot offline CMake configure, C++ build, inherited socket denial and unaffected local server loopback')
