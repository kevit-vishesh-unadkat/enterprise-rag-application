"""Conservative local gate. Explicit field=value filters never need a remote extractor."""
import re

def rewrite_reason(question, history, explicit):
    if history:return "conversation"
    if re.search(r"\b(it|they|them|that|those|this|same|previous|former|latter|above)\b",question,re.I):
        return "reference"
    if len(question.split())<=3:return "fragment"
    if re.search(r"\b(according to|version|v20\d\d|department|policy for|compare|difference between)\b",question,re.I) and not explicit:
        return "possible_metadata_or_ambiguity"
    return None

def structured_intent(question):
    if re.search(r"\b[A-Z]{2,}(?:-[A-Z]+)?-\d+\b",question) and not re.search(r"\b(sum|total|average|count|mean|avg|group by)\b",question,re.I):
        return "lookup"
    if re.search(r"\b(how many|count|number of|sum|total|average|mean|avg|minimum|maximum|min|max|highest|lowest)\b",question,re.I):
        return "aggregate"
    return None
