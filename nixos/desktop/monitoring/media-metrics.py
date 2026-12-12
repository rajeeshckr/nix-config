"""Local Prometheus collector for Jellyfin playback/library and NVIDIA GPUs."""
from collections import Counter
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
import subprocess
import urllib.request

HELP = {
    'jellyfin_collection_success': 'Whether both Jellyfin API requests succeeded.',
    'jellyfin_library_items': 'Library item count by media kind.',
    'jellyfin_playing_sessions': 'Playback sessions that are not paused.',
    'jellyfin_paused_sessions': 'Paused playback sessions.',
    'jellyfin_transcoding_sessions': 'Playback sessions using transcoding, including paused sessions.',
    'jellyfin_playback_info': 'Current playback sessions grouped by viewer, title and client.',
    'gpu_collection_success': 'Whether NVIDIA GPU collection succeeded.',
    'gpu_utilization_percent': 'NVIDIA GPU utilization percentage.',
    'gpu_encoder_utilization_percent': 'NVIDIA video encoder utilization percentage.',
    'gpu_decoder_utilization_percent': 'NVIDIA video decoder utilization percentage.',
    'gpu_memory_used_bytes': 'Used NVIDIA GPU memory in bytes.',
    'gpu_memory_total_bytes': 'Total NVIDIA GPU memory in bytes.',
    'gpu_temperature_celsius': 'NVIDIA GPU temperature in degrees Celsius.',
    'gpu_power_watts': 'NVIDIA GPU power draw in watts.',
}


def labels(values):
    def escape(value):
        return str(value).replace('\\', '\\\\').replace('\n', '\\n').replace('"', '\\"')
    return '{' + ','.join(f'{key}="{escape(value)}"' for key, value in values.items()) + '}' if values else ''


def sample(name, value, dimensions=None):
    return f'{name}{labels(dimensions or {})} {value}'


def playback_metrics(sessions):
    playback = [s for s in sessions if s.get('NowPlayingItem')]
    paused = sum(bool((s.get('PlayState') or {}).get('IsPaused')) for s in playback)
    result = [sample('jellyfin_playing_sessions', len(playback) - paused),
              sample('jellyfin_paused_sessions', paused),
              sample('jellyfin_transcoding_sessions', sum(
                  (s.get('PlayState') or {}).get('PlayMethod') == 'Transcode' for s in playback))]
    groups = Counter()
    for session in playback:
        item = session['NowPlayingItem']
        title = item.get('Name', 'Unknown')
        if item.get('SeriesName'):
            title = f"{item['SeriesName']} — {title}"
        state = session.get('PlayState') or {}
        dimensions = dict(user=session.get('UserName') or 'Unknown', title=title,
                          device=session.get('DeviceName') or 'Unknown',
                          client=session.get('Client') or 'Unknown',
                          play_method=state.get('PlayMethod') or 'Unknown',
                          state='Paused' if state.get('IsPaused') else 'Playing')
        # Aggregate identical labels, rather than retaining ephemeral session IDs.
        groups[tuple(dimensions.items())] += 1
    for dimensions, count in groups.items():
        result.append(sample('jellyfin_playback_info', count, dict(dimensions)))
    return result


def gpu_metrics(text):
    result = []
    fields = [('gpu_utilization_percent', 1), ('gpu_encoder_utilization_percent', 1),
              ('gpu_decoder_utilization_percent', 1), ('gpu_memory_used_bytes', 1024**2),
              ('gpu_memory_total_bytes', 1024**2), ('gpu_temperature_celsius', 1),
              ('gpu_power_watts', 1)]
    rows = list(csv.reader(io.StringIO(text), skipinitialspace=True))
    if not rows:
        raise ValueError('No GPUs returned')
    for row in rows:
        if len(row) != 9:
            raise ValueError('Unexpected NVIDIA output')
        dimensions = {'gpu': row[0].strip(), 'name': row[1].strip()}
        for (name, multiplier), raw in zip(fields, row[2:]):
            try:
                value = float(raw) * multiplier
            except ValueError:
                continue  # Unsupported sensors are missing, never fabricated zeros.
            if math.isfinite(value):
                result.append(sample(name, value, dimensions))
    return result


def jellyfin(path):
    request = urllib.request.Request('http://127.0.0.1:8096' + path,
        headers={'Authorization': 'MediaBrowser Token="' + os.environ['JELLYFIN_API_KEY'] + '"'})
    with urllib.request.urlopen(request, timeout=4) as response:
        return json.load(response)


def collect():
    lines = []
    try:
        counts = jellyfin('/Items/Counts')
        sessions = jellyfin('/Sessions')
        metrics = playback_metrics(sessions)
        for field, kind in [('MovieCount', 'movies'), ('SeriesCount', 'series'),
                            ('EpisodeCount', 'episodes')]:
            metrics.append(sample('jellyfin_library_items', int(counts[field]), {'kind': kind}))
        lines.extend(metrics)
        lines.append(sample('jellyfin_collection_success', 1))
    except Exception:
        # Do not log API headers, keys or viewing information, or emit stale data.
        lines.append(sample('jellyfin_collection_success', 0))
    try:
        output = subprocess.check_output([
            '/run/current-system/sw/bin/nvidia-smi',
            '--query-gpu=index,name,utilization.gpu,utilization.encoder,utilization.decoder,memory.used,memory.total,temperature.gpu,power.draw',
            '--format=csv,noheader,nounits'], text=True, timeout=4, stderr=subprocess.DEVNULL)
        lines.extend(gpu_metrics(output))
        lines.append(sample('gpu_collection_success', 1))
    except Exception:
        lines.append(sample('gpu_collection_success', 0))
    names = sorted({line.split('{', 1)[0].split(' ', 1)[0] for line in lines})
    metadata = [line for name in names for line in
                [f'# HELP {name} {HELP[name]}', f'# TYPE {name} gauge']]
    return '\n'.join(metadata + lines) + '\n'


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/metrics':
            self.send_error(404)
            return
        body = collect().encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', 9710), Handler).serve_forever()
