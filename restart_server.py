"""Stop any running BMO server, then start a fresh one in the background."""
import os, subprocess, sys, time

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# 1) kill old bmo_server python processes
killed = []
out = subprocess.run(
    ["wmic", "path", "win32_process",
     "where", "name='python.exe'",
     "get", "ProcessId,CommandLine", "/format:csv"],
    capture_output=True, text=True, errors="ignore").stdout
for line in out.splitlines():
    if "bmo_server" in line:
        pid = line.strip().split(",")[-1].strip()
        if pid.isdigit():
            subprocess.run(["taskkill", "/F", "/PID", pid],
                           capture_output=True)
            killed.append(pid)
print("killed:", killed or "none")
time.sleep(2)

# 2) confirm port free
ns = subprocess.run("netstat -ano", capture_output=True, text=True).stdout
busy = [l for l in ns.splitlines() if ":5000" in l and "LISTENING" in l]
print("port 5000:", busy or "free")

# 3) start fresh, detached
py = os.path.join(".venv", "Scripts", "python.exe") if sys.platform == "win32" else "python3"
log = open("server_run.log", "ab", buffering=0)
p = subprocess.Popen([py, "bmo_server.py"], stdout=log,
                     stderr=subprocess.STDOUT,
                     creationflags=subprocess.CREATE_NEW_PROCESS_GROUP |
                                    subprocess.DETACHED_PROCESS)
print("started bmo_server.py PID", p.pid)
