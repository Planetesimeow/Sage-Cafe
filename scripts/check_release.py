"""Check the release without using a real account, handbook or AI service."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", action="store_true", help="同时检查 Docker 镜像、账户和备份恢复")
    args = parser.parse_args()
    python = [sys.executable, "-B"]
    subprocess.run([*python, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"], cwd=ROOT, check=True)
    tests = sorted((ROOT / "tests").glob("*.test.mjs"))
    subprocess.run(["node", "--test", *tests], cwd=ROOT, check=True)
    subprocess.run([*python, "-m", "admissions.build_intakes", "--check"], cwd=ROOT, check=True)
    with TemporaryDirectory() as output:
        subprocess.run([*python, "scripts/make_offline.py", Path(output) / "sage-cafe.html"], cwd=ROOT, check=True)
    if args.container:
        subprocess.run([*python, "scripts/check_cloud.py"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
