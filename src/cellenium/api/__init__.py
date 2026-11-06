from importlib.util import find_spec


_missing = [name for name in ('crewai', 'fastapi', 'uvicorn') if find_spec(name) is None]
if _missing:
    raise ImportError(
        f"cellenium vision components need {', '.join(_missing)}. "
        'Install them with: pip install "cellenium[vision]" (or uv add "cellenium[vision]")'
    )
