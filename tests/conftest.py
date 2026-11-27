"""Tests must never touch real keys, the real .env or the real database."""
import os

import dotenv
import pytest

dotenv.load_dotenv = lambda *a, **k: False  # runs before any project module is imported
os.environ.pop("DATABASE_URL", None)         # an exported DATABASE_URL would point tests at the production database


@pytest.fixture(autouse=True)
def never_use_the_real_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


@pytest.fixture(autouse=True)
def no_ranking_cache(monkeypatch):
    """The dashboard reuses one ranking computation for a few seconds; tests change the data directly, so they never reuse it."""
    import intel_views
    monkeypatch.setattr(intel_views, "GTM_TTL", 0.0)
    intel_views._GTM_CACHE["g"] = None


@pytest.fixture(autouse=True)
def student_tools_on_by_default(monkeypatch):
    """Existing tests exercise the student-outreach pages; the shared-site behaviour has its own test."""
    monkeypatch.setenv("STUDENT_TOOLS", "1")   # a test that reloads the app reads it from here
    import app as app_module
    monkeypatch.setattr(app_module, "STUDENT_TOOLS", True)


@pytest.fixture(autouse=True)
def every_test_account_is_on_the_list(monkeypatch):
    """The real universe is Reo.Dev's official list. Tests use their own small data, so unless a test narrows the list, every account counts as listed."""
    import reo_list
    monkeypatch.setattr(reo_list, "listed", lambda d: True)
