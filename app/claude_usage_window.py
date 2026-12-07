"""Claude Code usage inside Bailong's integrated panel."""
import time
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QScrollArea
from ui_theme import hide_scrollbars


class DailyBars(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.days = {}
        self.setMinimumHeight(130)
        self.setAccessibleName('Claude Code 近 7 天 Token 图表')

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
        painter.setPen(QPen(QColor('#dbcac0'), 1))
        painter.drawLine(8, height-30, width-8, height-30)
        for index, day in enumerate(values):
            x = index*gap + gap*.2
            bar_width = gap*.6
            amount = self.days.get(day, 0)
            bar_height = max(2, (height-55)*amount/maximum) if amount else 0
            if bar_height:
                painter.setBrush(QColor('#c97642'))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(QRectF(x, height-31-bar_height, bar_width, bar_height), 4, 4)
            painter.setPen(QColor('#756357'))
            painter.drawText(QRectF(index*gap, height-26, gap, 22), Qt.AlignmentFlag.AlignCenter, day[-2:])
        painter.end()


class ClaudeUsageWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('claude_usage_page')
        self.setStyleSheet('QWidget#claude_usage_page{background:#fcf9f6;}'
                           'QWidget#claude_quota_card,QWidget#claude_chart_card{background:#f7ede6;border-radius:10px;}'
                           'QLabel{color:#44382f;background:transparent;}')
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        scroll = hide_scrollbars(QScrollArea(self))
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet('QScrollArea{border:0;background:transparent;}')
        outer.addWidget(scroll)
        body = QWidget(scroll)
        body.setObjectName('claude_usage_body')
        body.setStyleSheet('QWidget#claude_usage_body{background:#fcf9f6;}')
        scroll.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(4,10,4,12)
        layout.setSpacing(8)
        task_heading = QHBoxLayout()
        label = QLabel('当前任务')
        label.setStyleSheet('font-size:12px;font-weight:600;color:#b85f30;')
        self.task_count = QLabel('0 个进行中')
        self.task_count.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.task_count.setStyleSheet('font-size:11px;color:#756357;')
        task_heading.addWidget(label)
        task_heading.addWidget(self.task_count,1)
        layout.addLayout(task_heading)
        self.task_card = QWidget(body)
        self.task_card.setObjectName('claude_quota_card')
        self.task_rows = QVBoxLayout(self.task_card)
        self.task_rows.setContentsMargins(10,8,10,8)
        self.task_rows.setSpacing(5)
        layout.addWidget(self.task_card)
        self.set_tasks([])
        title = QLabel('Claude Code 用量')
        title.setStyleSheet('font-size:15px;font-weight:600;color:#b85f30;')
        layout.addWidget(title)
        cards = QHBoxLayout()
        cards.setSpacing(8)
        layout.addLayout(cards)
        quota = QWidget(body)
        quota.setObjectName('claude_quota_card')
        quota_layout = QVBoxLayout(quota)
        quota_layout.setContentsMargins(10,10,10,10)
        quota_layout.setSpacing(5)
        cards.addWidget(quota,1)
        self.quota_labels = {}
        self.quota_bars = {}
        self.reset_labels = {}
        self.details = {}
        for key, label in (('five_hour','5h剩余'),('seven_day','周剩余')):
            line = QHBoxLayout()
            caption = QLabel(label)
            caption.setStyleSheet('font-size:11px;color:#756357;')
            amount = QLabel('—')
            amount.setAlignment(Qt.AlignmentFlag.AlignRight)
            amount.setStyleSheet('font-size:18px;font-weight:700;')
            line.addWidget(caption)
            line.addWidget(amount)
            quota_layout.addLayout(line)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setTextVisible(False)
            bar.setFixedHeight(5)
            bar.setStyleSheet('QProgressBar{background:#e6d9d0;border:0;border-radius:2px;}'
                              'QProgressBar::chunk{background:#c97642;border-radius:2px;}')
            quota_layout.addWidget(bar)
            reset = QLabel('暂无额度')
            reset.setStyleSheet('font-size:10px;color:#756357;')
            quota_layout.addWidget(reset)
            self.quota_labels[key] = amount
            self.quota_bars[key] = bar
            self.reset_labels[key] = reset
        chart = QWidget(body)
        chart.setObjectName('claude_chart_card')
        chart_layout = QVBoxLayout(chart)
        chart_layout.setContentsMargins(8,10,8,7)
        heading = QLabel('Token · 近 7 天')
        heading.setStyleSheet('font-size:11px;color:#756357;')
        chart_layout.addWidget(heading)
        self.bars = DailyBars(chart)
        chart_layout.addWidget(self.bars)
        cards.addWidget(chart,1)
        self.total = QLabel('正在读取本地 Claude Code 会话记录…')
        self.total.setStyleSheet('background:#f7ede6;border-radius:8px;padding:9px;')
        layout.addWidget(self.total)
        heading = QLabel('额度详情')
        heading.setStyleSheet('font-size:12px;font-weight:600;color:#b85f30;')
        layout.addWidget(heading)
        for key,label in (('five_hour','5 小时窗口'),('seven_day','本周窗口')):
            detail = QLabel(label+'    暂无数据')
            detail.setStyleSheet('padding:8px 2px;border-bottom:1px solid #e6d9d0;')
            layout.addWidget(detail)
            self.details[key] = detail
        self.source = QLabel('尚未收到 Claude Code 状态栏数据。请确认终端 Claude Code 已登录，并在会话中发送消息。')
        self.source.setWordWrap(True)
        self.source.setStyleSheet('color:#756357;font-size:10px;')
        layout.addWidget(self.source)
        layout.addStretch(1)

    def set_tasks(self, items):
        """Only Claude Code sessions may appear in this page's task section."""
        from conversation_roster import ACTIVE, LABELS
        tasks = [item for item in items if item.get('source') == 'claude']
        active = [item for item in tasks if item.get('state') in ACTIVE]
        self.task_count.setText(f'{len(active)} 个进行中')
        selected = sorted(tasks,key=lambda item:(item.get('state') not in ACTIVE,
                                                -item.get('updated',0)))[:2]
        while self.task_rows.count():
            child = self.task_rows.takeAt(0).widget()
            if child is not None:child.hide();child.deleteLater()
        if not selected:
            empty = QLabel('暂无 Claude Code 任务',self.task_card)
            empty.setStyleSheet('font-size:11px;color:#756357;')
            self.task_rows.addWidget(empty)
            return
        for item in selected:
            state = LABELS.get(item.get('state'),'待命')
            row = QLabel(str(item.get('title') or 'Claude 会话')+'  '+state,self.task_card)
            row.setWordWrap(True)
            row.setTextFormat(Qt.TextFormat.PlainText)
            row.setStyleSheet('font-size:11px;color:#44382f;')
            self.task_rows.addWidget(row)

    def set_quota(self, snapshot):
        windows = snapshot.get('windows', {})
        observed = snapshot.get('observed_at', 0)
        health = snapshot.get('health') or {}
        for key, label in (('five_hour','5 小时窗口'),('seven_day','本周窗口')):
            value = windows.get(key)
            if not value:
                self.quota_labels[key].setText('—')
                self.quota_bars[key].setValue(0)
                self.reset_labels[key].setText('暂无额度')
                self.details[key].setText(label+'    暂无数据')
                continue
            remaining = max(0, 100-value['used_percentage'])
            reset = datetime.fromtimestamp(value['resets_at']).strftime('%m-%d %H:%M')
            self.quota_labels[key].setText(f'{remaining:.0f}%')
            self.quota_bars[key].setValue(round(remaining))
            self.reset_labels[key].setText(reset+' 重置')
            self.details[key].setText(f'{label}    剩余 {remaining:.0f}%    {reset} 重置')
        if observed:
            age = max(0, time.time() - observed)
            stamp = datetime.fromtimestamp(observed).strftime('%m-%d %H:%M')
            self.source.setText(f'额度来自 Claude Code 状态栏 · 更新于 {stamp}' + ('（已过期）' if age > 900 else ''))
        elif health.get('observed_at'):
            age = max(0, time.time() - health['observed_at'])
            if age > 900:
                self.source.setText('Claude Code 状态栏超过 15 分钟没有更新；请确认终端会话仍在运行。')
            elif health.get('has_rate_limits'):
                self.source.setText('Claude Code 状态栏已运行，但没有提供有效的 5 小时或 7 天额度。')
            else:
                self.source.setText('Claude Code 状态栏已运行，但未提供额度字段；请检查终端 Claude Code 的订阅登录。')
        else:
            self.source.setText('尚未收到 Claude Code 状态栏数据。请确认终端 Claude Code 已登录，并在会话中发送消息。')

    def set_usage(self, snapshot):
        days = snapshot.get('days', [])
        self.bars.set_days(days)
        today = datetime.now().astimezone().date().isoformat()
        current = next((item for item in days if item['date'] == today), {})
        self.total.setText(f"今日 {current.get('total',0):,} Token · 近 7 天 {snapshot.get('total_7d',0):,} Token")
