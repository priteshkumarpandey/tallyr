from tallyr_api.app import create_app
from tallyr_api.db import make_engine
from tallyr_api.reference import load_reference

app = create_app(make_engine(), load_reference())
