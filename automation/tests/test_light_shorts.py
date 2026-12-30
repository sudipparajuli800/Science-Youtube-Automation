"""Production light-theme and visual-repair regressions, no remote providers."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import numpy as np
from PIL import Image, ImageColor
from automation.config_loader import ConfigLoader
from automation.media.caption_style import get_pop_font, render_caption_pill
from automation.media.light_shorts import BG, MEDIA_BOX, card, render_light_visual


class ProductionThemeTests(unittest.TestCase):
    def test_default_production_configuration_is_light(self):
        config = ConfigLoader.load_config('automation/config/science.yaml')
        self.assertEqual(config['branding']['theme'], 'light')
        self.assertEqual(config['branding']['channel_name'], 'Daily Deep Space')

    def test_card_uses_approved_palette_and_has_safe_caption_area(self):
        image = card('Why water changes direction', {'visual_type': 'image'})
        self.assertEqual(image.size, (1080, 1920))
        self.assertEqual(image.getpixel((10, 10)), ImageColor.getrgb(BG))
        self.assertLess(MEDIA_BOX[3], 1920 * .70)
        badge = render_caption_pill(['Why', 'water'], [True, False], get_pop_font(64), light_theme=True)
        self.assertIn(ImageColor.getrgb(BG) + (255,), set(badge.getdata()))

    def test_light_card_contains_source_without_stretching_or_cropping(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'source.png')
            Image.new('RGB', (300, 150), (191, 33, 80)).save(path)
            scene = {'visual_type': 'image', 'asset_path': path, 'asset_type': 'image'}
            clip = render_light_visual(scene, 1, 'A factual test image')
            try:
                frame = clip.get_frame(.5)
                self.assertEqual(tuple(frame[10, 10]), ImageColor.getrgb(BG))
                self.assertEqual(tuple(frame[820, 540]), (191, 33, 80))
                self.assertEqual(frame.shape, (1920, 1080, 3))
                # The wide image leaves space above and below instead of cropping.
                self.assertNotEqual(tuple(frame[410, 540]), (191, 33, 80))
            finally:
                clip.close()

    def test_shorts_tries_grounded_repair_before_quality_gate(self):
        from automation.pipelines.science_pipeline import SciencePipeline
        from automation.media.asset_orchestrator import AssetOrchestrator
        pipeline = SciencePipeline.__new__(SciencePipeline)
        pipeline.config = {'branding': {'theme': 'light'}}
        pipeline.tts = AsyncMock()
        pipeline.tts.generate_audio.return_value = ('audio.mp3', [])
        pipeline.script_writer = Mock()
        pipeline.script_writer.generate_science_facts.return_value = 'Water carries particles.'
        pipeline.script_writer.generate_shorts_visual_scenes.return_value = [{'narration': 'Water carries particles.'}]
        manifest = {'topic': 'Water', 'scenes': [{'asset_type': 'image', 'visual_type': 'explainer_card',
                     'narration': 'Water carries particles.'}]}
        repair = {'topic': 'Water', 'scenes': [{'asset_type': 'animation'}]}
        with patch('automation.media.hume_tts.get_audio_duration', return_value=12), \
             patch.object(AssetOrchestrator, 'fetch_all', return_value=manifest) as fetch, \
             patch.object(AssetOrchestrator, 'repair_missing_visuals', return_value=repair) as repaired, \
             patch('automation.pipelines.science_pipeline.check_visual_quality', side_effect=RuntimeError('gate')) as quality:
            coroutine = pipeline._run_shorts('Water', False)
            try:
                with self.assertRaisesRegex(RuntimeError, 'gate'):
                    coroutine.send(None)
            finally:
                coroutine.close()
        self.assertTrue(fetch.call_args.kwargs['preserve_source'])
        repaired.assert_called_once_with(manifest, pipeline.script_writer.repair_missing_visuals)
        quality.assert_called_once_with(repair, is_test=False)


if __name__ == '__main__':
    unittest.main()
