import sys
from importlib.util import find_spec


# These modules import the vision components, which need the extra and Python < 3.14.
collect_ignore = []
if sys.version_info >= (3, 14) or find_spec('crewai') is None:
    collect_ignore = ['test_vision_agent.py', 'test_vision_api.py', 'e2e/test_google_search.py']
