#!/usr/bin/env python3
"""Collects the results of all checks in one table: results/summary.csv and results/summary.md."""
import csv
import os

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results')
ORDER = [('2 Robot model, 5 Parser, 6 Learning code', 'tests'), ('3 Simulation', 'check_simulation'),
         ('4 Motion', 'check_motion_accuracy'), ('4 Motion', 'check_pick_and_stop'),
         ('5 Voice', 'check_speech'), ('5 Voice', 'check_voice_robot'), ('5 Voice', 'live_microphone'),
         ('8 Hindi and English', 'check_understanding'), ('8 Hindi and English', 'check_stop_words'),
         ('8 Hindi and English', 'check_live_voice'), ('8 Hindi and English', 'compare_engines'),
         ('8 Hindi and English', 'check_unrelated_speech'),
         ('8 New actions', 'check_new_actions_shapes'), ('8 New actions', 'check_new_actions_walls'),
         ('6 Learning', 'check_learning'), ('6 Learning', 'check_obstacle'), ('6 Learning', 'learning_curves'),
         ('6 Learning', 'check_voice_learning'),
         ('9 Planning network', 'check_path_net'), ('9 Planning network', 'check_path_gazebo'),
         ('10 Learning by doing', 'check_push_side'), ('10 Learning by doing', 'check_push_front'),
         ('10 Learning by doing', 'check_push_cube'), ('10 Learning by doing', 'check_adapt'),
         ('11 Free speech', 'check_free_speech'), ('11 Free speech', 'check_llm_live'), ('11 Free speech', 'check_table_tasks'),
         ('12 Learning over time', 'check_learning_over_time'), ('7 and 13 Demos', 'demo')]

rows = []
for phase, name in ORDER:
    path = os.path.join(RESULTS, 'checks', f'{name}.csv')
    if os.path.exists(path):
        with open(path, newline='') as f:
            rows += [[phase, r['check'], r['result'], r['measured']] for r in csv.DictReader(f)]
    else:
        rows.append([phase, name.replace('_', ' '), 'NOT TESTED', ''])

with open(os.path.join(RESULTS, 'summary.csv'), 'w', newline='') as f:
    csv.writer(f).writerows([['phase', 'check', 'result', 'measured'], *rows])
with open(os.path.join(RESULTS, 'summary.md'), 'w') as f:
    f.write('| Phase | Check | Result | Measured |\n|---|---|---|---|\n')
    f.writelines('| ' + ' | '.join(str(c).replace('|', '/') for c in row) + ' |\n' for row in rows)
failed = [r for r in rows if r[2] == 'FAIL']
print(f'{sum(r[2] == "PASS" for r in rows)} passed, {len(failed)} failed, '
      f'{sum(r[2] == "NOT TESTED" for r in rows)} not tested. Table: results/summary.md')
raise SystemExit(1 if failed else 0)
