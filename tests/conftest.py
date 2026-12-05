import os
import tempfile

os.environ["REMOTEX_ACCESS_TOKEN"] = "test-token-123"
os.environ["REMOTEX_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")