"""Only counters and <= 10 ms in-memory fixtures. No production mix or file output."""
from array import array
import io
import math
import os
import unittest
from unittest.mock import patch
import wave

import foley as fx


class FoleyTests(unittest.TestCase):
    def test_schedule(self):
        beats = fx.cues()
        self.assertEqual(len(beats),30)
        self.assertEqual([x.frame for x in beats if x.kind=='bounce'],
                         [7,22,36,51,65,80,94,109,123,138])
        self.assertEqual([x.frame for x in beats if x.kind=='shoe'],[193,198,203,209])
        self.assertEqual([x.frame for x in beats if x.kind=='brake'],[210])
        self.assertEqual([x.frame for x in beats if x.kind=='release'],[217])
        self.assertTrue(all(c.sample == 1920*c.frame and 0 <= c.sample < fx.SAMPLES for c in beats))
        self.assertEqual(fx.SAMPLES,432_000)
        self.assertEqual(beats,fx.cues())
        self.assertNotEqual(beats,fx.cues(11))

    def test_private_runner_guard(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertFalse(fx.on_selected_runner())

    def test_noise_is_repeatable_and_finite(self):
        for kind in ('shoe','bounce','palm','grip','brake','squeak','release','swing','dust'):
            c=fx.Cue(0,kind,10,.33,.1,1)
            a=list(fx.mono(c,5))
            self.assertEqual(a,list(fx.mono(c,5)))
            self.assertNotEqual(a,list(fx.mono(c,17)))
            self.assertTrue(all(map(math.isfinite,a)))
            self.assertEqual(a[0],0.)
            self.assertEqual(a[-1],0.)
            self.assertEqual(len(a),480)

    def test_wav_header_and_limit(self):
        l,r=(array('d',[0.])*480 for _ in range(2))
        fx.add_event(l,r,fx.Cue(0,'bounce',10,.8,-.32,1.),44)
        self.assertGreater(max(map(abs,l)),max(map(abs,r)))
        fx.atmosphere(l,r,57)
        payload,stats=fx.master((l,r))
        self.assertLessEqual(stats['sample_peak_dbfs'],-1.999)
        self.assertEqual(len(payload),1920)
        b=io.BytesIO()
        fx.wav(b,payload)
        b.seek(0)
        with wave.open(b,'rb') as reader:
            self.assertEqual((reader.getnchannels(),reader.getframerate(),reader.getnframes()),(2,48000,480))


if __name__=='__main__':
    unittest.main()
