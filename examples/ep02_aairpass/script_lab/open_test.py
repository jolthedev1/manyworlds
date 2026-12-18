"""Hook-only blind test: three cold opens (main + two alternatives), shuffled per judge, ranked on keep-listening."""
import json, random, sys
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field
from studio.llm import OpenRouterLLM
sys.path.insert(0, str(Path(__file__).parent))
from ab import JsonlCosts, JUDGES

HERE = Path(__file__).parent
OPENS = {k: (HERE / "drafts" / f"open_{k}.txt").read_text().strip() for k in ("main", "alt_a", "alt_b")}


class Rank(BaseModel):
    reasoning: str = Field(description="3-6 sentences quoting lines")
    keep_30s_A: float = Field(ge=0, le=100); keep_30s_B: float = Field(ge=0, le=100); keep_30s_C: float = Field(ge=0, le=100)
    best: Literal["A", "B", "C"]
    worst: Literal["A", "B", "C"]


llm = OpenRouterLLM(costs=JsonlCosts())
out = []
for i, m in enumerate(JUDGES):
    for rep in range(2):
        keys = list(OPENS); random.Random(100 * i + rep).shuffle(keys)
        lab = dict(zip("ABC", keys))
        prompt = ("Three alternative cold opens (the first ~35-45 seconds) for the same faceless business documentary "
                  "about American Airlines' lifetime unlimited pass. You HEAR each once at 155 wpm. Estimate the share "
                  "of viewers still listening at 30 seconds for each, and pick the best and worst.\n\n" +
                  "\n\n".join(f"OPEN {k}\n{OPENS[v]}" for k, v in lab.items()))
        try:
            r = llm.structured(system="You are a senior YouTube retention editor and a demanding viewer.", prompt=prompt,
                               schema=Rank, agent=f"open.{m.split('/')[0]}.{rep}", model=m, effort="low")
        except Exception as e:
            print("ERR", m, e); continue
        d = r.model_dump()
        out.append({"judge": m, "best": lab[r.best], "worst": lab[r.worst],
                    "keep30": {lab[k]: d[f"keep_30s_{k}"] for k in "ABC"}, "reasoning": r.reasoning})
        print(m, rep, "best", lab[r.best], "worst", lab[r.worst], out[-1]["keep30"])
(HERE / "ab_runs" / "opens.json").write_text(json.dumps(out, indent=1))
for k in OPENS:
    print(k, "best", sum(o["best"] == k for o in out), "worst", sum(o["worst"] == k for o in out))
