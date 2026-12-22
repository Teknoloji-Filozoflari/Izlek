"""A personal server that keeps one İzlek library in step across devices."""

import os

PROTOCOL = 1
VERSION = os.environ.get("IZLEK_SERVER_VERSION") or "dev"
