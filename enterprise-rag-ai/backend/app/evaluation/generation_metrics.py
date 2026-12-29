def ratio(a,b):return a/b if b else None

def scores(judgment,golden,details):
    j=judgment
    result={"faithfulness":ratio(j.supported_claims,j.factual_claims),
            "hallucination_rate":ratio(j.factual_claims-j.supported_claims,j.factual_claims),
            "citation_correctness":ratio(j.correct_citation_count,j.citation_count),
            "citation_completeness":ratio(j.citation_supported_claims,j.citation_requiring_claims),
            "answer_relevancy":j.answer_relevancy,"context_relevance":j.context_relevance}
    if details.get("config",{}).get("rewrite"):
        result["query_rewrite_accuracy"]=j.query_rewrite_accuracy
    if golden:
        result.update(answer_correctness=j.answer_correctness,answer_completeness=j.answer_completeness,
                      numerical_accuracy=j.numerical_accuracy)
        if golden.category=="ambiguity" or golden.expected_behavior in ("clarify_or_scope","scope"):
            result["ambiguity_resolution_accuracy"]=j.ambiguity_resolution_accuracy
        if golden.category in ("table","native_pdf_table","full_table_aggregate"):
            result["table_answer_accuracy"]=j.table_answer_accuracy
        if "ocr" in golden.category:result["ocr_answer_accuracy"]=j.ocr_answer_accuracy
        if golden.category in ("temporal","numeric_near_miss","metadata"):result["version_conflict_resolution_accuracy"]=j.version_conflict_resolution_accuracy
        if golden.category.startswith("multi_hop"):result["multi_hop_answer_accuracy"]=j.answer_correctness
    return result
