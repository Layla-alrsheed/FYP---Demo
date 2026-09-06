"""Is anything listening on a local port?

Used by start.bat to wait for Ganache, Django and Vite to come up.

WHY A SCRIPT RATHER THAN A ONE-LINE PORT CHECK IN THE BATCH FILE
    Two traps. First, a PowerShell child process spawned from a batch file whose
    stdin is redirected can hang forever, which silently stalls the launcher.
    Second, Vite binds to ::1 (IPv6 localhost) and NOT to 127.0.0.1, so probing
    the IPv4 address alone reports the frontend as down while it is happily
    serving. create_connection() resolves "localhost" and tries every address
    family it gets back, so one check covers all three services.

Exit code 0 = something is listening, 1 = nothing is.
"""

import socket
import sys

try:
    socket.create_connection(("localhost", int(sys.argv[1])), timeout=2).close()
except OSError:
    sys.exit(1)

sys.exit(0)
