"""The tool of the agent: `python3 client.py COMMAND`; `python3 client.py help` says the rest.

The code is in clientlib.py. This file stays small: Python compiles the file it runs on every
start, but keeps a module it imports compiled (__pycache__), which saves about 30 ms a command.
`import client` gives clientlib itself, so its values can be set as client.NAME.
"""
import sys

# The oldest Python the client runs on (clientlib.MINIMUM_PYTHON). Checked here, before clientlib
# is compiled: an older one would fail on its syntax with a long trace.
if sys.version_info < (3, 8):
    sys.exit("client.py needs Python 3.8 or newer, this is Python {:d}.{:d}: run it with python3 "
             "3.8 or newer".format(*sys.version_info[:2]))

import clientlib

if __name__ == "__main__":
    sys.exit(clientlib.main())
sys.modules[__name__] = clientlib
