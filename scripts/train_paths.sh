#!/usr/bin/env bash
# Trains the path network with 3 random seeds at once and keeps the one that is best on a set of its own.
# About 20 minutes. Needs `scripts/setup_venv.sh train`. Don't run it while the simulation runs.
cd "$(dirname "$0")/.."
source env.sh
mkdir -p logs/training
jobs=()
for seed in 0 1 2; do
  python training/train_path_net.py --seed $seed --out logs/training/path_net_$seed.npz "$@" \
    > logs/training/path_net_$seed.log 2>&1 & jobs+=($!)
done
for job in "${jobs[@]}"; do wait "$job" || { echo "Training failed, see logs/training/" >&2; exit 1; }; done
python training/choose_path_net.py logs/training/path_net_{0,1,2}.npz
