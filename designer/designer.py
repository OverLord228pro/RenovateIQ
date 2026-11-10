from xml.etree.ElementTree import indent

from langchain_core.output_parsers import PydanticOutputParser
from .schemas import ApartmentInput, DesignConcept
from .llm_config import get_model
from .prompts import DESIGNER_PROMPT

parser = PydanticOutputParser(pydantic_object = DesignConcept)
model = get_model()
promt = DESIGNER_PROMPT.partial(format_instructions=parser.get_format_instructions)

designer_chain = promt | model | parser

def generate_design(apartment: ApartmentInput) -> DesignConcept:
    apartment_data = apartment.model_dump_json(indent=2)
    result = designer_chain.invoke(
        {
        "apartment_data" : apartment_data
        }
    )
    return result