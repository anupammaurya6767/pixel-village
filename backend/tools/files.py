# ~/village/tools/files.py

import os
import pathlib
from typing import Optional

WORKSPACE_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'workspaces')
MAX_FILE_SIZE_BYTES = 1_000_000  # 1MB limit per file

def _agent_workspace(agent_id: str) -> pathlib.Path:
    """Return and create the agent's workspace directory."""
    ws = pathlib.Path(WORKSPACE_ROOT) / agent_id
    ws.mkdir(parents=True, exist_ok=True)
    return ws

def write_file(agent_id: str, filename: str, content: str) -> dict:
    """Write a file to agent's workspace. filename must not contain path separators."""
    filename = (filename or '').strip()

    if not filename:
        return {'success': False, 'error': 'Filename required'}

    if filename in {'.', '..'}:
        return {'success': False, 'error': 'Invalid filename'}

    if '/' in filename or '..' in filename:
        return {'success': False, 'error': 'Invalid filename: no path separators allowed'}
    ws = _agent_workspace(agent_id)
    filepath = ws / filename
    if len(content.encode()) > MAX_FILE_SIZE_BYTES:
        return {'success': False, 'error': 'File too large (max 1MB)'}
    content = content.replace('\\n', '\n').replace('\\t', '\t')
    filepath.write_text(content, encoding='utf-8')
    return {'success': True, 'path': str(filepath), 'bytes_written': len(content)}

def read_file(agent_id: str, filename: str) -> dict:
    """Read a file from agent's workspace."""
    if '/' in filename or '..' in filename:
        return {'success': False, 'content': '', 'error': 'Invalid filename'}
    ws = _agent_workspace(agent_id)
    filepath = ws / filename
    if not filepath.exists():
        return {'success': False, 'content': '', 'error': f'{filename} not found'}
    content = filepath.read_text(encoding='utf-8')
    return {'success': True, 'content': content, 'bytes': len(content)}

def list_files(agent_id: str) -> dict:
    """List all files in agent's workspace."""
    ws = _agent_workspace(agent_id)
    files = [
        {'name': f.name, 'bytes': f.stat().st_size, 'modified': f.stat().st_mtime}
        for f in ws.iterdir() if f.is_file()
    ]
    return {'agent_id': agent_id, 'files': files}
