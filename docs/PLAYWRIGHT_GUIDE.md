# Playwright Guide: Fixtures, Best Practices, and Google Practice

A hands-on guide to Playwright for Python with pytest, the stack this repo uses. You build a small test suite against google.com as you go.

**Contents**

1. [Before you start: what Google allows](#1-before-you-start-what-google-allows)
2. [Setup and first test](#2-setup-and-first-test)
3. [The object model](#3-the-object-model)
4. [Fixtures](#4-fixtures)
5. [Locators, assertions, and waiting](#5-locators-assertions-and-waiting)
6. [Best practices](#6-best-practices)
7. [Practice exercises on Google](#7-practice-exercises-on-google)
8. [Debugging](#8-debugging)
9. [How this maps to Cellenium](#9-how-this-maps-to-cellenium)
10. [Troubleshooting](#10-troubleshooting)

All the code in the practice suite was run against the live google.com on 2026-11-06, with Playwright 1.63.0 and Chromium: all 18 tests passed, plus the failure that Exercise 9 triggers on purpose. Google changes its pages often, so a locator may eventually need updating. Fixing one is good practice.

## 1. Before you start: what Google allows

| Target | What happens with a fresh automated browser | How you practice |
| --- | --- | --- |
| Homepage, links, search box | Works | Real site |
| Autocomplete suggestions | Works | Real site |
| Search results (`/search`) | Redirects to a CAPTCHA page at `/sorry/` | **Mocked** with `page.route` |
| Google account sign-in | Not attempted in this guide | Don't automate it. Use a fake cookie (Exercise 8) |

Google blocks automated searches on purpose, and its `robots.txt` disallows `/search`. Don't try to get around the CAPTCHA with stealth plugins or similar tricks. Mocking the results page is the better exercise anyway, because controlling the network is one of Playwright's most useful skills.

Keep runs small and don't loop tests against the site. If you see `/sorry/` on the homepage, your IP is being rate limited, so wait a while before trying again.

> Google is only a practice target. A real suite tests applications you own, because a third party's site can change or block you at any time and your tests would fail for reasons unrelated to your code.

## 2. Setup and first test

The dependencies are already in this repo. You only need the browser, once:

```powershell
uv sync
uv run playwright install chromium
```

Create a `practice/` folder in the repo root and add `practice/test_first.py`:

```python
from playwright.sync_api import sync_playwright, expect


def test_first() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto("https://www.google.com/?hl=en")
        expect(page).to_have_title("Google")
        browser.close()
```

```powershell
uv run pytest practice/test_first.py -v
```

This works, but every test would repeat the setup, and a failure would skip `browser.close()`. Fixtures solve both problems.

**Delete this file before starting Section 4.** Its `sync_playwright()` can't start while the session fixture you add there is running, so the test would fail with `Sync API inside the asyncio loop`.

CI runs `pytest tests`, so `practice/` stays out of CI. A bare `pytest` from the repo root would still collect it, so name the folder you want to run. Add `practice/` and `test-results/` to `.gitignore` if you don't want to commit them.

## 3. The object model

```text
Playwright       the driver process
└── Browser      a Chromium, Firefox, or WebKit process (slow to start)
    └── BrowserContext   an isolated profile: cookies, storage (cheap to create)
        └── Page         one tab
            └── Locator  a description of how to find an element
```

Two ideas matter most:

- **Contexts provide isolation.** Each one acts like a fresh incognito profile, so give every test its own context and share the browser.
- **Locators are lazy.** Creating one doesn't touch the page. Playwright finds the element each time you use the locator, so it doesn't go stale the way a Selenium `WebElement` can.

## 4. Fixtures

A fixture is a function that prepares something a test needs. A test requests it by naming it as a parameter, and pytest handles the rest.

### 4.1 Setup and teardown with `yield`

```python
@pytest.fixture
def context(browser):
    context = browser.new_context()  # setup
    yield context                    # the test runs here
    context.close()                  # teardown
```

Teardown runs even when the test fails. It doesn't run if the setup itself raises before reaching `yield`.

### 4.2 Scopes

Scope controls how long a fixture's value lives.

| Scope | Created once per | Good for |
| --- | --- | --- |
| `function` (default) | test | Context, page, anything with state |
| `class` | test class | Rarely needed |
| `module` | test file | Expensive data shared by one file |
| `session` | test run | Playwright driver, browser |

A fixture can only depend on fixtures with the same or a wider scope. A `session` fixture can't use a `function` fixture.

See the order for yourself with `practice/test_scopes.py`:

```python
from collections.abc import Generator

import pytest


@pytest.fixture(scope="session")
def session_fixture() -> Generator[None]:
    print("\nSESSION setup")
    yield
    print("\nSESSION teardown")


@pytest.fixture(scope="module")
def module_fixture(session_fixture: None) -> Generator[None]:
    print("  MODULE setup")
    yield
    print("  MODULE teardown")


@pytest.fixture
def function_fixture(module_fixture: None) -> Generator[None]:
    print("    FUNCTION setup")
    yield
    print("    FUNCTION teardown")


def test_one(function_fixture: None) -> None:
    print("      test_one")


def test_two(function_fixture: None) -> None:
    print("      test_two")
```

```powershell
uv run pytest practice/test_scopes.py -s -q
```

```text
SESSION setup
  MODULE setup
    FUNCTION setup
      test_one
.    FUNCTION teardown
    FUNCTION setup
      test_two
.    FUNCTION teardown
  MODULE teardown

SESSION teardown
```

Teardown runs in reverse order of setup, and the function fixture runs once for each test. With `pytest-xdist`, each worker is its own process, so a session fixture runs once **per worker**.

### 4.3 The full Playwright fixture stack

This is the `conftest.py` the exercises use. pytest automatically makes fixtures in a `conftest.py` available to every test in that folder and below, with no import needed.

`practice/conftest.py`:

```python
import re
from collections.abc import Generator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from google_page import GooglePage

ARTIFACTS = Path("test-results")
FAILED = pytest.StashKey[bool]()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--show-browser", action="store_true", help="run with a visible browser window")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    # Lets fixtures know, during teardown, whether the test body failed.
    report = yield
    if report.when == "call" and report.failed:
        item.stash[FAILED] = True
    return report


@pytest.fixture(scope="session")
def playwright() -> Generator[Playwright]:
    with sync_playwright() as pw:
        yield pw


@pytest.fixture(scope="session")
def browser(playwright: Playwright, pytestconfig: pytest.Config) -> Generator[Browser]:
    browser = playwright.chromium.launch(headless=not pytestconfig.getoption("--show-browser"))
    yield browser
    browser.close()


@pytest.fixture
def context(browser: Browser, request: pytest.FixtureRequest) -> Generator[BrowserContext]:
    context = browser.new_context(locale="en-US", viewport={"width": 1280, "height": 800})
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    yield context
    if request.node.stash.get(FAILED, False):
        name = re.sub(r"[^\w.-]+", "_", request.node.name)
        ARTIFACTS.mkdir(exist_ok=True)
        context.tracing.stop(path=ARTIFACTS / f"{name}.zip")
    else:
        context.tracing.stop()
    context.close()


@pytest.fixture
def page(context: BrowserContext) -> Page:
    return context.new_page()  # closed along with the context


@pytest.fixture
def google(page: Page) -> GooglePage:
    return GooglePage(page).open()
```

Requesting `google` builds the whole chain:

```text
playwright (session) → browser (session) → context (test) → page (test) → google (test)
```

Add `--setup-show` to any pytest command to see the chain as it runs.

The `google` fixture wraps a **page object**, a class that keeps a page's locators and actions in one place. Save this as `practice/google_page.py`:

```python
import pytest
from playwright.sync_api import Page


class GooglePage:
    URL = "https://www.google.com/?hl=en"

    def __init__(self, page: Page) -> None:
        self.page = page
        self.search_box = page.get_by_role("combobox", name="Search")
        self.suggestions = page.get_by_role("option")
        self.privacy_link = page.get_by_role("link", name="Privacy")

    def open(self) -> "GooglePage":
        # Some regions show a consent dialog. This clicks it whenever it appears.
        self.page.add_locator_handler(
            self.page.get_by_role("button", name="Accept all"),
            lambda button: button.click(),
        )
        self.page.goto(self.URL)
        if "/sorry/" in self.page.url:
            pytest.skip("Google is rate limiting this IP; try again later")
        return self

    def search(self, query: str) -> None:
        self.search_box.fill(query)
        self.search_box.press("Enter")
```

No consent dialog appeared when this guide was tested, so the handler was only proven on a simulated overlay. If yours appears with different wording, change the button name.

### 4.4 Other fixture patterns

**Parametrized tests** run once for each value:

```python
@pytest.mark.parametrize("name", ["Gmail", "Images"])
def test_link(google: GooglePage, name: str) -> None:
    expect(google.page.get_by_role("link", name=name)).to_be_visible()
```

**Parametrized fixtures with `indirect=True`** send the value to the fixture through `request.param`. This repo's `engine` fixture works this way:

```python
@pytest.fixture
def engine(request: pytest.FixtureRequest) -> Generator[PageEngine]:
    page_engine = PageEngine(screen=request.param)
    try:
        yield page_engine
    finally:
        page_engine.teardown()


@pytest.mark.parametrize("engine", ["Google"], indirect=True)
def test_cats(engine: PageEngine) -> None:
    ...
```

**Factory fixtures** return a function, so the test decides the inputs. See Exercise 6.

**Autouse fixtures** apply to every test in their scope without being requested. Use them sparingly, because they hide what a test depends on. Put this one in a test module rather than `conftest.py`, or tests that don't need a browser will start one:

```python
@pytest.fixture(autouse=True)
def short_action_timeout(context: BrowserContext) -> None:
    context.set_default_timeout(10_000)
```

**Built-in fixtures** worth knowing:

| Fixture | Gives you |
| --- | --- |
| `tmp_path` | A unique temporary folder for each test |
| `request` | Details of the running test, including `request.param` |
| `pytestconfig` | Command-line options and config |
| `monkeypatch` | Temporary changes to environment variables and attributes |

### 4.5 The `pytest-playwright` plugin

This suite writes its own fixtures so you can see how they work. In a real project, the official plugin gives you `playwright`, `browser`, `context`, and `page` ready-made. It isn't a dependency of this repo. Try it with `uv add --dev pytest-playwright`, which changes `pyproject.toml` and `uv.lock`, and remove your own fixtures with the same names so they don't override the plugin's.

```powershell
uv run pytest --headed --browser chromium --tracing retain-on-failure --screenshot only-on-failure
```

Context options are set by overriding a fixture:

```python
@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "locale": "en-US"}
```

## 5. Locators, assertions, and waiting

### Locators: prefer what the user sees

Use the first option that works:

| Priority | Locator | Example |
| --- | --- | --- |
| 1 | Role and name | `page.get_by_role("button", name="Google Search")` |
| 2 | Label | `page.get_by_label("Email")` |
| 3 | Placeholder or text | `page.get_by_placeholder("Name")`, `page.get_by_text("Welcome")` |
| 4 | Test ID | `page.get_by_test_id("checkout")` |
| 5 | CSS | `page.locator('textarea[name="q"]')` |
| 6 | XPath | Last resort; breaks when the layout changes |

Google's search box is a good example of why this order matters. It looks like a text input, but its role is `combobox` and its tag is `textarea`. `get_by_role("combobox", name="Search")` describes what it is to the user, while a selector such as `.gLFyf` is a generated class name that could change at any time.

Narrow a locator by chaining or filtering:

```python
page.get_by_role("list").get_by_role("link", name="Docs")
page.get_by_role("listitem").filter(has_text="Playwright")
```

### Strict mode

If a locator matches several elements, an action on it raises an error instead of guessing. That error is useful, so make the locator more specific. Only use `.first` when any match is genuinely acceptable.

### Assertions: use `expect`

`expect` retries until the condition holds or the timeout expires (5 seconds by default):

```python
expect(page).to_have_title("Google")                # retries
assert page.title() == "Google"                     # checks once, so it can flake

expect(button).to_be_visible()                      # retries
assert button.is_visible()                          # checks once, so it can flake
```

### Waiting: usually nothing to add

Actions such as `click` and `fill` wait automatically until the element is ready: visible, stable, enabled, and so on, depending on the action. The default action timeout is 30 seconds. If you need to wait for something, wait for the outcome:

```python
page.wait_for_timeout(3000)                            # avoid: slow, and still flaky
expect(page.get_by_role("heading", name="Results")).to_be_visible()  # wait for the outcome

with page.expect_response("**/api/orders") as info:    # wait for a specific request
    page.get_by_role("button", name="Save").click()
assert info.value.ok
```

## 6. Best practices

| Do | Avoid | Why |
| --- | --- | --- |
| Give each test a new context | Sharing a context or page across tests | Leftover cookies and state make failures depend on test order |
| Share one browser per session | Launching a browser for each test | Launching is far slower than creating a context |
| Use role and label locators | Generated classes, long XPath | User-facing locators survive refactors |
| Use `expect(...)` | `assert x.is_visible()` | Retries remove most timing flakes |
| Wait for an outcome | `wait_for_timeout`, `time.sleep` | Fixed sleeps are slow and still race |
| Mock third-party services | Depending on them in tests | You control the data and avoid outages |
| Set up state through an API or `storage_state` | Clicking through login in each test | Faster, and the login page only needs its own tests |
| Test one behaviour per test | Long end-to-end scripts | A failure points straight at the problem |
| Keep assertions in tests | Assertions inside page objects | Page objects stay reusable across scenarios |
| Record traces on failure | Debugging from logs alone | A trace shows the DOM, network, and timing at each step |
| Keep artifacts out of git | Committing traces or state files | Both can contain cookies, tokens, and typed passwords |

Avoid `wait_until="networkidle"` as well. Pages that poll or stream may never go idle, and it's discouraged in Playwright's docs.

## 7. Practice exercises on Google

Put each solution into `practice/test_google.py`, starting with these imports:

```python
import re
from collections.abc import Callable
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, Route, expect

from google_page import GooglePage
```

Run them with:

```powershell
uv run pytest practice -v                  # all
uv run pytest practice -k suggestions      # by name
uv run pytest practice --show-browser      # watch it run
uv run pytest practice -n 2                # two workers
```

Try each one before opening the solution.

### Exercise 1: Your first fixture-based test

Using only the `page` fixture, open Google and check the title.

*Teaches: fixture injection, `expect` on a page.*

<details><summary>Solution</summary>

```python
def test_homepage_title(page: Page) -> None:
    page.goto("https://www.google.com/?hl=en")
    expect(page).to_have_title("Google")
```

</details>

### Exercise 2: Fill and clear the search box

Using the `google` fixture, write two tests: one types into the search box and checks its value, the other clears it and checks that it's empty.

*Teaches: fixture chains, value assertions.*

<details><summary>Solution</summary>

```python
def test_search_box_accepts_text(google: GooglePage) -> None:
    expect(google.search_box).to_be_visible()
    google.search_box.fill("playwright")
    expect(google.search_box).to_have_value("playwright")


def test_search_box_clears(google: GooglePage) -> None:
    google.search_box.fill("playwright")
    google.search_box.clear()
    expect(google.search_box).to_be_empty()
```

</details>

### Exercise 3: Links and navigation

Check that Gmail, Images, About, Privacy, and Terms are all visible using one parametrized test. Then click Privacy and check the URL.

*Teaches: `parametrize`, navigation, regex URL matching.*

<details><summary>Solution</summary>

```python
@pytest.mark.parametrize("name", ["Gmail", "Images", "About", "Privacy", "Terms"])
def test_homepage_link_is_visible(google: GooglePage, name: str) -> None:
    expect(google.page.get_by_role("link", name=name)).to_be_visible()


def test_privacy_link_navigates(google: GooglePage) -> None:
    google.privacy_link.click()
    expect(google.page).to_have_url(re.compile(r"policies\.google\.com/privacy"))
```

</details>

### Exercise 4: Autocomplete

Type "playwright" one key at a time and check that the first suggestion appears and contains that word. Suggestions load asynchronously, so this is where `expect`'s retries earn their keep.

*Teaches: asynchronous UI, `press_sequentially` versus `fill`.*

<details><summary>Solution</summary>

```python
def test_suggestions_appear(google: GooglePage) -> None:
    google.search_box.press_sequentially("playwright")
    expect(google.suggestions.first).to_be_visible()
    expect(google.suggestions.first).to_contain_text("playwright", ignore_case=True)
```

</details>

### Exercise 5: Mock the search results

Run a search without sending it to Google. Intercept the request, return your own HTML, then check both the page and the query that was sent.

The regex matches `google.com/search?` but not the autocomplete endpoint at `/complete/search`. A loose glob such as `**/search*` would catch both.

*Teaches: `page.route`, `route.fulfill`, fixtures that capture data.*

<details><summary>Solution</summary>

```python
RESULTS_HTML = """
<title>Mocked results</title>
<main>
  <h1>Results</h1>
  <a href="https://playwright.dev/python/"><h3>Playwright for Python</h3></a>
  <a href="https://docs.pytest.org/"><h3>pytest documentation</h3></a>
</main>
"""


@pytest.fixture
def mock_results(page: Page) -> list[str]:
    urls: list[str] = []

    def handle(route: Route) -> None:
        urls.append(route.request.url)
        route.fulfill(content_type="text/html", body=RESULTS_HTML)

    page.route(re.compile(r"google\.com/search\?"), handle)
    return urls


def test_search_sends_the_query(google: GooglePage, mock_results: list[str]) -> None:
    google.search("playwright python")

    expect(google.page.get_by_role("heading", level=3)).to_have_count(2)
    expect(google.page.get_by_role("link", name="Playwright for Python")).to_be_visible()
    assert "q=playwright+python" in mock_results[0]
```

</details>

### Exercise 6: A factory fixture

Write a `search_with` fixture that takes a list of result titles and mocks a page containing them. Use it to test zero, one, and three results.

*Teaches: factory fixtures, edge cases that are impossible to set up on the real site.*

<details><summary>Solution</summary>

```python
@pytest.fixture
def search_with(page: Page) -> Callable[[list[str]], GooglePage]:
    def _search_with(titles: list[str]) -> GooglePage:
        items = "".join(f"<h3>{title}</h3>" for title in titles)
        page.route(
            re.compile(r"google\.com/search\?"),
            lambda route: route.fulfill(content_type="text/html", body=items or "<p>No results</p>"),
        )
        return GooglePage(page).open()

    return _search_with


@pytest.mark.parametrize(
    ("titles", "expected"),
    [([], 0), (["One"], 1), (["One", "Two", "Three"], 3)],
    ids=["empty", "single", "many"],
)
def test_result_count(search_with: Callable[[list[str]], GooglePage], titles: list[str], expected: int) -> None:
    google = search_with(titles)
    google.search("anything")
    expect(google.page.get_by_role("heading", level=3)).to_have_count(expected)
```

</details>

### Exercise 7: Block resources

Abort every image request, then check that the search box still works. Run with `--show-browser` to see the page without its logo.

*Teaches: `route.abort`, testing degraded conditions.*

<details><summary>Solution</summary>

```python
def test_blocked_images_do_not_break_search_box(page: Page) -> None:
    page.route("**/*.{png,jpg,jpeg,gif,webp,svg}", lambda route: route.abort())
    google = GooglePage(page).open()
    expect(google.search_box).to_be_editable()
```

</details>

### Exercise 8: Isolation and saved state

Prove two things: a new context starts with no cookies, and `storage_state` can restore them. In a real project, this is how you log in once and reuse the session. Here a fake cookie stands in for a login.

*Teaches: context isolation, `storage_state`, `tmp_path`.*

<details><summary>Solution</summary>

```python
def test_contexts_are_isolated(browser: Browser, tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    cookie = {"name": "practice", "value": "1", "url": "https://www.google.com"}

    first = browser.new_context()
    first.add_cookies([cookie])
    first.storage_state(path=state_file)
    first.close()

    clean = browser.new_context()
    restored = browser.new_context(storage_state=state_file)
    try:
        assert clean.cookies() == []
        assert restored.cookies()[0]["name"] == "practice"
    finally:
        clean.close()
        restored.close()
```

</details>

### Exercise 9: Debug a failure with a trace

Add this failing test on purpose, run it, then open the trace it saves. Step through the timeline and find the actual value of the search box.

```python
def test_deliberate_failure(google: GooglePage) -> None:
    expect(google.search_box).to_have_value("wrong", timeout=1_000)
```

```powershell
uv run pytest practice -k deliberate_failure
uv run playwright show-trace test-results/test_deliberate_failure.zip
```

Delete the test when you're done.

### Challenges (no solutions)

1. Rewrite Section 4.3's `browser` fixture to accept a browser name through a `--browser-name` option, then run the suite on Firefox.
2. Use `page.expect_request` to assert that typing in the search box sends a request to `/complete/search`.
3. Run `uv run playwright codegen https://www.google.com`, click around, and improve the generated test using this guide's best practices.
4. Add an `autouse` fixture to `test_google.py` that fails any test where the page logs an uncaught error, using `page.on("pageerror", ...)`. Decide whether Google's own errors should count.

## 8. Debugging

| Tool | Command | Use it to |
| --- | --- | --- |
| Visible browser | `uv run pytest practice --show-browser` | Watch the test (`--headed` with the plugin) |
| Inspector | `$env:PWDEBUG=1; uv run pytest practice -k title` | Step through actions and try locators |
| Pause in code | `page.pause()` | Stop at one exact point; requires a visible browser |
| Codegen | `uv run playwright codegen https://www.google.com` | Find a good locator by clicking the element |
| Trace viewer | `uv run playwright show-trace <file>.zip` | Replay a failure, including CI failures |

`$env:PWDEBUG=1` stays set for the rest of that PowerShell session. Clear it with `Remove-Item Env:PWDEBUG`.

## 9. How this maps to Cellenium

| Cellenium | Plain Playwright | Worth knowing |
| --- | --- | --- |
| `BrowserManager` (`src/cellenium/engine/manager.py`) | `playwright`, `browser`, `context`, and `page` fixtures | Each instance starts its own browser, so every test using `engine` pays the launch cost |
| `engine` fixture (`tests/e2e/conftest.py`) | Section 4.4, `indirect=True` | `request.param` selects the Google Sheets worksheet |
| `get_element` (`src/cellenium/engine/page_engine.py`) | Page object locators | Waits for `attached`, not `visible`; the action you call next does its own waiting |
| `LOCATOR_MAP` (`src/cellenium/functions/locators.py`) | Section 5 | Every strategy applies `.first`, so a selector that matches too many elements won't raise a strict mode error |

`tests/e2e/test_google_search.py::test_cats` is a useful one to review with this guide in mind. It takes a screenshot straight after clicking search, without waiting for an outcome, and a real search is likely to reach the CAPTCHA page described in Section 1. The test wasn't run for this guide because it needs Google Sheets and vision credentials, but its screenshot is worth checking. As a practice task, rewrite it with Exercise 5's mock and a web-first assertion.

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `Executable doesn't exist` | Browser not installed | `uv run playwright install chromium` |
| `strict mode violation` | Locator matches several elements | Make the locator more specific |
| `Timeout ... waiting for locator` | Wrong locator, or a dialog is covering the page | Open a trace or use the inspector |
| URL contains `/sorry/` | Google's bot detection | Mock the search; wait if it hits the homepage |
| `fixture 'x' not found` | `conftest.py` is in the wrong folder | It must be in the test's folder or a parent |
| `ScopeMismatch` | Wide-scoped fixture uses a narrower one | Widen the dependency or narrow the fixture |
| `Sync API inside the asyncio loop` | A second `sync_playwright()` is running beside the session fixture, or sync code is under an event loop | Use the `page` fixture instead of starting Playwright in the test; for event loops, use `playwright.async_api` |
| `ModuleNotFoundError: google_page` | File isn't beside `conftest.py` | Keep both directly in `practice/` |
| Works alone, fails in a full run | Tests are sharing state | Check for session-scoped state; each test needs its own context |

## Further reading

- [Playwright for Python docs](https://playwright.dev/python/docs/intro)
- [Locators](https://playwright.dev/python/docs/locators) and [auto-waiting](https://playwright.dev/python/docs/actionability)
- [Playwright best practices](https://playwright.dev/docs/best-practices)
- [Network mocking](https://playwright.dev/python/docs/mock)
- [Trace viewer](https://playwright.dev/python/docs/trace-viewer)
- [pytest fixtures reference](https://docs.pytest.org/en/stable/reference/fixtures.html)
