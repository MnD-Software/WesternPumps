"""Compatibility entry point for the current standalone-workspace browser checks.
Start the isolated workflow preview on port 8021 before running this script.
For source-backed company data, use verify_company_review.py instead.
"""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("verify_design_review.py")), run_name="__main__")
