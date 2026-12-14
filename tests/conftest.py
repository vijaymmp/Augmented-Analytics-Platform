"""
Pytest configuration for Data Time-Machine tests.
Sets up a temporary SQLite in-memory DB and test client.
"""
import pytest
import sys
import os

# Ensure project root is on Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Use in-memory SQLite for all tests (never touches real DB)
os.environ.setdefault("SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:")
os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key-for-pytest-at-least-32-bytes")
os.environ.setdefault("FLASK_DEBUG", "False")
os.environ.setdefault("LLM_PROVIDER", "openai")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")
