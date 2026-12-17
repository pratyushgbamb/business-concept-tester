from typing import Literal, Optional
from google import genai
from pydantic import BaseModel, Field

MODEL = "gemini-4-hydrogen"


# --- 1. STRUCTURED OUTPUT SCHEMAS ---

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
        description="Short list of real companies, regulations, or data points found during search."
    )
    hardest_question: str = Field(description="The single toughest question the founder must answer.")


class JudgeVerdict(BaseModel):
    verdict: Literal["GO", "NO-GO", "PIVOT"]
    viability_score: int = Field(description="Score from 1 to 10.")
    rationale: str = Field(description="Balanced 3-sentence synthesis of Builder vs. Skeptic.")
    de_risking_experiments: list[str] = Field(
        description="3 cheap tests to run before spending serious capital."
    )


# --- 2. GENERIC AGENT RUNNER ---

def run_agent(
    client: genai.Client,
    system_instruction: str,
    user_input: str,
    schema: type[BaseModel],
    use_search: bool = False,
) -> BaseModel:
    """Runs one specialized agent and returns a validated Pydantic object."""
    kwargs = {
        "model": MODEL,
        "system_instruction": system_instruction,
        "input": user_input,
        "response_format": {
            "type": "text",
            "mime_type": "application/json",
            "schema": schema.model_json_schema(),
        },
        "generation_config": {"temperature": 0.4},
    }

    # Attach live Google Search grounding when requested
    if use_search:
        kwargs["tools"] = [{"type": "google_search"}]

    interaction = client.interactions.create(**kwargs)
    return schema.model_validate_json(interaction.output_text)


# --- 3. ORCHESTRATOR WITH ROUND 2 REFLECTION LOOP ---

def run_stress_test(idea: str, api_key: str, status_callback=None) -> dict:
    """Runs Round 1, and triggers a Round 2 revision loop if the score is below 6."""
    client = genai.Client(api_key=api_key)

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

    # ROUND 1: SKEPTIC (WITH LIVE WEB SEARCH)
    log("Round 1: Skeptic is searching the live web to attack the assumptions...")
    r1_skeptic = run_agent(
        client=client,
        system_instruction=(
            "You are a ruthless credit risk analyst and investor. Use Google Search to check "
            "real competitors, current market prices, and regulatory hurdles. Tear apart the plan."
        ),
        user_input=(
            f"Original Idea: {idea}\n\n"
            f"Builder's Plan:\n{r1_builder.model_dump_json(indent=2)}"
        ),
        schema=SkepticCritique,
        use_search=True,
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
