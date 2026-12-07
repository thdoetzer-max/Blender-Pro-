"""The tool of the agent: `python3 client.py COMMAND`; `python3 client.py help` says the rest.

The code is in clientlib.py. This file stays small: Python compiles the file it runs on every
start, but keeps a module it imports compiled (__pycache__), which saves about 30 ms a command.
`import client` gives clientlib itself, so its values can be set as client.NAME.
"""
import sys

import clientlib

if __name__ == "__main__":
    sys.exit(clientlib.main())
sys.modules[__name__] = clientlib
