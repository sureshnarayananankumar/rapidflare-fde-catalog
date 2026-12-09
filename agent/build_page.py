"""Build the demo agent page: inject the catalog, system prompt and demo queries into page_template.html.

Run after the pipeline:  python agent/build_page.py   ->  agent/demo_agent.html
This step is presentation only; the agent (Claude) runs in the page, never inside the ingestion pipeline.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
catalog = json.loads((HERE / "agent_catalog.json").read_text())
prompt = (HERE / "system_prompt.md").read_text()
demo = json.loads((HERE / "demo_queries.json").read_text())

safe_json = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
page = (HERE / "page_template.html").read_text()
page = (page.replace("__CATALOG__", safe_json(catalog))
            .replace("__PROMPT__", prompt.replace("</", "<\\/"))
            .replace("__DEMO__", safe_json(demo)))
(HERE / "demo_agent.html").write_text(page)
print(f"wrote demo_agent.html ({len(page)//1024} KB)")
