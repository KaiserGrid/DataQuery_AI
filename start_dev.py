#!/usr/bin/env python3
"""
Development startup script for DataQuery AI
Starts both backend and frontend in development mode
"""

import subprocess
import sys
import time
import os
from pathlib import Path
import signal
import threading

def start_backend():
    """Start the backend server"""
    backend_dir = Path("backend")
    python_exe = backend_dir / "venv" / "Scripts" / "python.exe"
    
    if not python_exe.exists():
        print("❌ Backend virtual environment not found!")
        print("💡 Run: cd backend && python -m venv venv && .\\venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        return None
    
    print("🚀 Starting backend server...")
    return subprocess.Popen(
        [str(python_exe), "main.py"],
        cwd=backend_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        universal_newlines=True
    )

def start_frontend():
    """Start the frontend development server"""
    frontend_dir = Path("frontend")
    
    if not (frontend_dir / "node_modules").exists():
        print("❌ Frontend dependencies not installed!")
        print("💡 Run: cd frontend && npm install")
        return None
    
    print("🚀 Starting frontend development server...")
    return subprocess.Popen(
        ["npm", "run", "dev"],
        cwd=frontend_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        universal_newlines=True
    )

def monitor_process(process, name):
    """Monitor a process and print its output"""
    try:
        for line in process.stdout:
            print(f"[{name}] {line.strip()}")
    except:
        pass

def main():
    """Main function to start both services"""
    print("🎯 DataQuery AI Development Server")
    print("=" * 40)
    
    processes = []
    threads = []
    
    try:
        # Start backend
        backend_process = start_backend()
        if backend_process:
            processes.append(("backend", backend_process))
            backend_thread = threading.Thread(
                target=monitor_process, 
                args=(backend_process, "BACKEND"),
                daemon=True
            )
            backend_thread.start()
            threads.append(backend_thread)
            
            # Wait a bit for backend to start
            time.sleep(3)
        
        # Start frontend
        frontend_process = start_frontend()
        if frontend_process:
            processes.append(("frontend", frontend_process))
            frontend_thread = threading.Thread(
                target=monitor_process, 
                args=(frontend_process, "FRONTEND"),
                daemon=True
            )
            frontend_thread.start()
            threads.append(frontend_thread)
        
        if not processes:
            print("❌ Failed to start any services!")
            return 1
        
        print("\n✅ Services started successfully!")
        print("🌐 Backend API: http://127.0.0.1:8000")
        print("🌐 Frontend Dev: http://localhost:5173")
        print("📚 API Docs: http://127.0.0.1:8000/docs")
        print("\n💡 Press Ctrl+C to stop all services")
        
        # Wait for processes
        while True:
            time.sleep(1)
            # Check if any process has died
            for name, process in processes:
                if process.poll() is not None:
                    print(f"❌ {name} process has stopped!")
                    return 1
    
    except KeyboardInterrupt:
        print("\n🛑 Shutting down services...")
        
        # Terminate all processes
        for name, process in processes:
            print(f"   Stopping {name}...")
            try:
                process.terminate()
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        
        print("✅ All services stopped.")
        return 0
    
    except Exception as e:
        print(f"❌ Error: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())