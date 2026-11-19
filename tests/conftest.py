"""
Shared pytest fixtures for the beneficial-ownership-tracking test suite.
Provides reusable, properly torn-down StorageManager and OrchestratorAgent instances.
"""
import os
import tempfile
import pytest

from src.core.storage import StorageManager
from src.agents.orchestrator import OrchestratorAgent


@pytest.fixture
def temp_storage():
    """Provides a StorageManager backed by a temporary SQLite database.
    The database file is deleted after the test completes."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name
    storage = StorageManager(db_path=temp_db)
    yield storage
    if os.path.exists(temp_db):
        os.remove(temp_db)


@pytest.fixture
def orchestrator(temp_storage):
    """Provides an OrchestratorAgent wired to the temporary storage.
    The underlying httpx client is closed after the test completes."""
    agent = OrchestratorAgent(storage=temp_storage)
    yield agent
    try:
        agent.crawler.close()
    except Exception:
        pass
