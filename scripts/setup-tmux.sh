#!/usr/bin/env bash
# Vibe Coding V4 tmux session setup — 9-window layout
# Usage: setup-tmux.sh <project-name> <project-root> [ruc_names...]
set -euo pipefail

PROJECT_NAME="${1:?usage: $0 <project-name> <project-root> [ruc1 ruc2 ...]}"
PROJECT_ROOT="$(cd "${2:?}" && pwd)"
shift 2

SESSION="vibe-coding-${PROJECT_NAME}"

# Kill existing session if any
tmux kill-session -t "$SESSION" 2>/dev/null || true

# --- Window 0: Lead + Development RUCs ---
tmux new-session -d -s "$SESSION" -n lead-dev -c "$PROJECT_ROOT"
tmux rename-window -t "$SESSION:0" "lead-dev"
tmux send-keys -t "$SESSION:0.0" "echo '=== Lead Console ==='; echo 'Project: $PROJECT_NAME'; echo 'RUCs: $*'; pwd" C-m
pane=1
for ruc_name in "$@"; do
    tmux split-window -t "$SESSION:0.$((pane - 1))" -c "$PROJECT_ROOT"
    tmux select-layout -t "$SESSION:0" tiled 2>/dev/null || true
    tmux send-keys -t "$SESSION:0.$pane" "echo '=== RUC: $ruc_name ==='; cd '$PROJECT_ROOT'" C-m
    pane=$((pane + 1))
done
if [ "$pane" -le 3 ]; then
    tmux select-layout -t "$SESSION:0" even-vertical 2>/dev/null || true
else
    tmux select-layout -t "$SESSION:0" tiled 2>/dev/null || true
fi

# --- Role windows (9-window V4 layout) ---
# Window 1: Product Manager
tmux new-window -t "$SESSION" -n "product" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:1" "echo '=== Product Manager ==='; cd '$PROJECT_ROOT'" C-m

# Window 2: Architect
tmux new-window -t "$SESSION" -n "architect" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:2" "echo '=== Architect ==='; cd '$PROJECT_ROOT'" C-m

# Window 3: RUC Planner (on demand)
tmux new-window -t "$SESSION" -n "ruc-planner" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:3" "echo '=== RUC Planner ==='; cd '$PROJECT_ROOT'" C-m

# Window 4: Code Reviewer (shared instance)
tmux new-window -t "$SESSION" -n "code-reviewer" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:4" "echo '=== Code Reviewer (shared) ==='; cd '$PROJECT_ROOT'" C-m

# Window 5: Backend Architecture Reviewer (shared instance)
tmux new-window -t "$SESSION" -n "backend-arch-reviewer" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:5" "echo '=== Backend Architecture Reviewer (shared) ==='; cd '$PROJECT_ROOT'" C-m

# Window 6: Frontend Architecture Reviewer (shared instance)
tmux new-window -t "$SESSION" -n "frontend-arch-reviewer" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:6" "echo '=== Frontend Architecture Reviewer (shared) ==='; cd '$PROJECT_ROOT'" C-m

# Window 7: Tester (on demand)
tmux new-window -t "$SESSION" -n "tester" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:7" "echo '=== Tester ==='; cd '$PROJECT_ROOT'" C-m

# Window 8: Technical Writer (on demand)
tmux new-window -t "$SESSION" -n "tech-writer" -c "$PROJECT_ROOT"
tmux send-keys -t "$SESSION:8" "echo '=== Technical Writer ==='; cd '$PROJECT_ROOT'" C-m

# Select window 0, pane 0 (Lead)
tmux select-window -t "$SESSION:0"
tmux select-pane -t "$SESSION:0.0"

echo "tmux session '$SESSION' created."
echo "  lead-dev window: Lead (pane 0) + ${#} development RUCs (panes 1..${#})"
echo "  product, architect, ruc-planner, code-reviewer,"
echo "  backend-arch-reviewer, frontend-arch-reviewer, tester, tech-writer: role windows"
