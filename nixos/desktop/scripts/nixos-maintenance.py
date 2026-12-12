"""Build isolated update candidates; deploy only through an explicit command."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request

REPO = Path('/etc/nixos')
STATE = Path('/var/lib/nixos-update-check')
SERVICES = ['jellyfin', 'radarr', 'sonarr', 'jackett', 'bazarr',
            'transmission', 'vaultwarden', 'home-assistant', 'chords', 'spliit']


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def source_files():
    # Include tracked modifications and staged new files, never ignored secrets.
    names = subprocess.check_output(['git', '-c', f'safe.directory={REPO}', '-C', str(REPO), 'ls-files', '-z'])
    return [Path(os.fsdecode(p)) for p in names.split(b'\0') if p]


def source_digest():
    digest = hashlib.sha256()
    for rel in sorted(source_files()):
        path = REPO / rel
        digest.update(os.fsencode(rel) + b'\0')
        if path.is_symlink():
            digest.update(b'link\0' + os.fsencode(os.readlink(path)))
        elif path.exists():
            digest.update(str(path.stat().st_mode).encode() + path.read_bytes())
        else:
            digest.update(b'deleted')
    return digest.hexdigest()


def save(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2) + '\n')
    temp.replace(path)


def check():
    # Bound retained build roots; deployment backups are never auto-deleted.
    previous = sorted((STATE / 'candidates').glob('*'))
    for old in previous[:-3]:
        if old.is_dir() and not (old / 'backup').exists():
            shutil.rmtree(old)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    candidate = STATE / 'candidates' / stamp
    source = candidate / 'source'
    source.mkdir(parents=True)
    report = {'candidate': str(candidate), 'status': 'building',
              'previous_system': os.path.realpath('/run/current-system')}
    save(STATE / 'latest.json', report)
    try:
        report['source_digest'] = source_digest()
        report['source_changes'] = output('git', '-c', f'safe.directory={REPO}', '-C', str(REPO), 'status', '--short')
        for rel in source_files():
            src = REPO / rel
            if src.exists() or src.is_symlink():
                dst = source / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst, follow_symlinks=False)
        if source_digest() != report['source_digest']:
            raise RuntimeError('Source changed during snapshot; rerun the check')
        shutil.copy2(source / 'flake.lock', candidate / 'original-flake.lock')
        # All inputs, including nixpkgs-unstable; never mutate the user's lock.
        run('nix', 'flake', 'update', '--flake', str(source))
        with (candidate / 'lock.diff').open('w') as log:
            result = subprocess.run(['diff', '-u', str(candidate / 'original-flake.lock'),
                                     str(source / 'flake.lock')], stdout=log)
            if result.returncode not in (0, 1):
                raise RuntimeError('Could not compare lock files')
        run('nix', 'build', f'path:{source}#nixosConfigurations.nixos.config.system.build.toplevel',
            '--out-link', str(candidate / 'system'), '--print-build-logs',
            '--max-jobs', '1', '--cores', '2')
        report.update(status='ready', system=os.path.realpath(candidate / 'system'))
    except BaseException as exc:
        report.update(status='failed', error=str(exc))
        raise
    finally:
        save(candidate / 'report.json', report)
        save(STATE / 'latest.json', report)
        print(json.dumps(report, indent=2), flush=True)


def active(name):
    return subprocess.run(['systemctl', 'is-active', '--quiet', name]).returncode == 0


def backup(candidate):
    dest = candidate / 'backup'
    dest.mkdir(mode=0o700)  # Refuse reusing a previous deployment backup.
    paths = [p for p in ['/srv/data', '/var/lib/transmission', '/var/lib/hass']
             if Path(p).exists()]
    size = sum(int(output('du', '-sb', p).split()[0]) for p in paths)
    if shutil.disk_usage(STATE).free < size * 2 + 5 * 1024**3:
        raise RuntimeError('Insufficient free space for a pre-deployment backup')
    # Logical PostgreSQL backup works across major-version changes. Use the
    # installed client, rather than the candidate's possibly newer client.
    if active('postgresql.service'):
        with (dest / 'postgresql.sql').open('wb') as dump:
            run('/run/current-system/sw/bin/runuser', '-u', 'postgres', '--',
                '/run/current-system/sw/bin/pg_dumpall', stdout=dump)
    running = [s + '.service' for s in SERVICES if active(s + '.service')]
    restart_timer = active('transmission-restart.timer')
    try:
        if restart_timer:
            run('systemctl', 'stop', 'transmission-restart.timer')
        if running:
            run('systemctl', 'stop', *running)
        run('tar', '--acls', '--xattrs', '-czf', str(dest / 'service-state.tar.gz'),
            '-C', '/', *[p.lstrip('/') for p in paths])
        run('tar', '-tzf', str(dest / 'service-state.tar.gz'), stdout=subprocess.DEVNULL)
        run('tar', '-czf', str(dest / 'nixos-config.tar.gz'), '-C', '/etc', 'nixos')
        (dest / 'previous-system').write_text(os.path.realpath('/run/current-system') + '\n')
    finally:
        if running:
            run('systemctl', 'start', *running)
        if restart_timer:
            run('systemctl', 'start', 'transmission-restart.timer')
    return dest


def deploy(candidate):
    candidate = Path(candidate).resolve()
    if candidate.parent != (STATE / 'candidates').resolve():
        raise RuntimeError('Choose a candidate from the maintenance state directory')
    report = json.loads((candidate / 'report.json').read_text())
    if report['status'] != 'ready' or source_digest() != report['source_digest']:
        raise RuntimeError('Candidate is not ready or source changed; run a new check')
    if os.path.realpath('/run/current-system') != report['previous_system']:
        raise RuntimeError('Running system changed since the check; build a new candidate')
    watched = [s + '.service' for s in SERVICES + ['nginx', 'cloudflared-tunnel', 'postgresql']
               if active(s + '.service')]
    previous_failed = set(output('systemctl', '--failed', '--no-legend', '--plain').splitlines())
    dest = backup(candidate)
    if source_digest() != report['source_digest']:
        raise RuntimeError('Source changed during backup; build a new candidate')
    # Test activation first; no automatic database downgrade on failed health checks.
    report.update(status='deploying', backup=str(dest))
    save(candidate / 'report.json', report)
    try:
        system = report['system']
        run(system + '/bin/switch-to-configuration', 'test')
        for attempt in range(30):
            try:
                if not all(active(s) for s in watched):
                    raise RuntimeError('A previously running service is not active')
                if 'jellyfin.service' in watched:
                    with urllib.request.urlopen('http://127.0.0.1:8096/health', timeout=5) as response:
                        if response.status != 200:
                            raise RuntimeError('Jellyfin health check failed')
                if 'spliit.service' in watched:
                    urllib.request.urlopen('http://127.0.0.1:3100/api/health/readiness', timeout=5).close()
                break
            except Exception:
                if attempt == 29:
                    raise
                time.sleep(5)
        failed = set(output('systemctl', '--failed', '--no-legend', '--plain').splitlines())
        if failed - previous_failed:
            raise RuntimeError('New failed units: ' + '; '.join(failed - previous_failed))
        run('nix-env', '--profile', '/nix/var/nix/profiles/system', '--set', system)
        run(system + '/bin/switch-to-configuration', 'boot')
        if source_digest() == report['source_digest']:
            shutil.copy2(candidate / 'source/flake.lock', REPO / 'flake.lock')
        else:
            report['warning'] = 'Source changed during activation; lock file was not overwritten'
        report['status'] = 'deployed'
    except BaseException as exc:
        report.update(status='deployment-failed', error=str(exc))
        raise
    finally:
        save(candidate / 'report.json', report)
        save(STATE / 'latest.json', report)
        print(json.dumps(report, indent=2), flush=True)


def main():
    # A root-run git status must not refresh/re-own the user's Git index.
    os.environ['GIT_OPTIONAL_LOCKS'] = '0'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'status', 'deploy'])
    parser.add_argument('candidate', nargs='?')
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error('Run with sudo; candidates and backups are root-only')
    os.umask(0o077)
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == 'status':
        print((STATE / 'latest.json').read_text() if (STATE / 'latest.json').exists()
              else 'No update check has run yet.')
        return
    with (STATE / 'lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == 'check':
            check()
        elif not args.candidate:
            parser.error('deploy requires the exact reviewed candidate directory')
        else:
            deploy(args.candidate)


if __name__ == '__main__':
    main()
