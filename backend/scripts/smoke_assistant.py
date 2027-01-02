from app.assistant.agent import answer_question
from app.grounding.validator import validate_grounded_answer
from app.retrieval.retriever import DocumentRetriever
from app.retrieval.types import SearchFilters


def main() -> None:
    query = "How did Apple describe Services revenue?"
    passages = DocumentRetriever().search(
        query, filters=SearchFilters(ticker="AAPL", form="10-K"), top_k=6
    )
    answer = answer_question(query, passages)
    validation = validate_grounded_answer(answer, passages)
    print(f"valid={validation.ok} insufficient_evidence={answer.insufficient_evidence}")
    if validation.error:
        print(f"validation_error={validation.error}")
    print(answer.answer)
    for citation in answer.citations:
        print(
            f"[{citation.citation_index}] chunk={citation.chunk_id}\n  {citation.excerpt}"
        )
    if not validation.ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
