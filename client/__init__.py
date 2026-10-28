"""Adaptive Arena desktop client (Task 12).

Plays the same match code as the simulator (sim.GameSim, SimBot, SimPlayer), so the policy
trained and measured in simulation runs unchanged against a human player. Two brain modes:

- offline: the brain (MatchBrain + LinUCB) runs in-process; the policy is saved to
  data/policies/desktop/ after every match.
- server: the brain server (server/app.py) commands the bots over protocol v1; a local
  shadow brain takes over if the connection drops.

Run:  python -m client --help
"""
