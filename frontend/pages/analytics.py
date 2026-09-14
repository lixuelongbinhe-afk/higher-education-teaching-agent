"""学情分析：筛选、趋势图、数据点悬停详情、预警和建议。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis
from PySide6.QtGui import QPainter

from shared.models import RecommendationQuery, TrendQuery, TrendResult
from frontend.pages.base import BasePage


class TrendChartView(QChartView):
    """成绩趋势图；数据点悬停显示作业名、时间、平均分等详情。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        self.series = QLineSeries()
        self.series.setName("班级平均分")
        chart = QChart()
        chart.addSeries(self.series)
        chart.setTitle("成绩趋势")
        self.axis_x = QValueAxis()
        self.axis_x.setLabelFormat("%d")
        self.axis_x.setTitleText("作业次序")
        self.axis_y = QValueAxis()
        self.axis_y.setTitleText("平均分")
        chart.addAxis(self.axis_x, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(self.axis_y, Qt.AlignmentFlag.AlignLeft)
        self.series.attachAxis(self.axis_x)
        self.series.attachAxis(self.axis_y)
        super().__init__(chart, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._points_meta: list[dict] = []
        self.series.hovered.connect(self._on_hovered)

    def set_trend(self, result: TrendResult) -> None:
        self.series.clear()
        self._points_meta = []
        for index, point in enumerate(result.points):
            self.series.append(index + 1, point.average_score)
            self._points_meta.append({
                "title": point.assignment_title,
                "time": point.submitted_at or "未知时间",
                "average": point.average_score,
                "max": point.max_score,
                "count": point.student_count,
            })
        if result.points:
            self.axis_x.setRange(1, max(1, len(result.points)))
            self.axis_y.setRange(0, max(p.max_score for p in result.points))

    def _on_hovered(self, point: QPointF, state: bool) -> None:
        if not state:
            return
        index = int(round(point.x())) - 1
        if 0 <= index < len(self._points_meta):
            meta = self._points_meta[index]
            from PySide6.QtWidgets import QToolTip
            QToolTip.showText(
                self.mapToGlobal(self.mapFromScene(self.chart().mapToScene(point))),
                f"作业：{meta['title']}\n时间：{meta['time']}\n"
                f"平均分：{meta['average']:g}/{meta['max']:g}\n人数：{meta['count']}",
                self,
            )


class AnalyticsPage(BasePage):
    page_id = "builtin.analytics"
    page_title = "学情分析"

    def build_ui(self) -> None:
        layout = self._root_layout

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("班级："))
        self.class_combo = QComboBox()
        filter_row.addWidget(self.class_combo)
        filter_row.addWidget(QLabel("学生："))
        self.student_combo = QComboBox()
        filter_row.addWidget(self.student_combo)
        filter_row.addWidget(QLabel("知识点："))
        self.knowledge_combo = QComboBox()
        filter_row.addWidget(self.knowledge_combo)
        filter_row.addStretch(1)
        layout.addLayout(filter_row)

        splitter = QSplitter(self)
        self.chart_view = TrendChartView(self)
        splitter.addWidget(self.chart_view)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel("薄弱知识点与预警"))
        self.weak_list = QListWidget()
        right_layout.addWidget(self.weak_list)
        right_layout.addWidget(QLabel("个性化建议（带依据，需教师确认）"))
        self.recommendation_list = QListWidget()
        right_layout.addWidget(self.recommendation_list)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        for combo in (self.class_combo, self.student_combo, self.knowledge_combo):
            combo.currentIndexChanged.connect(self._reload)
        self._reload_filters()
        self._reload()

    def _reload_filters(self) -> None:
        self.class_combo.clear()
        self.class_combo.addItem("全部班级", None)
        for cls in self.services.projects.list_classes():
            self.class_combo.addItem(cls.name, cls.id)
        for combo, label in ((self.student_combo, "全部学生"), (self.knowledge_combo, "全部知识点")):
            combo.clear()
            combo.addItem(label, None)
        for knowledge in ("函数定义", "函数调用", "参数", "返回值"):
            self.knowledge_combo.addItem(knowledge, knowledge)

    def _reload(self) -> None:
        query = TrendQuery(
            class_id=self.class_combo.currentData(),
            student_id=self.student_combo.currentData(),
            knowledge_id=self.knowledge_combo.currentData(),
        )
        trend = self.services.analytics.get_trend(query)
        self.chart_view.set_trend(trend)
        self.weak_list.clear()
        if trend.weak_knowledge:
            for item in trend.weak_knowledge:
                self.weak_list.addItem(item)
        else:
            self.weak_list.addItem("暂无预警数据。完成作业批改并确认终评后自动生成。")
        recommendations = self.services.analytics.get_recommendations(
            RecommendationQuery(class_id=self.class_combo.currentData()))
        self.recommendation_list.clear()
        if recommendations:
            for rec in recommendations:
                self.recommendation_list.addItem(f"[{rec.status.value}] {rec.text}")
        else:
            self.recommendation_list.addItem("暂无建议。学情数据积累后自动生成带依据的建议草稿。")

    def on_context_changed(self) -> None:
        self._reload_filters()
        self._reload()
