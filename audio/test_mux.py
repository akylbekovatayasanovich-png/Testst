"""Metadata fixtures only. No local encoding or rendering."""
import copy
import unittest
from mux_in_actions import quality

META={'streams':[
    {'codec_type':'video','codec_name':'h264','width':1920,'height':1080,
     'avg_frame_rate':'25/1','nb_read_frames':'225','duration':'9.000000','start_time':'0.000000'},
    {'codec_type':'audio','codec_name':'aac','sample_rate':'48000','channels':2,
     'duration':'9.000000','start_time':'0.000000'}]}


class TestMux(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(quality(META)['frames'],225)

    def test_rejects_bad_counts_and_sync(self):
        for index,key,value in [(1,'duration','8.992000'),(1,'start_time','0.040000'),
                                (0,'nb_read_frames','224'),(0,'width',1280),(1,'channels',1)]:
            m=copy.deepcopy(META)
            m['streams'][index][key]=value
            with self.assertRaises(ValueError):
                quality(m)


if __name__=='__main__':
    unittest.main()
