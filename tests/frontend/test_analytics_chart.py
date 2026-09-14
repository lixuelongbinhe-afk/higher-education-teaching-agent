from uuid import uuid4

from shared.models import TrendPoint, TrendResult


def make_trend():
    return TrendResult(points=[
        TrendPoint(assignment_id=uuid4(), assignment_title="作业一",
                   submitted_at="2026-09-01", average_score=7.5, max_score=10,
                   student_count=3),
        TrendPoint(assignment_id=uuid4(), assignment_title="作业二",
                   submitted_at="2026-09-08", average_score=8.0, max_score=10,
                   student_count=3),
    ], weak_knowledge=["返回值"])


def test_chart_binds_trend_points(qtbot):
    from frontend.pages.analytics import TrendChartView
    view = TrendChartView()
    qtbot.addWidget(view)
    view.set_trend(make_trend())
    assert view.series.count() == 2
    point = view.series.at(0)
    assert point.x() == 1
    assert point.y() == 7.5
    assert view._points_meta[0]["title"] == "作业一"


def test_analytics_page_renders_with_stub_services(qtbot, app_state, services):
    from frontend.pages.analytics import AnalyticsPage
    page = AnalyticsPage(app_state, services)
    qtbot.addWidget(page)
    # 存根无数据时展示可执行的下一步说明，而不是空白
    assert "暂无预警" in page.weak_list.item(0).text()


def test_analytics_filter_triggers_reload(qtbot, app_state, services):
    from frontend.pages.analytics import AnalyticsPage

    calls = []
    services.analytics.get_trend = lambda query: (calls.append(query) or make_trend())
    page = AnalyticsPage(app_state, services)
    qtbot.addWidget(page)
    assert calls  # 初始化加载
    page.knowledge_combo.setCurrentIndex(1)
    assert calls[-1].knowledge_id == "函数定义"
    assert page.chart_view.series.count() == 2
