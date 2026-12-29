import socket
import sys

HOST = '192.168.42.201'

# Reject extra arguments so a stale `start <service>` call can't act on Strata.
if len(sys.argv) != 2 or sys.argv[1] not in {'start', 'stop', 'state', 'ready'}:
    raise SystemExit('Usage: strata-control.py start|stop|state|ready')
operation = sys.argv[1]


def fail(error):
    if operation in {'state', 'ready'}:
        print('unavailable')
        raise SystemExit(0)
    raise SystemExit(str(error)) from error


# Importing paramiko costs ~0.4s of CPU, so only do it once the PC has answered.
try:
    sock = socket.create_connection((HOST, 22), timeout=4)
except OSError as error:
    fail(error)

import paramiko  # noqa: E402

try:
    with sock, paramiko.SSHClient() as client:
        client.load_host_keys('/config/.ssh/strata_known_hosts')
        client.connect(
            HOST, username='manton', sock=sock,
            key_filename='/config/.ssh/strata_ed25519',
            look_for_keys=False, allow_agent=False,
            timeout=4, banner_timeout=4, auth_timeout=4,
        )
        stdin, stdout, stderr = client.exec_command(operation, timeout=5)
        with stdin, stdout, stderr:
            output = stdout.read().decode().strip()
            status = stdout.channel.recv_exit_status()
            error_output = stderr.read().decode().strip() if status else ''
        if operation == 'ready' and status in {0, 7, 22, 28, 52, 56}:
            print('on' if status == 0 else 'off')
        elif status:
            raise RuntimeError(error_output or f'SSH command exited {status}')
        elif output:
            print(output)
except (OSError, paramiko.SSHException, RuntimeError) as error:
    fail(error)
