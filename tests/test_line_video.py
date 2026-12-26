"""Boundary, exclusion and decode checks for the same-world exporter."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src/tas'))
import line_video as video
from desk import FF, write, read


class CheckpointVideo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        runs = patch.object(video.desk, 'RUNS', self.root)
        runs.start()
        self.addCleanup(runs.stop)
        self.parts = [dict(run='a', node='first', start=0, stop=3),
                      dict(run='b', node='next', start=3, stop=5)]
        self.dest = self.root/'out.mp4'
        for run in ('a', 'b'):
            folder = self.root/run
            folder.mkdir()
            write(folder/'plan.json', dict(prepare=[]))
            write(folder/'result.json', dict(ticks=4))
            (folder/'frames.csv').write_text('frame,ms,tick,width,height\n' +
                    ''.join(f'{i},{i*50},{i},32,24\n' for i in range(5)))
            (folder/'inputs.jsonl').write_text(''.join(
                json.dumps(dict(t=i, look=[i, 1 if run == 'a' else 2]))+'\n' for i in range(4)))
            (folder/'window.mp4').touch()

    def test_cut_at_join(self):
        rows = list(video._parts(self.parts, 3, 4))
        self.assertEqual([r['frames'] for r in rows], [[3,4], [1,2]])
        self.assertEqual([r['inputs'] for r in rows], [[3,3], [0,1]])
        self.assertEqual(list(video._parts(self.parts, 0, 3))[0]['frames'], [0,4])
        self.assertEqual(list(video._parts(self.parts, 4, 5))[0]['frames'], [1,3])

    def test_chain_must_be_contiguous(self):
        for bad in (dict(start=2), dict(start=4), dict(run='a')):
            with self.assertRaises(RuntimeError):
                video.export([self.parts[0], dict(self.parts[1], **bad)], self.dest)
        with self.assertRaises(RuntimeError):
            video.export(self.parts, self.dest, end=6)
        self.assertFalse(self.dest.exists())

    def test_unflushed_or_incomplete(self):
        write(self.root/'b/result.json', dict(ticks=1))
        with self.assertRaisesRegex(RuntimeError, 'Short run'):
            video.export(self.parts, self.dest)
        (self.root/'b/result.json').unlink()
        with self.assertRaisesRegex(RuntimeError, 'Close'):
            video.export(self.parts, self.dest)
        (self.root/'a/frames.csv').write_text('frame,ms,tick,width,height\n0,0,0,32,24\n')
        with self.assertRaisesRegex(RuntimeError, 'Invalid frame'):
            video.export(self.parts, self.dest)

    def test_reject_handoff(self):
        (self.root/'a/inputs.jsonl').write_text('{"t":0,"handoff":"C37"}\n')
        with self.assertRaisesRegex(RuntimeError, 'Invalid input'):
            video.export(self.parts, self.dest)

    @unittest.skipUnless(FF.exists(), 'Project ffmpeg not installed')
    def test_actual_frames_and_journal(self):
        # Two discarded tail frames and the restore's initial frame are bright.
        for run, levels in [('a', [20,40,60,80,220]), ('b', [200,100,120,180,220])]:
            data = b''.join(bytes([y])*768 + bytes([128])*384 for y in levels)
            subprocess.run([FF, '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'yuv420p',
                            '-video_size', '32x24', '-framerate', '20', '-i', 'pipe:0',
                            '-c:v', 'libx264', '-qp', '0', '-y', self.root/run/'window.mp4'],
                           input=data, check=True)
        report = video.export(self.parts, self.dest, 1, 5)
        self.assertEqual(report['decoded'], 5)
        self.assertEqual(report, read(self.dest.with_suffix('.index.json')))
        rows = read(self.dest.with_suffix('.inputs.json'))['commands']
        self.assertEqual([r['t'] for r in rows], list(range(4)))
        self.assertEqual([r['look'] for r in rows], [[1,1], [2,1], [0,2], [1,2]])
        data = subprocess.check_output([FF, '-v', 'error', '-i', self.dest, '-pix_fmt', 'yuv420p',
                                        '-fps_mode', 'passthrough', '-f', 'rawvideo', 'pipe:1'])
        self.assertEqual(len(data), 1152*5)
        for actual, expected in zip(data[::1152], [40,60,80,100,120]):
            self.assertAlmostEqual(actual, expected, delta=2)
        with self.assertRaisesRegex(RuntimeError, 'new output'):
            video.export(self.parts, self.dest)
        (self.root/'a/window.mp4').write_bytes((self.root/'a/window.mp4').read_bytes()[:100])
        with self.assertRaises((RuntimeError, subprocess.CalledProcessError)):
            video.export(self.parts, self.root/'bad.mp4')
        self.assertFalse((self.root/'bad.mp4').exists())
