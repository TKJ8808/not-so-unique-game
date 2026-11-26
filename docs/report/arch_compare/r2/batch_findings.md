# Batch-built answer cache: does it work? (run r2)

**Idea under test (the user's).** Generate many game situations offline, from many simulated players. Send them to the API many at a time, telling the model to treat each one separately and answer them all in one reply. Then build the answer cache from those replies.

**Tool:** `tools/experiments/batch_cache.py`. **Raw data:** `data/arch_compare/r2/batch/`.

## 1. How many situations does a cache need?

**Setup.** 240 simulated matches. The opponent plays one forced style per match, rotating through rush, flank, cover, snipe, advance, retreat, pickups and the playbook. Situations are taken from the AI's point of view every 0.5 s, with fair perception. No model calls are made in this step.

| Situations generated | Distinct cache signatures |
|---|---|
| 1,000 | 119 |
| 10,000 | 550 |
| 30,000 | 803 |
| 41,748 | 875 |

**Concentration.** A few signatures hold most situations:
- the top 100 signatures hold 76% of situations;
- the top 200 hold 89%;
- the top 500 hold 98%;
- 166 signatures were seen only once.

**Conclusion:** millions of situations are not needed. The signatures level off below about 1,000, and about 500 signatures with a few answers each cover 98% of play.

## 2. Are batched answers the same as one-at-a-time answers?

**Setup.** Each sampled situation comes from a different signature. Each was asked singly the way the game asks, and again inside a numbered batch. "Same answer" compares the whole intent (aim, then the rest of the keys); "same first action" compares only the first action. n is the number of situations compared.

| Model | Same situation asked twice singly | Batch of 10 vs single | Batch of 40 vs single | Requests per answer | Time per answer |
|---|---|---|---|---|---|
| Gemini 3.1 Flash-Lite | 100% same / 100% first (n=19) | 67% / 95% (n=39) | 59% / 87% (n=39) | 1 single; 1/40 batched | 1.23 s single; 0.06 s at batch 40 |
| Nemotron 3.5 Lightning (OpenRouter free) | 80% / 80% (n=5) | 60% / 70% (n=10) | not run (quota) | 1; 1/10 | 0.60 s single; 1.70 s at batch 10 |
| Qwen 2.5 1.5B (local) | 73% / 80% (n=30) | 19% / 27% (n=59) | fails: exceeds the 4,096-token context | 1; 1/10 | 0.28 s; 0.17 s |

**Conclusion:** batching works for Gemini. It needs 40 times fewer requests, and the first action matches the single answer 87–95% of the time. It does not work for the small local model, whose batch answers mostly differ from its single answers.

## 3. The real limit: different situations that share a signature

The cache serves one answer for every situation with the same signature. Here, two different situations with the same signature were each asked singly.

| Model | Same answer | Same first action | Pairs |
|---|---|---|---|
| Gemini 3.1 Flash-Lite | 29% | 71% | 17 |
| Qwen 2.5 1.5B (local) | 25% | 42% | 60 |

The model itself gives a different full answer about 7 times in 10 to situations the cache treats as the same. This is the ceiling for a signature cache, however many answers are collected and however they are collected. It matches the 14–53% live agreement measured in run r1.

## What this means for a better layer

1. **Batching solves the quota problem, not the accuracy problem.**
   - With Gemini, about 500 signatures × 5 answers is 2,500 answers in about 63 requests of 40, which fits the free tier.
   - The limit is the coarse signature itself.
2. **Cache the first action, not the whole key sequence.** At that level Gemini agrees with itself 71% of the time within a signature, and batch answers match single ones 87–95% of the time.
3. **Use nearest neighbours on the full feature vector instead of buckets.** Tens of thousands of batch-generated answers make this affordable. Agreement then has to be measured again.
4. **Distil those answers into the local model by fine-tuning.** This gives local speed with the big model's choices.
   - It is not allowed with Gemini outputs: Google's terms forbid using the service to develop competing models.
   - Use an open-weight teacher whose licence allows it.
5. **Keep replacing the cached answer with the live answer as soon as it arrives.**

## Limits

- Small samples: 17 pairs for Gemini, and only 5–10 situations for Nemotron.
- Gemini was congested on this day.
- Situations come from the Python arena, not Godot.
