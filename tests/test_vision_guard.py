import importlib
import sys

import pytest


def test_vision_import_explains_python_314_is_unsupported(monkeypatch):
    monkeypatch.delitem(sys.modules, 'cellenium.ai', raising=False)
    monkeypatch.setattr(sys, 'version_info', (3, 14, 0))

    with pytest.raises(ImportError, match='Python 3.11-3.13'):
        importlib.import_module('cellenium.ai')
