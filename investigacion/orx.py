"""Optional, identifier-only reader for trusted academic results (POSIX)."""

import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from .models import AcademicResult

TIMEOUT_SECONDS = 15
MAX_BYTES = 1024 * 1024

# Apply hard limits before exec without running preexec_fn in a threaded worker.
_LAUNCH = '''
import os, resource, sys
for kind, limit in (
    (resource.RLIMIT_CORE, 0),
    (resource.RLIMIT_CPU, 10),
    (resource.RLIMIT_AS, 1024 ** 3),
    (resource.RLIMIT_FSIZE, int(sys.argv[1])),
):
    resource.setrlimit(kind, (limit, limit))
os.execv(sys.argv[2], sys.argv[2:])
'''


def _target(result: AcademicResult) -> tuple[str, str] | None:
    # Deliberately narrower than DOI syntax: no extra path segments or escapes.
    if result.doi:
        if re.fullmatch(r'10\.[0-9]{4,9}/[A-Za-z0-9][A-Za-z0-9._()-]{0,199}', result.doi):
            return 'openalex', result.doi.lower()
    elif result.pmid and re.fullmatch(r'[1-9][0-9]{0,8}', result.pmid):
        return 'pubmed', result.pmid
    return None


def _abstract(output: str, source: str, identifier: str) -> str | None:
    if re.search(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]', output):
        return None
    header, _, body = output.partition('\n\n')
    title, *metadata = header.split('\n')
    if not title.startswith('# ') or not title[2:].strip() or not body.strip():
        return None
    expected = (
        f'DOI: https://doi.org/{identifier}' if source == 'openalex'
        else f'PubMed: https://pubmed.ncbi.nlm.nih.gov/{identifier}/'
    )
    label = expected.split(':', 1)[0].lower()
    identities = [line.lower() for line in metadata if line.strip().lower().startswith(label + ':')]
    if identities != [expected.lower()]:
        return None
    content = body.strip().lower()
    if not any(c.isalpha() for c in content) or content.startswith((
        '(no abstract', 'no abstract', 'pdf:', 'doi:', 'pubmed:', 'full text:', 'error:',
        'https://', 'http://', '# ',
    )) or content in {'n/a', 'none', 'null', 'abstract', 'abstract:'}:
        return None
    return body


class OrxReader:
    """The administrator supplies the trusted binary; never use a request parameter."""

    def __init__(self, absolute_executable_path: str | Path):
        self._binary = Path(absolute_executable_path)
        if not self._binary.is_absolute():
            raise ValueError('Expected an absolute orx executable path')

    def __call__(self, result: AcademicResult) -> tuple[str, str] | None:
        target = _target(result)
        if not target or os.name != 'posix':
            return None
        try:
            if not self._binary.is_file() or not os.access(self._binary, os.X_OK):
                return None
            with tempfile.TemporaryDirectory() as home:
                data = self._run(home, *target)
            body = _abstract(data.decode('utf-8'), *target)
            return ('resumen', body) if body else None
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    def _run(self, home: str, source: str, identifier: str) -> bytes:
        command = [
            sys.executable, '-I', '-S', '-B', '-c', _LAUNCH, str(MAX_BYTES + 1),
            self._binary, 'paper', identifier, '--source', source, '--full',
        ]
        env = {'HOME': home, 'TMPDIR': home, 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
        # An anonymous file plus RLIMIT_FSIZE bounds output even before Python reads it.
        with tempfile.TemporaryFile(dir=home) as output, subprocess.Popen(
            command, cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=output,
            stderr=subprocess.DEVNULL, start_new_session=True, umask=0o077,
        ) as process:
            try:
                if process.wait(timeout=TIMEOUT_SECONDS) != 0:
                    return b''
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                raise
            output.seek(0)
            data = output.read(MAX_BYTES + 1)
            return data if len(data) <= MAX_BYTES else b''
