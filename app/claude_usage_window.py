"""Small Claude Code usage view, separate from Codex's account figures."""
import time
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar


class DailyBars(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.days = {}
        self.setMinimumHeight(170)

    def set_days(self, days):
        self.days = {item['date']: item['total'] for item in days}
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        today = datetime.now().astimezone().date()
        values = [(today - timedelta(days=6-i)).isoformat() for i in range(7)]
        maximum = max((self.days.get(day, 0) for day in values), default=0) or 1
        gap = width / 7
        painter.setPen(QPen(QColor('#b8c0ca'), 1))
        painter.drawLine(8, height-30, width-8, height-30)
        for index, day in enumerate(values):
            x = index*gap + gap*.2
            bar_width = gap*.6
            amount = self.days.get(day, 0)
            bar_height = max(2, (height-55)*amount/maximum) if amount else 0
            if bar_height:
                painter.setBrush(QColor('#d99061'))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(QRectF(x, height-31-bar_height, bar_width, bar_height), 4, 4)
            painter.setPen(QColor('#44515f'))
            painter.drawText(QRectF(index*gap, height-26, gap, 22), Qt.AlignmentFlag.AlignCenter, day[5:])
        painter.end()


class ClaudeUsageWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle('Claude Code 用量与额度')
        self.setMinimumWidth(440)
        self.setStyleSheet('background:#f8f6f2;color:#27313b;')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(10)
        title = QLabel('Claude Code 用量与额度')
        title.setStyleSheet('font-size:18px;font-weight:600;')
        layout.addWidget(title)
        self.quota_labels = {}
        self.quota_bars = {}
        for key, label in (('five_hour','5 小时额度'),('seven_day','7 天额度')):
            caption = QLabel(label + '：暂无数据')
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setTextVisible(False)
            bar.setStyleSheet('QProgressBar{background:#e6e4df;border:0;border-radius:5px;height:10px}'
                              'QProgressBar::chunk{background:#d99061;border-radius:5px}')
            layout.addWidget(caption)
            layout.addWidget(bar)
            self.quota_labels[key] = caption
            self.quota_bars[key] = bar
        self.source = QLabel('额度来自 Claude Code 状态栏；首次响应后才会出现。')
        self.source.setStyleSheet('color:#67717a;font-size:11px;')
        layout.addWidget(self.source)
        heading = QLabel('近 7 天 Token')
        heading.setStyleSheet('font-size:15px;font-weight:600;margin-top:10px;')
        layout.addWidget(heading)
        self.bars = DailyBars(self)
        layout.addWidget(self.bars)
        self.total = QLabel('正在读取本地 Claude Code 会话记录…')
        layout.addWidget(self.total)

    def set_quota(self, snapshot):
        windows = snapshot.get('windows', {})
        observed = snapshot.get('observed_at', 0)
        for key, label in (('five_hour','5 小时额度'),('seven_day','7 天额度')):
            value = windows.get(key)
            if not value:
                self.quota_labels[key].setText(label + '：暂无数据')
                self.quota_bars[key].setValue(0)
                continue
            used = value['used_percentage']
            reset = datetime.fromtimestamp(value['resets_at']).strftime('%m-%d %H:%M')
            self.quota_labels[key].setText(f'{label}：已用 {used:.0f}% · {reset} 重置')
            self.quota_bars[key].setValue(round(used))
        if observed:
            age = max(0, time.time() - observed)
            stamp = datetime.fromtimestamp(observed).strftime('%m-%d %H:%M')
            self.source.setText(f'额度来自 Claude Code 状态栏 · 更新于 {stamp}' + ('（已过期）' if age > 900 else ''))

    def set_usage(self, snapshot):
        days = snapshot.get('days', [])
        self.bars.set_days(days)
        today = datetime.now().astimezone().date().isoformat()
        current = next((item for item in days if item['date'] == today), {})
        self.total.setText(f"今日 {current.get('total',0):,} Token · 近 7 天 {snapshot.get('total_7d',0):,} Token")
