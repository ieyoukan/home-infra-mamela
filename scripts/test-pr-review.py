"""Offline review smoke test against a real, fixed declaration tree."""
import io
from html import unescape
from pathlib import Path
import subprocess as sp
import sys
import tarfile
from tempfile import TemporaryDirectory

review = Path(__file__).with_name('pr-review.py').resolve()
fixture = 'aaf3bbaca7c679bf00068d0812a98f3fd94198ed'
with TemporaryDirectory() as directory:
    def git(*args):
        return sp.check_output(['git', '-C', directory, *args], text=True).strip()

    archive = sp.check_output(['git', 'archive', fixture, 'prod'])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
        tree.extractall(directory, filter='data')
    git('init', '-q')
    git('add', '.')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'base')
    # Touch common to exercise fan-out, and remove a stack to exercise one-sided diffs.
    common = Path(directory, 'prod/common/src/lib.emel')
    common.write_text(common.read_text() + '\n')
    git('rm', '-qr', 'prod/guests')
    nginx = Path(directory, 'prod/nginx/src/main.emel')
    nginx.write_text(nginx.read_text().replace('m.package("nginx")', 'm.package("nginx")\n  m.package("curl")'))
    git('add', '.')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'head')
    result = sp.run([sys.executable, review, 'HEAD^'], cwd=directory, text=True, capture_output=True)
    assert 'mamela.caps does not match' in result.stdout and result.returncode == 1, result
    assert '### prod/k3s' in result.stdout and '### prod/guests' in result.stdout, result.stdout
    assert '+1 resource' in result.stdout and '+resource NodePackage nginx/curl' in result.stdout, result.stdout
    assert '+      "name": "nginx/curl"' in unescape(result.stdout), result.stdout
    sp.run(['mamela', 'caps', '--write', 'prod/nginx'], cwd=directory, check=True)
    git('add', '.')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qam', 'update caps')
    sp.run([sys.executable, review, 'HEAD~2'], cwd=directory, check=True, stdout=sp.DEVNULL)
    summary = sp.check_output([sys.executable, review, 'HEAD'], cwd=directory, text=True)
    assert 'No changed production stacks' in summary
    assert '実サーバーに通信せず' in summary and '最小権限' in summary and 'Control Plane の plan' in summary
print('PR review smoke test passed')
