# Engineering Changes & Fix Documentation (`chnage.md`)

Please see the full documentation in [change.md](file:///c:/gOOGLE/change.md) or [CHANGES.md](file:///c:/gOOGLE/CHANGES.md).

---

## Quick Summary of All Changes

1. **Security & CORS**:
   - Fixed illegal CORS config (`allow_origins=["*"]` + `allow_credentials=True`).
   - Added `X-API-Key` header authentication.
   - Replaced raw exception propagation with internal correlation ID logging.

2. **Graph Traversal & BFS**:
   - Migrated from $O(N)$ `list.pop(0)` to $O(1)$ `collections.deque`.
   - Added `visited_edges` tracking `(from, to, rel)` to prevent cycle duplication.
   - Enqueued canonical entity IDs upon resolution merge.
   - Handled `add_edge()` return values and logged `EDGE_DROP` audit events.

3. **UBO Extraction**:
   - Replaced naive individual check with graph-theoretic controller extraction:
     Natural persons who actively control entities and are not themselves owned or controlled by corporate/trust layers.

4. **Risk Scoring**:
   - Bounded risk points by category to avoid artificial score inflation from node counts.

5. **Semantic Resolution**:
   - Added `text-embedding-004` semantic cosine similarity with offline fallback.

6. **Guardrails**:
   - Expanded text sanitization to all registry text fields (names, addresses, URLs).
   - Enforced read-only boundaries on all crawler operations.

7. **Persistence**:
   - Built `StorageManager` in `src/core/storage.py` for SQLite persistence of investigations and audit logs.

8. **AI Report Generator**:
   - Built `ReportGeneratorAgent` in `src/agents/report_generator.py` for structured KYB summaries.
   - Added `GET /v1/investigation/{id}/report`.

9. **Live Registry Connector**:
   - Added UK Companies House company search and PSC register query.

10. **Deployment**:
    - Added Cloud Run `Dockerfile`, `.dockerignore`, and `docker-compose.yml`.

11. **Testing**:
    - 14/14 unit and integration tests passing (`pytest tests/ -v`).

