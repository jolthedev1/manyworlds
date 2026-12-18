"""Score final.txt on the house critic_rubric with two non-Anthropic judges; average; run studio.craft.rubric_total."""
import json, sys
from pathlib import Path
from pydantic import BaseModel, Field, create_model
from studio.craft import load, rubric_total
from studio.llm import OpenRouterLLM
sys.path.insert(0, str(Path(__file__).parent))
from ab import JsonlCosts

HERE = Path(__file__).parent
cr = load()
dims = [d["id"] for d in cr["critic_rubric"]["dimensions"]]
Scores = create_model("Scores", **{d: (float, Field(ge=1, le=10)) for d in dims},
                      exits_per_3_min=(float, Field(ge=0, description="average click-away moments per 3 minutes, per persona")),
                      notes=(str, ...))
rubric = json.dumps({k: cr["critic_rubric"][k] for k in ("instructions", "exit_reason_codes", "dimensions")}, indent=1)
personas = json.dumps(cr["personas"], indent=1)
script = (HERE / "final.txt").read_text()
llm = OpenRouterLLM(costs=JsonlCosts())
res = {}
for m in ["openai/gpt-5.5", "google/gemini-3.1-pro-preview"]:
    r = llm.structured(system="You are a demanding editor for a faceless business documentary channel.",
                       prompt=f"Rubric:\n{rubric}\n\nPersonas:\n{personas}\n\nTitle: The Man Who Bought Forever From American Airlines\n\nScript (narrated at ~155 wpm):\n{script}\n\nScore every dimension 1-10 honestly; 7 is good, 9 is rare.",
                       schema=Scores, agent=f"rubric.{m.split('/')[0]}", model=m, effort="medium")
    res[m] = r.model_dump()
avg = {d: sum(v[d] for v in res.values()) / len(res) for d in dims}
ex = sum(v["exits_per_3_min"] for v in res.values()) / len(res)
tot = rubric_total(avg, exits_per_3_min=ex)
(HERE / "ab_runs" / "rubric.json").write_text(json.dumps({"judges": res, "avg": avg, "exits_per_3_min": ex, "total": tot}, indent=1))
print(json.dumps(avg, indent=1), ex, tot)
for m, v in res.items(): print(m, v["notes"][:600])
