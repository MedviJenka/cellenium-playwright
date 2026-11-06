import sys
from importlib.util import find_spec


# CrewAI declares python<3.14, but uv ignores that bound and its chromadb dependency then crashes on import.
if sys.version_info >= (3, 14):
    raise ImportError(
        'cellenium vision components need Python 3.11-3.13 because CrewAI does not support Python 3.14 yet. '
        'The rest of cellenium works on Python 3.14.'
    )

_missing = [name for name in ('crewai', 'fastapi', 'uvicorn') if find_spec(name) is None]
if _missing:
    raise ImportError(
        f"cellenium vision components need {', '.join(_missing)}. "
        'Install them with: pip install "cellenium[vision]" (or uv add "cellenium[vision]")'
    )
