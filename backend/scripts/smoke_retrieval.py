from app.retrieval.retriever import DocumentRetriever
from app.retrieval.types import SearchFilters


def main() -> None:
    query = "How did Apple describe Services revenue?"
    passages = DocumentRetriever().search(
        query, filters=SearchFilters(ticker="AAPL", form="10-K"), top_k=5
    )
    if not passages:
        print(
            "No passages matched. Check that filing chunks and embeddings have been loaded."
        )
        return
    for rank, passage in enumerate(passages, start=1):
        print(
            f"\n{rank}. {passage.ticker} {passage.form} FY{passage.fiscal_year} page={passage.page} score={passage.fusion_score:.4f}"
        )
        print(f"chunk_id={passage.chunk_id} section={passage.section}")
        print(passage.text[:900])


if __name__ == "__main__":
    main()
