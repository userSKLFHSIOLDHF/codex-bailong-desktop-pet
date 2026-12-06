"""Claude usage stays inside the ordinary Bailong panel."""
import os
import unittest
from datetime import datetime

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from compact_bubble import CompactBubble
from claude_usage_window import ClaudeUsageWindow

APP = QApplication.instance() or QApplication([])


class ClaudeUsageUiTests(unittest.TestCase):
    def test_integrated_page_and_return_to_status(self):
        bubble = CompactBubble()
        try:
            bubble.show()
            APP.processEvents()
            page = ClaudeUsageWindow(bubble)
            page.set_quota({'observed_at': datetime.now().timestamp(), 'windows': {
                'five_hour': {'used_percentage': 45, 'resets_at': datetime.now().timestamp()+3600}}})
            page.set_usage({'days': [], 'total_7d': 1234})
            bubble.show_page('claude', page)
            bubble.size_transition.complete()
            APP.processEvents()
            self.assertEqual(bubble.panel_page, 'claude')
            self.assertEqual(bubble._navigation_segments.currentData(), 'claude')
            self.assertTrue(bubble._navigation_segments.property('claudePalette'))
            self.assertIs(bubble.editor_stack.currentWidget(), page)
            self.assertFalse(page.isWindow())
            self.assertEqual(page.quota_labels['five_hour'].text(), '55%')
            self.assertEqual(page.quota_labels['seven_day'].text(), '—')
            self.assertIn('1,234', page.total.text())
            bubble.return_to_status()
            bubble.size_transition.complete()
            APP.processEvents()
            self.assertEqual(bubble.panel_page, 'status')
            self.assertFalse(bubble._navigation_segments.property('claudePalette'))
        finally:
            bubble.close()
            bubble.deleteLater()
            APP.processEvents()


if __name__ == '__main__':
    unittest.main()
