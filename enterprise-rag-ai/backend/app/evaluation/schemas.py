from pydantic import BaseModel,Field,ConfigDict,model_validator
from typing import Literal

class Source(BaseModel):
    file_name:str
    contains:str
    page_number:int|None=None
    row_number:int|None=None
    row_end:int|None=None
    section:str|None=None
    department:str|None=None
    version:str|None=None
    sheet_name:str|None=None
    chunk_id:str|None=None
    grade:float=Field(1,gt=0,le=3)

class GoldenItem(BaseModel):
    model_config=ConfigDict(extra="ignore")
    id:str
    question:str
    expected:str
    sources:list[Source]=Field(default_factory=list)
    filters:dict=Field(default_factory=dict)
    category:str="general"
    expected_behavior:str="answer"
    answerable:bool|None=None
    acceptable_routes:list[str]|None=None
    history:list[dict]=Field(default_factory=list)
    # Only for an answer expected to contain exactly this numerical quantity.
    exact_numeric:float|None=None
    expected_unit:str|None=None

class Judgment(BaseModel):
    model_config=ConfigDict(extra="forbid")
    factual_claims:int=Field(ge=0)
    supported_claims:int=Field(ge=0)
    citation_requiring_claims:int=Field(ge=0)
    citation_supported_claims:int=Field(ge=0)
    citation_count:int=Field(ge=0)
    correct_citation_count:int=Field(ge=0)
    answer_relevancy:float=Field(ge=0,le=1)
    context_relevance:float|None=Field(None,ge=0,le=1)
    answer_correctness:float|None=Field(None,ge=0,le=1)
    answer_completeness:float|None=Field(None,ge=0,le=1)
    numerical_accuracy:float|None=Field(None,ge=0,le=1)
    query_rewrite_accuracy:float|None=Field(None,ge=0,le=1)
    ambiguity_resolution_accuracy:float|None=Field(None,ge=0,le=1)
    table_answer_accuracy:float|None=Field(None,ge=0,le=1)
    ocr_answer_accuracy:float|None=Field(None,ge=0,le=1)
    version_conflict_resolution_accuracy:float|None=Field(None,ge=0,le=1)
    rationale:str=Field(max_length=1500)
    @model_validator(mode="after")
    def valid_counts(self):
        if self.supported_claims>self.factual_claims or self.citation_requiring_claims>self.factual_claims or self.citation_supported_claims>self.citation_requiring_claims or self.correct_citation_count>self.citation_count:
            raise ValueError("Invalid claim/citation counts")
        return self
