import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('maintenance', Path(__file__).with_name('nixos-maintenance.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class MaintenanceTests(unittest.TestCase):
    def test_changed_source_never_backs_up_or_activates(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            candidate = state / 'candidates' / 'test'
            candidate.mkdir(parents=True)
            (candidate / 'report.json').write_text(json.dumps({'status': 'ready', 'source_digest': 'old'}))
            with patch.object(m, 'STATE', state), patch.object(m, 'source_digest', return_value='new'), \
                    patch.object(m, 'backup') as backup, patch.object(m, 'run') as run:
                with self.assertRaisesRegex(RuntimeError, 'source changed'):
                    m.deploy(candidate)
                backup.assert_not_called()
                run.assert_not_called()

    def test_failed_update_preserves_checkout_and_reports_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            state = Path(tmp) / 'state'
            repo.mkdir()
            state.mkdir()
            (repo / 'flake.lock').write_text('original')
            with patch.object(m, 'STATE', state), patch.object(m, 'REPO', repo), \
                    patch.object(m, 'source_files', return_value=[Path('flake.lock')]), \
                    patch.object(m, 'output', return_value=''), \
                    patch.object(m, 'run', side_effect=RuntimeError('network failed')):
                with self.assertRaisesRegex(RuntimeError, 'network failed'):
                    m.check()
                self.assertEqual((repo / 'flake.lock').read_text(), 'original')
                report = json.loads((state / 'latest.json').read_text())
                self.assertEqual(report['status'], 'failed')
                self.assertFalse((Path(report['candidate']) / 'system').exists())

    def test_failed_archive_restarts_stopped_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp)
            calls = []

            def fake_run(*args, **kwargs):
                calls.append(args)
                if args[0] == 'tar':
                    raise RuntimeError('disk full')

            with patch.object(m, 'STATE', candidate), patch.object(m, 'output', return_value='1'), \
                    patch.object(m, 'active', side_effect=lambda s: s in ['jellyfin.service', 'transmission-restart.timer']), \
                    patch.object(m, 'run', side_effect=fake_run):
                with self.assertRaisesRegex(RuntimeError, 'disk full'):
                    m.backup(candidate)
            self.assertIn(('systemctl', 'stop', 'jellyfin.service'), calls)
            self.assertIn(('systemctl', 'start', 'jellyfin.service'), calls)
            self.assertIn(('systemctl', 'start', 'transmission-restart.timer'), calls)


if __name__ == '__main__':
    unittest.main()
