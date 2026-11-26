# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6f2c13cbfc322d96807a
"""LLM commander: turns the bandit's chosen counter plan into per-bot orders.

The policy decides the plan; the LLM only chooses, per bot, among the actions the
plan allows for that bot's role, and writes a short broadcast. Output is
grammar-constrained JSON, validated, and replaced by template orders when it is
invalid, late, or the GPU is busy.
"""
