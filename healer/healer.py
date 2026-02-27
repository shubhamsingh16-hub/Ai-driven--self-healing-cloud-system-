import time
import requests
import docker
import numpy as np
import json
from sklearn.ensemble import IsolationForest

DOCKER_CONTAINER_NAME = "patient_netflix" 
TARGET_APP_URL = "http://patient:5000/" # Using Docker Compose internal DNS
DASHBOARD_API_URL = "http://dashboard:8080/api/telemetry"

print("[SYSTEM] Booting Sentinel Watchdog...", flush=True)

try:
    # Connects via the mounted socket /var/run/docker.sock
    client = docker.from_env()
    print("[SYSTEM] Successfully connected to Docker Daemon.", flush=True)
except Exception as e:
    print(f"[SYSTEM ERROR] Could not connect to Docker: {e}", flush=True)
    exit(1)

# Pre-train Model
X_train = np.array([[1.0, 10.0], [2.0, 15.0], [1.5, 12.0], [3.0, 20.0], [0.5, 8.0]])
model = IsolationForest(contamination=0.1, random_state=42)
model.fit(X_train)

def push_telemetry(cpu, mem, lat, status, c_state, msg=None):
    """Pushes the real-time telemetry to the Dashboard GUI over HTTP."""
    payload = {
        "cpu": cpu or 0,
        "memory": mem or 0,
        "latency": lat or 0,
        "status": status,
        "container_state": c_state,
        "log_msg": msg
    }
    try:
        requests.post(DASHBOARD_API_URL, json=payload, timeout=2)
    except requests.exceptions.RequestException:
        pass # Dashboard might be down temporarily

def getContainerMetrics():
    try:
        container = client.containers.get(DOCKER_CONTAINER_NAME)
        stats = container.stats(stream=False)
        c_state = container.status
        
        cpu_percent = 0.0
        try:
            cpu_delta = stats['cpu_stats']['cpu_usage']['total_usage'] - stats['precpu_stats']['cpu_usage']['total_usage']
            sys_delta = stats['cpu_stats']['system_cpu_usage'] - stats['precpu_stats']['system_cpu_usage']
            if 'online_cpus' in stats['cpu_stats']: cpus = stats['cpu_stats']['online_cpus']
            elif 'percpu_usage' in stats['cpu_stats']['cpu_usage']: cpus = len(stats['cpu_stats']['cpu_usage']['percpu_usage'])
            else: cpus = 1
            if sys_delta > 0.0 and cpu_delta > 0.0:
                cpu_percent = (cpu_delta / sys_delta) * cpus * 100.0
        except KeyError: pass
            
        try:
            mem_mb = stats['memory_stats']['usage'] / (1024 * 1024)
        except KeyError: mem_mb = 0.0
        
        return cpu_percent, mem_mb, c_state, container
    except docker.errors.NotFound:
        return None, None, "dead", None
    except Exception:
        return None, None, "error", None

def getHttpMetrics():
    start_time = time.time()
    try:
        response = requests.get(TARGET_APP_URL + "health_check", timeout=5)
        latency = (time.time() - start_time) * 1000
        return response.status_code, latency
    except requests.exceptions.RequestException:
        return 500, (time.time() - start_time) * 1000

def heal(container, issue):
    msg1 = f"[CRITICAL] Neural Net detected {issue}. Pending Analysis..."
    print(msg1, flush=True)
    push_telemetry(None, None, None, 500, "healing_wait", msg1)
    
    # --- V2 PRESENTATION SUSPENSE DELAY ---
    # This leaves the dashboard charts spiked and status red for 15s
    # so the audience can clearly see the attack's effect before the auto-heal.
    time.sleep(15)
    
    try:
        if issue in ["Crash", "High Latency"]:
            msg2 = f"[HEALER] Action Execution: Restarting '{DOCKER_CONTAINER_NAME}'"
            print(msg2, flush=True)
            push_telemetry(None, None, None, 500, "restarting", msg2)
            container.restart()
        else:
            msg2 = f"[HEALER] Action Execution: Target Redeploy (Stop/Start)"
            print(msg2, flush=True)
            push_telemetry(None, None, None, 500, "redeploying", msg2)
            container.stop()
            container.start()
        
        msg3 = "[SYSTEM] Remediation Applied. Calibrating internal sensors (5s delay)."
        print(msg3, flush=True)
        push_telemetry(None, None, None, 200, "running", msg3)
        time.sleep(5)
    except Exception as e:
        msgErr = f"[ERROR] Healing failed: {e}"
        print(msgErr, flush=True)
        push_telemetry(None, None, None, 500, "dead", msgErr)

def run():
    print("[SYSTEM] Monitoring Active.", flush=True)
    push_telemetry(0, 0, 0, 200, "waiting", "[SYSTEM] Healer Agent online and bound to Netflix Target.")
    
    while True:
        cpu, mem, c_state, container = getContainerMetrics()
        
        if not container:
            time.sleep(1)
            continue
            
        status_code, latency = getHttpMetrics()
        
        push_telemetry(cpu, mem, latency, status_code, c_state, None)
        
        issue_detected = None
        
        if latency > 2500 or status_code != 200:
            if status_code == 500 or status_code == 0: issue_detected = "Crash"
            else: issue_detected = "High Latency"
                
        if not issue_detected and cpu is not None and mem is not None:
            pred = model.predict([[cpu, mem]])
            if pred[0] == -1:
                # thresholds
                if cpu > 80.0 or mem > 40.0: 
                    issue_detected = "Resource Exhaustion"

        if issue_detected:
            heal(container, issue_detected)
            
        time.sleep(1)

if __name__ == "__main__":
    run()
