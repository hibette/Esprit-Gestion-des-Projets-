import os

# Establish test mode in process environment BEFORE importing app or SQLAlchemy
os.environ["TESTING"] = "1"

import unittest
from app import app, db

class IsolatedDatabaseTestCase(unittest.TestCase):
    """
    Base test class for database-dependent unittest test suites.
    Guarantees execution against the isolated in-memory SQLite database (StaticPool),
    providing clean schema lifecycle management while preserving test execution state.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = app
        cls.db = db
        cls.client = app.test_client()
        cls._app_context = app.app_context()
        cls._app_context.push()
        # Initialize fresh schema in the in-memory database
        db.create_all()

    @classmethod
    def tearDownClass(cls):
        try:
            db.session.remove()
            db.drop_all()
        finally:
            if hasattr(cls, '_app_context') and cls._app_context:
                cls._app_context.pop()
        super().tearDownClass()
