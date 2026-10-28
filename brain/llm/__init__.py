"""LLM commander: turns the bandit's chosen counter plan into per-bot orders.

The policy decides the plan; the LLM only chooses, per bot, among the actions the
plan allows for that bot's role, and writes a short broadcast. Output is
grammar-constrained JSON, validated, and replaced by template orders when it is
invalid, late, or the GPU is busy.
"""
