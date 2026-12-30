import json
import unittest
from unittest.mock import Mock,patch
from automation.content.directed_short import beats,valid_short,shot_heading,delivery
from automation.media.reviewed_short import load_episode,script_for,draw_diagram,publication_notes
from automation.content.script_writer import ScriptWriter

TOPIC='Prince Rupert’s Drop Detonation Shockwaves'

class DirectedShortTests(unittest.TestCase):
    def test_exact_source_pack_and_not_other_topic(self):
        pack=load_episode(TOPIC)
        self.assertTrue(pack)
        self.assertIsNone(load_episode('Glass strength in buildings'))
        self.assertTrue(valid_short(script_for(pack)))
        self.assertEqual(beats(script_for(pack)),[s['narration'] for s in pack['scenes']])
        self.assertTrue('CC BY-SA 4.0' in publication_notes(pack))
        self.assertEqual(draw_diagram('glass-stress',.5).shape,(790,960,3))

    def test_script_has_four_exact_beats(self):
        script=script_for(load_episode(TOPIC))
        writer=ScriptWriter.__new__(ScriptWriter)
        writer._call_with_retry=Mock(return_value=script)
        self.assertEqual(writer.generate_science_facts(TOPIC),script)
        self.assertIn('FOUR short lines',writer._call_with_retry.call_args.args[0])
        writer._call_with_retry=Mock(return_value='Welcome back to my channel')
        with self.assertRaises(RuntimeError):writer.generate_science_facts(TOPIC)
        self.assertEqual(writer._call_with_retry.call_count,2)

    def test_director_keeps_exact_beats_and_rejects_generated_opening(self):
        script=script_for(load_episode(TOPIC));writer=ScriptWriter.__new__(ScriptWriter)
        response={'scenes':[{'scene_id':i,'visual_type':'ai_video','image_cue':'Prince Rupert glass drop',
                             'ai_video_prompt':'imagined glass','scene_title':'invented 10 million'} for i in range(4)]}
        writer._call_with_retry=Mock(return_value=json.dumps(response))
        scenes=writer.generate_shorts_visual_scenes(TOPIC,script)
        self.assertEqual([s['narration'] for s in scenes],beats(script))
        self.assertTrue(all(s['visual_type'] in ('image','animation') for s in scenes))
        self.assertEqual(scenes[0]['scene_label'],'OBSERVATION')
        self.assertNotIn('million',scenes[0]['scene_title'])

    def test_opening_real_media_gate(self):
        from automation.media.visual_quality import check_visual_quality,VisualQualityHold
        scenes=[{'asset_type':'ai_video','visual_type':'ai_video','source':{'generated':True}},
                {'asset_type':'video'},{'asset_type':'video'}]
        with self.assertRaisesRegex(VisualQualityHold,'opening subject'):
            check_visual_quality({'directed_short':True,'scenes':scenes})

    def test_delivery_explicit_pause_and_payoff(self):
        self.assertGreater(delivery(0,4)['pause'],delivery(1,4)['pause'])
        self.assertGreater(delivery(3,4)['gain'],delivery(1,4)['gain'])
        self.assertEqual(shot_heading('false claim 100','Water bends light','Water'),'Water')

class ScienceCommonsTests(unittest.TestCase):
    def test_exact_subject_license_metadata_required(self):
        from automation.media.commons_photos import eligible
        metadata={"LicenseShortName":{"value":"CC BY 4.0"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"},
                  "Artist":{"value":"Research photographer"},"ImageDescription":{"value":"Prince Rupert glass drops"},
                  "Categories":{"value":"Glass droplets"}}
        info={"extmetadata":metadata,"mime":"image/jpeg","width":1280,"height":960,
              "url":"https://upload.wikimedia.org/wikipedia/commons/a/ab/example.jpg",
              "descriptionurl":"https://commons.wikimedia.org/wiki/File:Example.jpg"}
        self.assertTrue(eligible(info,"Prince Rupert glass drops.jpg","Prince Rupert drop"))
        self.assertIsNone(eligible(info,"Water diagram.jpg","Prince Rupert drop"))
        metadata["LicenseShortName"]["value"]="All rights reserved"
        self.assertIsNone(eligible(info,"Prince Rupert glass drops.jpg","Prince Rupert drop"))

class DirectedNarrationTests(unittest.TestCase):
    def test_kokoro_separate_beats_and_offsets(self):
        import sys
        import numpy as np
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from automation.media.kokoro_tts import generate_audio
        calls=[]
        def pipeline(phrase,voice,speed):
            calls.append((phrase,voice,speed))
            tokens=[SimpleNamespace(text=word,whitespace=True,start_ts=.1+i*.15,end_ts=.2+i*.15)
                    for i,word in enumerate(phrase.split())]
            yield SimpleNamespace(audio=np.ones(24000,dtype=np.float32)*.1,tokens=tokens)
        modules={'torch':SimpleNamespace(set_num_threads=lambda n:None),
                 'kokoro':SimpleNamespace(KPipeline=lambda **kw:pipeline),
                 'spacy.util':SimpleNamespace(is_package=lambda name:True)}
        with patch.dict(sys.modules,modules),patch('moviepy.editor.AudioFileClip',return_value=MagicMock()):
            _, offsets=generate_audio('Look at this glass.\nThe outside cools first.\nThe core stays warm.\nStress is stored inside.','unused.mp3',directed=True)
        self.assertEqual(len(calls),4)
        self.assertTrue(all(call[1]=='af_heart' for call in calls))
        self.assertGreater(offsets[4]['start'],1.3)
        self.assertTrue(all(a['start']<b['start'] for a,b in zip(offsets,offsets[1:])))

class ReviewedPipelineTests(unittest.TestCase):
    def test_exact_reviewed_episode_enters_scheduled_shorts_render_path(self):
        from unittest.mock import AsyncMock
        from automation.pipelines.science_pipeline import SciencePipeline
        pipeline=SciencePipeline.__new__(SciencePipeline)
        pipeline.script_writer=Mock()
        pipeline.tts=AsyncMock()
        pipeline.tts.generate_audio.return_value=('audio.mp3',[])
        pipeline.config={}
        manifest={'scenes':[{'asset_type':'image'},{'asset_type':'animation'}]}
        with patch('automation.media.hume_tts.get_audio_duration',return_value=19),patch(
            'automation.media.reviewed_short.build_manifest',return_value=manifest
        ) as build,patch('automation.pipelines.science_pipeline.check_visual_quality',side_effect=RuntimeError('gate')):
            coroutine=pipeline._run_shorts(TOPIC,False)
            try:
                with self.assertRaisesRegex(RuntimeError,'gate'):coroutine.send(None)
            finally:coroutine.close()
        pipeline.script_writer.generate_science_facts.assert_not_called()
        pipeline.script_writer.generate_shorts_visual_scenes.assert_not_called()
        self.assertTrue(pipeline.tts.generate_audio.call_args.kwargs['directed'])
        build.assert_called_once()

class DirectedAudioMixTests(unittest.TestCase):
    def test_audio_filter_preserves_rendered_video_and_fails_closed(self):
        from automation.media.directed_audio import FILTER, normalize_video_narration
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.mp4';path.write_bytes(b'original')
            def fake(cmd,**kwargs):
                self.assertEqual(cmd[cmd.index('-c:v')+1],'copy')
                self.assertIn('loudnorm=I=-16',cmd[cmd.index('-af')+1])
                self.assertIn('-shortest',cmd)
                Path(cmd[-1]).write_bytes(b'normalized')
            with patch('automation.media.directed_audio.subprocess.run',side_effect=fake):
                normalize_video_narration(path)
            self.assertEqual(path.read_bytes(),b'normalized')
