import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('metrics', Path(__file__).with_name('media-metrics.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class MetricsTests(unittest.TestCase):
    def test_playback_counts_ignore_idle_and_include_paused(self):
        playing = {'UserName': 'Alice', 'NowPlayingItem': {'Name': 'Movie'},
                   'PlayState': {'PlayMethod': 'Transcode'}}
        paused = {'NowPlayingItem': {'Name': 'Episode', 'SeriesName': 'Series'},
                  'PlayState': {'IsPaused': True}}
        lines = m.playback_metrics([playing, playing, paused, {'UserName': 'Idle'}])
        self.assertIn('jellyfin_playing_sessions 2', lines)
        self.assertIn('jellyfin_paused_sessions 1', lines)
        self.assertIn('jellyfin_transcoding_sessions 2', lines)
        info = [line for line in lines if line.startswith('jellyfin_playback_info')]
        self.assertEqual(len(info), 2)
        self.assertTrue(info[0].endswith(' 2'))

    def test_labels_escape_titles(self):
        self.assertEqual(m.labels({'title': 'a"b\\c\nd'}), '{title="a\\"b\\\\c\\nd"}')

    def test_gpu_units_and_unsupported_sensor(self):
        lines = m.gpu_metrics('0, GPU, 5, 6, 7, 2, 10, 44, [N/A]\n')
        self.assertIn('gpu_memory_used_bytes{gpu="0",name="GPU"} 2097152.0', lines)
        self.assertFalse(any('power_watts' in line for line in lines))

    def test_api_failure_is_not_reported_as_no_viewers(self):
        with patch.object(m, 'jellyfin', side_effect=RuntimeError('unavailable')), \
                patch.object(m.subprocess, 'check_output', return_value='0, GPU, 0, 0, 0, 1, 10, 40, 20\n'):
            text = m.collect()
        self.assertIn('jellyfin_collection_success 0', text)
        self.assertNotIn('jellyfin_playing_sessions', text)
        self.assertIn('gpu_collection_success 1', text)


if __name__ == '__main__':
    unittest.main()
