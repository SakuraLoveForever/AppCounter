"""Default polling interval checks with isolated configuration files."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config
import monitor


class IntervalDefaultTests(unittest.TestCase):
    def test_new_and_merged_settings_default_to_one_second_without_overwriting_custom(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'data.json'
            with patch.object(config, 'DATA_FILE', str(path)):
                self.assertEqual(config.ConfigManager().get_setting('poll_interval_ms'), 1000)
                path.write_text(json.dumps({'settings': {}}), encoding='utf-8')
                self.assertEqual(config.ConfigManager().get_setting('poll_interval_ms'), 1000)
                path.write_text(json.dumps({'settings': {'poll_interval_ms': 300}}), encoding='utf-8')
                self.assertEqual(config.ConfigManager().get_setting('poll_interval_ms'), 300)
        self.assertEqual(monitor.DEFAULT_POLL_INTERVAL, 1.0)

    def test_missing_runtime_setting_sleeps_one_second(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(config, 'DATA_FILE', str(Path(directory) / 'data.json')):
            manager = config.ConfigManager()
            manager.settings.pop('poll_interval_ms')
            engine = monitor.ProcessMonitor(manager)
            engine._running = True

            def finish(seconds):
                engine._running = False

            with patch.object(engine, '_scan'), patch('monitor.get_foreground_process_name', return_value=None), patch('monitor.time.sleep', side_effect=finish) as sleep:
                engine._run_loop()
            sleep.assert_called_once_with(1.0)


if __name__ == '__main__':
    unittest.main()
