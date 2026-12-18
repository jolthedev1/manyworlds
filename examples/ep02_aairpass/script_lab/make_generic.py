"""Write the deliberately 'competent but generic' baseline with a strong non-Anthropic model, from facts.md.
It must be accurate and professional, in the standard YouTube-explainer register, so the A/B is not a strawman."""
import json
from pathlib import Path
from pydantic import BaseModel
from studio.llm import OpenRouterLLM
import sys
sys.path.insert(0, str(Path(__file__).parent))
from ab import JsonlCosts

HERE = Path(__file__).parent


class Script(BaseModel):
    script: str


facts = (HERE / "facts.md").read_text()
prompt = ("Write a narration script (about 1,400 words, 9 minutes) for a faceless business-documentary YouTube "
          "video about American Airlines' AAirpass, using ONLY facts from the fact base below and respecting its "
          "do-not-say list. Write it the way a competent, professional explainer channel would: a clear hook, "
          "chronological structure, smooth transitions, accurate numbers, a balanced conclusion. Plain narration "
          "only, no stage directions, no headings, numbers written as words. Do not invent quotes.\n\n" + facts)
llm = OpenRouterLLM(costs=JsonlCosts())
r = llm.structured(system="You are a professional scriptwriter for a business explainer YouTube channel.",
                   prompt=prompt, schema=Script, agent="generic.write", model="openai/gpt-5.5", effort="medium")
(HERE / "drafts" / "generic.txt").write_text(r.script.strip() + "\n")
print(len(r.script.split()))
