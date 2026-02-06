
import sys
import os
import logging
from pathlib import Path

# Add src to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root / "src"))

from inspoflow_v1.api.app import setup_logging

def verify_logging():
    print("Verifying logging setup...")
    
    # 1. Clean up potential previous log
    log_file = Path("logs/inspoflow_api.log")
    if log_file.exists():
        try:
            os.remove(log_file)
            print("  Removed existing log file.")
        except Exception as e:
            print(f"  Warning: Could not remove existing log file: {e}")

    # 2. Run setup
    print("  Running setup_logging()...")
    setup_logging()

    # 3. Log something
    print("  Logging test message...")
    logging.info("This is a test log message.")
    logging.error("This is a test error message.")

    # 4. Check file existence and content
    if log_file.exists():
        print(f"  [SUCCESS] Log file created at {log_file}")
        content = log_file.read_text(encoding="utf-8")
        print(f"  Log Content:\n{'-'*20}\n{content}{'-'*20}")
        if "test log message" in content:
            print("  [SUCCESS] Content verification passed.")
        else:
            print("  [FAILURE] Test message not found in log file.")
    else:
        print(f"  [FAILURE] Log file not found at {log_file}")

if __name__ == "__main__":
    verify_logging()
