# Support retrieval reliability lab
This is a standalone, dependency-free retrieval experiment using three synthetic policy documents and the original evaluation fixture from the existing Grounded Support Agent repository. It is not a version of the entire agent or a production deployment.

Run from this directory:
\`python -m unittest test_retrieval_lab -v\`
\`python retrieval_lab.py\`

The baseline reproduces the original rank/coverage approach with the same expanded injection guard as the candidate. The candidate adds handcrafted paraphrase normalization, coverage-based reranking, ambiguous-match abstention and a limited mixed-topic guard. Original fixture 20/24 → 22/24, with correct abstentions 8/8 in both. Additional development fixture 6/10 → 10/10; cases and candidate were co-developed, not independent. No embeddings, LLM calls, or production response evaluation. The guard is not a complete security policy. See retrieval-results.json for errors and timing, and original repository for the API.
