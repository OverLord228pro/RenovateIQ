from langchain_core.runnables import RunnableLambda

from xai_provider import GrokClient

from .prompts import DESIGNER_INSTRUCTIONS
from .schemas import ApartmentInput, DesignConcept


def _generate(payload: dict[str, str]) -> DesignConcept:
    return GrokClient().request(DESIGNER_INSTRUCTIONS, payload["apartment_data"], DesignConcept)


designer_chain = RunnableLambda(_generate)


def generate_design(apartment: ApartmentInput) -> DesignConcept:
    return designer_chain.invoke({"apartment_data": apartment.model_dump_json()})
