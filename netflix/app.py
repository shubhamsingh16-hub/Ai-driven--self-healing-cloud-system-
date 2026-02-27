from flask import Flask, jsonify, render_template
from flask_cors import CORS
import time
import sys
import os
import threading
import random

app = Flask(__name__)
CORS(app)

# Track memory leak globally
memory_hog = []

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/health_check')
def health_check():
    # If the app is alive, return 200.
    return jsonify({"status": "healthy"}), 200

@app.route('/stress_cpu')
def stress_cpu():
    # Blocks the main thread heavily to make the UI freeze/janky
    end_time = time.time() + 15 
    while time.time() < end_time:
        _ = [i * i for i in range(50000)]
    return jsonify({"status": "stressed"}), 200

@app.route('/stress_memory')
def stress_memory():
    global memory_hog
    # Append ~100MB chunk on every hit
    try:
        memory_hog.append(' ' * 100 * 10**6) 
        return jsonify({"status": "stressed", "current_size_mb": len(memory_hog)*100}), 200
    except MemoryError:
        os._exit(1) # OOM kill simulation

@app.route('/lag')
def lag():
    # Simulate a DDoS/Severe traffic backlog where endpoint hangs
    time.sleep(15)
    return jsonify({"status": "lagged"}), 200

@app.route('/crash')
def crash():
    # Hard kill instantly. Wait 1 second so the response can be sent to the attacker.
    def kill():
        time.sleep(0.5)
        os._exit(1)
    threading.Thread(target=kill).start()
    return jsonify({"status": "crashing"}), 200

if __name__ == '__main__':
    # Using threaded=True so background health checks can still somewhat fight CPU spikes, 
    # but massive CPU spikes will still drag down the whole worker.
    app.run(host='0.0.0.0', port=5000, threaded=True)
