#!/usr/bin/env python3
"""Make an empty commit when the repository has been quiet for 40 days.

GitHub pauses scheduled workflows in public repositories that have had no
activity for 60 days. One small commit a month keeps the timer running.
"""
import subprocess
import sys
import time

QUIET_DAYS = 40


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def main():
    last = int(git("log", "-1", "--format=%ct"))
    days = (time.time() - last) / 86400
    if days < QUIET_DAYS:
        print(f"Last commit {days:.0f} days ago; nothing to do.")
        return
    git("-c", "user.name=github-actions[bot]",
        "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit", "--allow-empty", "-m", "Keep the scheduled update running")
    git("push")
    print(f"Last commit was {days:.0f} days ago; pushed an empty commit.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print("Keep-alive commit failed:", e.stderr or e, file=sys.stderr)
        sys.exit(0)  # never fail the update over this
