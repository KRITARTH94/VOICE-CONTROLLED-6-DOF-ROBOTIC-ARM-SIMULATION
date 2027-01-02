#!/usr/bin/env bash
# Builds report/Robot_Arm_Report.pdf from report/report.typ and the numbers in results/.
#   scripts/build_report.sh            the PDF
#   scripts/build_report.sh --pages    also one picture per page in logs/report_pages/, to look at
cd "$(dirname "$0")/.."
source env.sh
set -euo pipefail           # after env.sh, because the setup file of ROS uses unset variables
python scripts/build_report.py "$@"
