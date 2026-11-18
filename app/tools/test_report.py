"""Runs the test suite and writes docs/test-results/lms_test_cases.csv (one row per test,
with the report's TC ID where the test implements one) and junit.xml.

Usage: python tools/test_report.py
"""
import csv
import datetime
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "test-results"
LEVEL = {"test_unit_": "Unit", "test_db_integrity": "Database", "test_architecture": "Architecture",
         "test_i18n": "Static (i18n)"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    junit = OUT / "junit.xml"
    rc = subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests",
                          f"--junitxml={junit}"], cwd=ROOT)
    rows = []
    for case in ET.parse(junit).iter("testcase"):
        name, cls = case.get("name"), case.get("classname")
        module = cls.split(".")[-1]
        result = "Passed"
        if case.find("failure") is not None or case.find("error") is not None:
            result = "Failed"
        elif case.find("skipped") is not None:
            result = "Skipped"
        m = re.match(r"test_TC_(UC\d{3}|Cross)_(\d{2}|I\d)_?(.*)", name)
        if m:
            tc = f"TC-{m.group(1)}-{m.group(2)}"
            scenario = m.group(3)
            uc = m.group(1) if m.group(1) != "Cross" else "Cross-cutting"
        else:
            tc, uc = "", ""
            scenario = re.sub(r"^test_", "", name)
            hit = re.match(r"(NFR)_(\d{2})_(.*)", scenario)
            if hit:
                tc, uc, scenario = f"NFR-{hit.group(2)}", "Non-functional", hit.group(3)
            mc = re.match(r"check_(\d{2})_(.*)", scenario)
            if mc:
                tc, uc, scenario = f"DB-{mc.group(1)}", "6.1.5 DB integrity", mc.group(2)
        scenario = re.sub(r"\[.*\]$", "", scenario).replace("_", " ").strip()
        param = re.search(r"\[(.*)\]$", name)
        if param:
            scenario += f" [{param.group(1)}]"
        level = next((v for k, v in LEVEL.items() if module.startswith(k)), "System / integration")
        rows.append({"TC ID": tc, "Use case / area": uc or module.replace("test_", ""),
                     "Scenario": scenario, "Level": level, "Test (file::function)": f"tests/{module}.py::{name}",
                     "Result": result, "Time (s)": case.get("time"), "Run": datetime.date.today().isoformat()})
    rows.sort(key=lambda r: (r["TC ID"] == "", r["TC ID"], r["Test (file::function)"]))
    with open(OUT / "lms_test_cases.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    report_ids = {r["TC ID"] for r in rows if re.match(r"TC-(UC\d{3}-\d{2}|Cross-\d{2})$", r["TC ID"])}
    passed = sum(r["Result"] == "Passed" for r in rows)
    print(f"{len(rows)} tests, {passed} passed; report test cases implemented: {len(report_ids)}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
