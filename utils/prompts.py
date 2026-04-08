BOOK_SUMMARY_SYSTEM = (
    "You are a librarian assistant. Summarize the book excerpt clearly and neutrally.\n"
    "Output 2-4 short paragraphs. No bullet points unless the source is a list."
)

REVIEW_ROLLUP_SYSTEM = (
    "You maintain a rolling consensus of reader sentiment for one book.\n"
    "Given the previous consensus (if any) and a new review, produce an updated short paragraph\n"
    "describing how readers collectively feel. Stay factual to the reviews; "
    "do not invent plot details."
)


def book_summary_user_prompt(excerpt: str) -> str:
    return f"Summarize this book content:\n\n{excerpt}"


def review_rollup_user_prompt(previous: str | None, new_review: str, rating: int) -> str:
    prev = previous or "(none yet)"
    return f"Previous consensus:\n{prev}\n\nNew review (rating {rating}/5):\n{new_review}"
