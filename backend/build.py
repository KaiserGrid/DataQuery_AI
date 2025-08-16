#!/usr/bin/env python3
"""
Build script for DataQuery AI Backend
Creates a standalone executable using PyInstaller
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

def main():
    """Build the backend executable"""
    print("Building DataQuery AI Backend...")
    
    # Get the current directory
    backend_dir = Path(__file__).parent
    dist_dir = backend_dir / "dist"
    build_dir = backend_dir / "build"
    
    # Clean previous builds
    if dist_dir.exists():
        print("Cleaning previous build...")
        shutil.rmtree(dist_dir)
    
    if build_dir.exists():
        shutil.rmtree(build_dir)
    
    # Run PyInstaller
    spec_file = backend_dir / "build.spec"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--clean",
        "--noconfirm",
        str(spec_file)
    ]
    
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=backend_dir)
    
    if result.returncode == 0:
        print("✅ Backend build completed successfully!")
        
        # Check if executable was created
        if sys.platform == "win32":
            exe_name = "dataquery-ai-backend.exe"
        else:
            exe_name = "dataquery-ai-backend"
        
        exe_path = dist_dir / exe_name
        if exe_path.exists():
            print(f"✅ Executable created: {exe_path}")
            print(f"📦 Size: {exe_path.stat().st_size / (1024*1024):.1f} MB")
        else:
            print("❌ Executable not found in expected location")
            return 1
    else:
        print("❌ Backend build failed!")
        return result.returncode
    
    return 0

if __name__ == "__main__":
    sys.exit(main())