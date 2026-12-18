# Judge qualification

Gold set: 11 pairs (and_then: 1, flattened: 1, history: 3, hype: 1, info_dump: 1, number_fog: 1, protagonist_removed: 1, spoiled_loop: 1, template_tics: 1), hash e95575210721. Each judge reads every pair in both orders. Qualified: accuracy >= 80% AND order-consistency >= 85%. Weight = log-odds of accuracy (Laplace-smoothed).

| Judge | Accuracy | Order-consistency | Weight | Qualified | and_then | flattened | history | hype | info_dump | number_fog | protagonist_removed | spoiled_loop | template_tics |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| openai/gpt-6.2-sol | 91% (20/22) | 100% (11/11) | 1.9459 | yes | 2/2 | 2/2 | 4/6 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| google/gemini-4-hydrogen | 91% (20/22) | 100% (11/11) | 1.9459 | yes | 2/2 | 2/2 | 4/6 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| qwen/qwen4-max | 95% (21/22) | 91% (10/11) | 2.3979 | yes | 2/2 | 2/2 | 5/6 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| moonshotai/kimi-k3.1-pro | 91% (20/22) | 82% (9/11) | 1.9459 | NO | 2/2 | 2/2 | 5/6 | 2/2 | 2/2 | 2/2 | 2/2 | 1/2 | 2/2 |
| anthropic/claude-sonnet-5.5 | 95% (21/22) | 91% (10/11) | 2.3979 | yes | 2/2 | 2/2 | 5/6 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
