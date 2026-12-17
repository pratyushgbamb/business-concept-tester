import time
from typing import Literal
from duckduckgo_search import DDGS
from google import genai
from pydantic import BaseModel, Field

MODEL = "gemini-4-hydrogen"


# --- 1. STRUCTURED OUTPUT SCHEMAS ---

class SearchQueries(BaseModel):
    queries: list[str] = Field(
        description="3 targeted web search queries to verify competitors, pricing, and regulations."
    )


class BuilderPlan(BaseModel):
    business_summary: str = Field(description="2-sentence summary of the business model.")
    estimated_capex: str = Field(description="Rough initial capital requirement with currency.")
    unit_economics: str = Field(description="Revenue per unit, COGS, and gross margin estimate.")
    go_to_market: list[str] = Field(description="3 concrete steps to get the first 10 customers.")
    key_assumptions: list[str] = Field(description="3 critical assumptions that must hold true.")


class SkepticCritique(BaseModel):
    fatal_flaws: list[str] = Field(description="Top 3 structural risks or blind spots.")
    working_capital_traps: str = Field(description="Where cash flow will get stuck.")
    market_reality_check: str = Field(
        description="Real-world competitors, regulations, or pricing data found via web search."
    )
    sources_referenced: list[str] = Field(
        description="Short list of real companies, regulations, or URLs found during search."
    )
    hardest_question: str = Field(description="The single toughest question the founder must answer.")


class JudgeVerdict(BaseModel):
    verdict: Literal["GO", "NO-GO", "PIVOT"]
    viability_score: int = Field(description="Score from 1 to 10.")
    rationale: str = Field(description="Balanced 3-sentence synthesis of Builder vs. Skeptic.")
    de_risking_experiments: list[str] = Field(
        description="3 cheap tests to run before spending serious capital."
    )


# --- 2. FREE DUCKDUCKGO SEARCH TOOL ---

def search_duckduckgo(query: str, max_results: int = 3) -> str:
    """Runs a free DuckDuckGo text search with a strict 10-second timeout."""
    try:
        with DDGS(timeout=10) as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return f"No results found for: {query}"

        formatted = []
        for r in results:
            formatted.append(
                f"- Title: {r.get('title', 'N/A')}\n"
                f"  URL: {r.get('href', 'N/A')}\n"
                f"  Snippet: {r.get('body', 'N/A')}"
            )
        return "\n".join(formatted)
    except Exception as e:
        return f"Search skipped/timed out for '{query}': {e}"


# --- 3. GENERIC AGENT RUNNER ---

def run_agent(
    client: genai.Client,
    system_instruction: str,
    user_input: str,
    schema: type[BaseModel],
) -> BaseModel:
    """Runs one specialized agent and returns a validated Pydantic object."""
    interaction = client.interactions.create(
        model=MODEL,
        system_instruction=system_instruction,
        input=user_input,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": schema.model_json_schema(),
        },
        generation_config={"temperature": 0.4},
    )
    return schema.model_validate_json(interaction.output_text)


# --- 4. ORCHESTRATOR WITH DUCKDUCKGO & ROUND 2 REFLECTION LOOP ---

def run_stress_test(idea: str, api_key: str, status_callback=None) -> dict:
    """Runs Round 1 with live DuckDuckGo search, and triggers Round 2 if score is below 6."""
client = genai.Client(
        api_key=api_key,
        http_options={"timeout": 30},
    )

    def log(msg: str):
        if status_callback:
            status_callback(msg)

    # ROUND 1: BUILDER
    log("Round 1: Builder is drafting the initial business plan...")
    r1_builder = run_agent(
        client=client,
        system_instruction=(
            "You are a pragmatic startup and MSME operations strategist. "
            "Draft a realistic, numbers-first business plan. Avoid hype."
        ),
        user_input=f"Draft a feasibility plan for this business idea: {idea}",
        schema=BuilderPlan,
    )

    # ROUND 1: SKEPTIC (STEP A - PLAN SEARCHES)
    log("Round 1: Skeptic is deciding what to fact-check on the web...")
    search_plan = run_agent(
        client=client,
        system_instruction=(
            "You are a skeptical credit risk analyst. Given a business plan, generate "
            "3 short, specific web search queries to verify real competitors, current "
            "market pricing, or regulatory hurdles."
        ),
        user_input=(
            f"Original Idea: {idea}\n\n"
            f"Builder's Plan:\n{r1_builder.model_dump_json(indent=2)}"
        ),
        schema=SearchQueries,
    )

    # ROUND 1: SKEPTIC (STEP B - EXECUTE DUCKDUCKGO SEARCHES)
    web_research = []
    for i, q in enumerate(search_plan.queries[:3]):
        log(f"Searching DuckDuckGo ({i + 1}/3): {q}")
        web_research.append(f"### Query: {q}\n{search_duckduckgo(q)}")
        if i < 2:
            time.sleep(1)  # Brief pause to avoid cloud IP rate limits

    compiled_research = "\n\n".join(web_research)

    # ROUND 1: SKEPTIC (STEP C - CRITIQUE WITH LIVE DATA)
    log("Round 1: Skeptic is analyzing the live web results and attacking the plan...")
    r1_skeptic = run_agent(
        client=client,
        system_instruction=(
            "You are a ruthless credit risk analyst and investor. Use the provided live "
            "web search results to tear apart the Builder's plan. Cite real competitors, "
            "prices, regulations, or URLs found in the search results."
        ),
        user_input=(
            f"Original Idea: {idea}\n\n"
            f"Builder's Plan:\n{r1_builder.model_dump_json(indent=2)}\n\n"
            f"Live DuckDuckGo Web Research:\n{compiled_research}"
        ),
        schema=SkepticCritique,
    )

    # ROUND 1: JUDGE
    log("Round 1: Judge is scoring the plan...")
    r1_judge = run_agent(
        client=client,
        system_instruction=(
            "You are an impartial investment committee chair. Weigh the Builder's plan "
            "against the Skeptic's web-verified critique and score it honestly from 1 to 10."
        ),
        user_input=(
            f"Original Idea: {idea}\n\n"
            f"Builder's Plan:\n{r1_builder.model_dump_json(indent=2)}\n\n"
            f"Skeptic's Critique:\n{r1_skeptic.model_dump_json(indent=2)}"
        ),
        schema=JudgeVerdict,
    )

    results = {
        "r1_builder": r1_builder,
        "r1_skeptic": r1_skeptic,
        "r1_judge": r1_judge,
        "triggered_round_2": False,
        "r2_builder": None,
        "r2_judge": None,
    }

    # ROUND 2: CONDITIONAL REFLECTION LOOP
    if r1_judge.viability_score < 6:
        results["triggered_round_2"] = True

        log(
            f"Score was {r1_judge.viability_score}/10. "
            "Triggering Round 2: Builder is revising the plan to fix fatal flaws..."
        )
        r2_builder = run_agent(
            client=client,
            system_instruction=(
                "You are a pragmatic operations strategist. Your first plan scored poorly. "
                "Revise the business model, pricing, or target niche to directly solve the "
                "Skeptic's fatal flaws and working capital traps."
            ),
            user_input=(
                f"Original Idea: {idea}\n\n"
                f"Your Round 1 Plan:\n{r1_builder.model_dump_json(indent=2)}\n\n"
                f"Skeptic's Critique:\n{r1_skeptic.model_dump_json(indent=2)}\n\n"
                f"Judge's Round 1 Rationale:\n{r1_judge.rationale}"
            ),
            schema=BuilderPlan,
        )

        log("Round 2: Judge is re-evaluating the revised plan...")
        r2_judge = run_agent(
            client=client,
            system_instruction=(
                "You are an impartial investment committee chair. Evaluate whether the "
                "Builder's Round 2 revision actually solved the Skeptic's core risks."
            ),
            user_input=(
                f"Original Idea: {idea}\n\n"
                f"Skeptic's Critique:\n{r1_skeptic.model_dump_json(indent=2)}\n\n"
                f"Builder's REVISED Round 2 Plan:\n{r2_builder.model_dump_json(indent=2)}"
            ),
            schema=JudgeVerdict,
        )

        results["r2_builder"] = r2_builder
        results["r2_judge"] = r2_judge

    return results
