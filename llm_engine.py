import os
import logging
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()


def _get_chain(api_key_override: str = None, provider_override: str = None):
    """Build and return the appropriate LangChain LLM chain."""
    from langchain_core.prompts import PromptTemplate
    from langchain_core.output_parsers import StrOutputParser

    prompt = PromptTemplate(
        input_variables=[
            "dataset_label", "base_value", "scenario_last_value",
            "delta_pct", "trend_direction", "scenario_description",
            "factor", "change_pct", "direction",
        ],
        template="""You are an expert business analyst AI.
A user is exploring a data simulation scenario using "The Data Time-Machine" analytics platform.

Dataset: {dataset_label}
Current (Baseline) Forecast Value: {base_value}
Trend Direction: {trend_direction}

Scenario Applied: {scenario_description}
  - Factor Affected: {factor}
  - Change: {direction} by {change_pct}%
  - Scenario Projected Value: {scenario_last_value}
  - Delta vs Baseline: {delta_pct}% change

Write a concise, professional business narrative (3-5 sentences) that:
1. Summarizes what the scenario means in plain English
2. Explains the projected impact on the business metric
3. Highlights one key risk or opportunity this scenario presents
4. Suggests one strategic action the business could take

Use confident, executive-level language. Be specific with numbers. Do NOT use bullet points.""",
    )

    output_parser = StrOutputParser()

    # Use per-request override key/provider if provided (from UI settings modal)
    effective_key = api_key_override or os.getenv("OPENAI_API_KEY", "")
    effective_provider = (provider_override or LLM_PROVIDER).lower()

    if effective_provider == "ollama":
        from langchain_community.llms import Ollama
        ollama_model = os.getenv("OLLAMA_MODEL", "llama3")
        ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        llm = Ollama(model=ollama_model, base_url=ollama_url)
    else:
        from langchain_openai import ChatOpenAI
        if not effective_key or effective_key.startswith("sk-your"):
            raise ValueError("No valid OPENAI_API_KEY. Set in .env, or enter key in the UI Settings ⚙️")
        llm = ChatOpenAI(model="gpt-3.5-turbo", temperature=0.7, api_key=effective_key)

    return prompt | llm | output_parser


def generate_narrative(
    dataset_label, base_value, scenario_last_value, delta_pct,
    trend_direction, scenario_description, factor, change_pct, direction,
    api_key_override: str = None,
    provider_override: str = None,
) -> dict:
    """Use LangChain to generate a business narrative for a scenario."""
    effective_provider = (provider_override or LLM_PROVIDER).lower()
    if effective_provider == "template":
        return _fallback_narrative(
            dataset_label, base_value, scenario_last_value, delta_pct,
            trend_direction, factor, change_pct, direction
        )

    try:
        chain = _get_chain(
            api_key_override=api_key_override,
            provider_override=effective_provider,
        )
        narrative = chain.invoke({
            "dataset_label":       dataset_label,
            "base_value":          f"{base_value:,.2f}",
            "scenario_last_value": f"{scenario_last_value:,.2f}",
            "delta_pct":           f"{delta_pct:+.2f}",
            "trend_direction":     trend_direction,
            "scenario_description":scenario_description,
            "factor":              factor.replace("_", " ").title(),
            "change_pct":          f"{change_pct * 100:.1f}",
            "direction":           direction,
        })
        return {"narrative": narrative.strip(), "provider": effective_provider, "success": True}
    except Exception as e:
        logger.warning(f"LLM generation failed: {e}. Using template fallback.")
        return _fallback_narrative(
            dataset_label, base_value, scenario_last_value, delta_pct,
            trend_direction, factor, change_pct, direction
        )


def _fallback_narrative(
    dataset_label, base_value, scenario_last_value, delta_pct,
    trend_direction, factor, change_pct, direction
) -> dict:
    """Template-based narrative fallback when no LLM is configured."""
    factor_label = factor.replace("_", " ").title()
    impact   = "increase" if delta_pct > 0 else "decrease"
    abs_delta = abs(delta_pct)
    sign     = "+" if delta_pct > 0 else "-"

    narrative = (
        f"The simulation indicates that a {change_pct * 100:.0f}% {direction} in {factor_label} "
        f"would {impact} the projected {dataset_label} outcome by approximately {abs_delta:.1f}% "
        f"({sign}{abs(scenario_last_value - base_value):,.1f} units) compared to the baseline forecast of {base_value:,.1f}. "
        f"The overall trend remains {trend_direction}ward, though this scenario introduces additional "
        f"{'pressure on margins' if delta_pct < 0 else 'upside potential for growth'}. "
        f"To mitigate risk, strategic planners should "
        f"{'diversify suppliers and negotiate long-term contracts' if 'cost' in factor else 'capitalize on this momentum through targeted investment'}. "
        f"Monitoring this factor monthly and adjusting the operational plan accordingly will be critical for maintaining forecast accuracy."
    )
    return {
        "narrative": narrative,
        "provider":  "template_fallback",
        "success":   True,
        "note":      "LLM not configured — enter your OpenAI key in ⚙️ Settings or set LLM_PROVIDER=ollama in .env",
    }
