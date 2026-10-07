import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from video_downloader.downloads import video_from_metadata,select_audio_track


def multilingual(original='ru',original_codec='mp4a.40.2'):
    return {'id':'a','title':'Видео с дубляжом','language':original,'formats':[
        {'format_id':'137','height':1080,'vcodec':'avc1.640028','acodec':'none','ext':'mp4','tbr':1000},
        {'format_id':'ru-audio','vcodec':'none','acodec':original_codec if original=='ru' else 'mp4a.40.2','ext':'m4a','language':'ru','language_preference':10 if original=='ru' else -1,'format_note':'Russian original' if original=='ru' else 'Russian dubbed','abr':128},
        {'format_id':'en-audio','vcodec':'none','acodec':'mp4a.40.2','ext':'m4a','language':'en','language_preference':10 if original=='en' else 5,'format_note':'English original' if original=='en' else 'English dubbed (default)','abr':256},
    ]}

class AudioTests(unittest.TestCase):
    def test_user_video_defaults_to_real_russian_original(self):
        data=json.loads((Path(__file__).parent/'fixtures/youtube_multilingual.json').read_text(encoding='utf-8'))
        video=video_from_metadata(data)
        self.assertEqual(video.audio_tracks[video.recommended_audio_index].language,'ru')
        self.assertTrue(video.qualities[video.recommended_index].selector.endswith('+140-1'))
        english=next(i for i,t in enumerate(video.audio_tracks) if t.language=='en-US')
        selected=select_audio_track(video,english)
        self.assertTrue(selected.qualities[selected.recommended_index].selector.endswith('+140-0'))

    def test_original_beats_higher_bitrate_default_dub(self):
        video=video_from_metadata(multilingual())
        self.assertEqual(video.qualities[0].selector,'137+ru-audio')
        self.assertEqual(video.audio_tracks[video.recommended_audio_index].language,'ru')
        self.assertIn('оригинал',video.audio_tracks[video.recommended_audio_index].label)

    def test_original_beats_aac_compatibility_of_dub(self):
        video=video_from_metadata(multilingual(original_codec='opus'))
        self.assertEqual(video.qualities[0].selector,'137+ru-audio')
        self.assertFalse(video.qualities[0].compatible)

    def test_original_english_is_not_forced_to_russian(self):
        video=video_from_metadata(multilingual(original='en'))
        self.assertEqual(video.qualities[0].selector,'137+en-audio')
        self.assertEqual(video.audio_tracks[video.recommended_audio_index].language,'en')

    def test_switching_audio_rebuilds_exact_selector(self):
        video=video_from_metadata(multilingual())
        english=next(i for i,t in enumerate(video.audio_tracks) if t.language=='en')
        changed=select_audio_track(video,english)
        self.assertEqual(changed.qualities[0].selector,'137+en-audio')
        self.assertEqual(video.qualities[0].selector,'137+ru-audio')

    def test_combined_dub_cannot_replace_original_audio(self):
        data=multilingual()
        data['formats'].append({'format_id':'muxed-en','height':1080,'vcodec':'avc1','acodec':'mp4a','ext':'mp4','language':'en','language_preference':5,'format_note':'English dubbed','tbr':9999})
        self.assertEqual(video_from_metadata(data).qualities[0].selector,'137+ru-audio')

    def test_note_marks_original_when_numeric_preference_missing(self):
        data=multilingual()
        data['formats'][1].pop('language_preference')
        self.assertEqual(video_from_metadata(data).qualities[0].selector,'137+ru-audio')

    def test_same_language_dub_cannot_replace_original(self):
        data=multilingual(original_codec='opus')
        data['formats'].append({'format_id':'ru-dub','vcodec':'none','acodec':'mp4a','language':'ru','language_preference':5,'format_note':'Russian dubbed','abr':500})
        video=video_from_metadata(data)
        self.assertEqual(video.qualities[0].selector,'137+ru-audio')
        dub=next(i for i,t in enumerate(video.audio_tracks) if t.language=='ru' and not t.original)
        self.assertEqual(select_audio_track(video,dub).qualities[0].selector,'137+ru-dub')

    def test_single_unknown_track_still_downloads(self):
        data={'id':'a','title':'Обычное видео','formats':[{'format_id':'22','height':720,'vcodec':'avc1','acodec':'mp4a','ext':'mp4'}]}
        video=video_from_metadata(data)
        self.assertEqual(len(video.audio_tracks),1)
        self.assertEqual(video.qualities[0].selector,'22')

    def test_descriptive_audio_does_not_become_default(self):
        data=multilingual(); data['formats'].append({'format_id':'desc','vcodec':'none','acodec':'mp4a','language':'ru-desc','language_preference':-10,'format_note':'Russian descriptive','abr':500})
        video=video_from_metadata(data)
        self.assertEqual(video.qualities[0].selector,'137+ru-audio')
        self.assertTrue(any('аудиоописание' in t.label for t in video.audio_tracks))

if __name__=='__main__': unittest.main()
