from __future__ import annotations
import tiktoken


def chunk_by_token_size(
    content: str,
    max_tokens: int = 4096,
    model: str = "cl100k_base",
    overlap_tokens: int = 200,
) -> list[dict]:
    """
    Split content into chunks of at most max_tokens.

    Returns list of {"index": int, "content": str, "token_count": int}.
    Overlap ensures context continuity across chunk boundaries.
    """
    if not content.strip():
        return []
    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be less than max_tokens")

    enc = tiktoken.get_encoding(model)
    tokens = enc.encode(content)

    if len(tokens) <= max_tokens:
        return [{"index": 0, "content": content, "token_count": len(tokens)}]

    chunks: list[dict] = []
    stride = max_tokens - overlap_tokens
    idx = 0
    start = 0
    while start < len(tokens):
        end = min(start + max_tokens, len(tokens))
        chunk_tokens = tokens[start:end]
        chunks.append(
            {
                "index": idx,
                "content": enc.decode(chunk_tokens),
                "token_count": len(chunk_tokens),
            }
        )
        idx += 1
        start += stride
        if end == len(tokens):
            break

    return chunks
