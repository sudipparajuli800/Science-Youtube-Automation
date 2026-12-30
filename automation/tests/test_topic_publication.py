import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from automation.content.science_topic_generator import ScienceTopicGenerator


class TopicPublicationTests(unittest.TestCase):
    def test_selection_does_not_consume_topic_until_upload_confirmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = Path(tmp) / 'posted.json'
            generator = ScienceTopicGenerator(str(history), ['Physics'])
            writer = Mock()
            writer._call_with_retry.return_value = 'A fresh scientific topic'
            self.assertEqual(generator.get_next_topic(writer), 'A fresh scientific topic')
            self.assertFalse(history.exists())
            generator.mark_published('A fresh scientific topic')
            generator.mark_published('A fresh scientific topic')
            self.assertEqual(generator.history, ['A fresh scientific topic'])
            self.assertTrue(history.is_file())

    def test_duplicate_suggestions_are_not_republished(self):
        with tempfile.TemporaryDirectory() as tmp:
            generator = ScienceTopicGenerator(str(Path(tmp)/'posted.json'), ['Physics'])
            generator.mark_published('Old topic')
            writer = Mock()
            writer._call_with_retry.return_value = 'Old topic'
            with self.assertRaisesRegex(RuntimeError, 'no unused topic'):
                generator.get_next_topic(writer)
            self.assertEqual(writer._call_with_retry.call_count, 2)
            self.assertEqual(generator.history, ['Old topic'])
