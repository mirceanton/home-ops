import sys

import paramiko

operation = sys.argv[1]
service = sys.argv[2] if len(sys.argv) > 2 else 'strata'
if service not in {'strata', 'embeddings', 'reranker', 'speaches', 'unsloth'}:
    raise SystemExit('Unknown Local AI service')
if operation not in {'start', 'stop', 'state', 'ready'}:
    raise SystemExit('Unknown Local AI operation')

command = operation if service == 'strata' else f'{service}:{operation}'

try:
    with paramiko.SSHClient() as client:
        client.load_host_keys('/config/.ssh/strata_known_hosts')
        client.connect(
            '192.168.42.201', username='manton',
            key_filename='/config/.ssh/strata_ed25519',
            look_for_keys=False, allow_agent=False,
            timeout=4, banner_timeout=4, auth_timeout=4,
        )
        stdin, stdout, stderr = client.exec_command(command, timeout=5)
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
    if operation in {'state', 'ready'}:
        print('unavailable')
    else:
        raise SystemExit(str(error)) from error