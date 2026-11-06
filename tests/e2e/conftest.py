import allure
import pytest
from collections.abc import Generator
from playwright.sync_api import Error as PlaywrightError
from cellenium.engine.page_engine import PageEngine


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Function) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    page_engine = item.funcargs.get('engine')
    if report.when == 'call' and report.failed and page_engine:
        try:
            allure.attach(page_engine.page.screenshot(), name='failure screenshot', attachment_type=allure.attachment_type.PNG)
        except PlaywrightError:  # a crashed page must not abort the whole session
            pass
    return report


@pytest.fixture
def engine(request: pytest.FixtureRequest) -> Generator[PageEngine]:
    page_engine = PageEngine(screen=request.param)
    try:
        yield page_engine
    finally:
        page_engine.teardown()
