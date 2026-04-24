import subprocess
import tempfile
import os
import uuid
from typing import Optional

SANDBOX_IMAGE = 'village-sandbox'
MAX_EXEC_SECONDS = 30       # hard timeout
MAX_OUTPUT_CHARS = 10_000   # truncate runaway output

def execute_code(
    code: str,
    language: str = 'python',
    agent_id: Optional[str] = None
) -> dict:
    """
    Execute code in a sandboxed Docker container.
    - No network access
    - Read-only filesystem (except /tmp)
    - Max 30 seconds, 256MB RAM
    - Container destroyed after execution
    """
    if language not in ('python', 'bash'):
        return {'success': False, 'output': '', 'error': f'Unsupported language: {language}'}

    # Write code to a temp file on the HOST (mounted into container)
    exec_id = str(uuid.uuid4())[:8]
    tmp_dir = f'/tmp/village-exec-{exec_id}'
    os.makedirs(tmp_dir, exist_ok=True)

    filename = 'code.py' if language == 'python' else 'code.sh'
    code_path = os.path.join(tmp_dir, filename)
    with open(code_path, 'w') as f:
        f.write(code)

    try:
        if language == 'python':
            cmd = [
                'docker', 'run', '--rm',
                '--network', 'none',          # NO network
                '--memory', '256m',            # 256MB RAM limit
                '--cpus', '0.5',              # half a CPU core
                '--read-only',                 # read-only filesystem
                '--tmpfs', '/tmp:size=64m',   # writable /tmp only
                '-v', f'{code_path}:/code/code.py:ro',  # mount code
                SANDBOX_IMAGE,
                '/code/code.py'
            ]
        else:  # bash
            cmd = [
                'docker', 'run', '--rm',
                '--network', 'none',
                '--memory', '128m',
                '--cpus', '0.25',
                '--read-only',
                '--tmpfs', '/tmp:size=32m',
                '-v', f'{code_path}:/code/code.sh:ro',
                'bash:5.2',
                'bash', '/code/code.sh'
            ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=MAX_EXEC_SECONDS
        )

        output = result.stdout + result.stderr
        output = output[:MAX_OUTPUT_CHARS]

        return {
            'success': result.returncode == 0,
            'output': output,
            'error': result.stderr[:2000] if result.returncode != 0 else '',
            'exit_code': result.returncode,
            'agent_id': agent_id,
        }

    except subprocess.TimeoutExpired:
        return {'success': False, 'output': '', 'error': f'Execution timed out after {MAX_EXEC_SECONDS}s'}
    finally:
        # Clean up temp dir
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)
