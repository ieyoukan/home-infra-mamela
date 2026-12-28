"""Compare production declarations at the PR merge base and HEAD, not live state."""
from collections import Counter
from difflib import unified_diff
from html import escape
from pathlib import Path
import io
import json
import os
import subprocess as sp
import sys
import tarfile
from tempfile import TemporaryDirectory
import tomllib


def output(*args, cwd=None, env=None):
    return sp.check_output(args, cwd=cwd, env=env)


def stacks(root):
    return {manifest.parent.relative_to(root) for manifest in root.glob('prod/*/Pome.toml')
            if tomllib.loads(manifest.read_text()).get('build', {}).get('target') == 'wasm'}


def evaluate(stack, directory):
    if not directory:
        return set(), [], True
    lock = directory / 'Pome.lock'
    before = lock.read_bytes() if lock.exists() else None
    emela = str(Path(os.environ['MAMELA_TOOLCHAIN_DIR']) / 'emela')
    output(emela, 'pome', 'install', cwd=directory)
    if not lock.exists() or lock.read_bytes() != before:
        raise ValueError(f'{stack}: Pome.lock changed during install; commit the resolved lock')
    output(emela, 'pome', 'verify', cwd=directory)

    offline = dict(os.environ, EMELA_POMEPROXY='off')
    graph = json.loads(output('mamela', 'eval', '--json', '.', cwd=directory, env=offline))
    raw_caps = output('mamela', 'caps', '.', cwd=directory, env=offline)
    caps = set(line for line in raw_caps.decode().splitlines()
               if line and not line.startswith(('#', 'mamela-caps/')))
    cap_lock = directory / 'mamela.caps'
    return (caps, json.dumps(graph, indent=2, sort_keys=True, ensure_ascii=False).splitlines(),
            cap_lock.exists() and cap_lock.read_bytes() == raw_caps)


def show(lines):
    print('<pre>' + escape('\n'.join(lines)) + '</pre>\n')


def report(base, changed, before, after):
    old, new = stacks(before), stacks(after)
    affected = old | new if Path('prod/common') in changed else (old | new) & changed
    print('## Mamela PR review: 宣言の差分と最小権限\n')
    print(f'比較元: `{base}`。実サーバーに通信せず、宣言から決まる Graph の差分と、'
          '宣言が必要とする最小権限（`mamela.caps`）の増減をレビューします。'
          'ネットワークはコード・ツール・依存の取得に使い、実環境の観測や資格情報は不要です。\n')
    print('これは実状態との差分ではありません。mamelacd の commit status で同期結果を確認し、'
          '実状態との差分は Control Plane の plan を読んで、承認が必要ならそこで判断します。'
          'CI は実 plan・適用・承認を実行しません。\n')
    if not affected:
        print('No changed production stacks.')
    valid = True
    for stack in sorted(affected):
        print(f'### {escape(str(stack))}\n')
        a, graph_a, lock_a = evaluate(stack, before / stack if stack in old else None)
        b, graph_b, lock_b = evaluate(stack, after / stack if stack in new else None)
        for side, matches in [('base', lock_a), ('head', lock_b)]:
            if not matches:
                print(f'{side}: mamela.caps does not match generated capabilities. '
                      f'Run `mamela caps --write {escape(str(stack))}` and review the lock.\n')
                valid = False
        print('Capability changes (generated `mamela.caps`):\n')
        changes = [(sign, sorted(lines)) for sign, lines in [('+', b - a), ('-', a - b)]]
        counts = [f'{sign}{count} {kind}' for sign, lines in changes
                  for kind, count in sorted(Counter(line.split()[0] for line in lines).items())]
        print(', '.join(counts) or 'Unchanged.', end='\n\n')
        if counts:
            show(sign + line for sign, lines in changes for line in lines)
        print('Desired graph changes (`mamela eval --json`, not a plan):\n')
        diff = list(unified_diff(graph_a, graph_b, 'base', 'head', lineterm=''))
        if diff:
            show(diff)
        else:
            print('Unchanged.\n')
    return valid


def main(ref):
    base_ref = output('git', 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}').decode().strip()
    base = output('git', 'merge-base', base_ref, 'HEAD').decode().strip()
    names = output('git', 'diff', '--no-renames', '--name-only', '-z', base, 'HEAD', '--', 'prod/')
    changed = {Path(*Path(os.fsdecode(name)).parts[:2]) for name in names.split(b'\0') if name}
    with TemporaryDirectory() as temporary:
        snapshots = [Path(temporary, side) for side in ['base', 'head']]
        if changed:
            for rev, dest in zip([base, 'HEAD'], snapshots):
                archive = output('git', 'archive', rev)
                with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
                    tree.extractall(dest, filter='data')
        return 0 if report(base, changed, *snapshots) else 1


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1]))
    except (sp.CalledProcessError, ValueError) as error:
        print(f'Review incomplete: {escape(str(error))}. See the job log.\n')
        sys.exit(1)
