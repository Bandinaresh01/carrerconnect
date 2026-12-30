"""Optional check of public board access. No credentials, contact data or database writes."""

from backend.app.integrations.boards import read_board
from backend.app.services.jobs import Listing, Search, eligible

for board in ("greenhouse:stripe", "lever:meesho"):
    try:
        rows = [Listing(**item).model_dump() for item in read_board(board)]
        india = [
            row
            for row in rows
            if any(
                loc in row["location"].lower()
                for loc in ["india", "hyderabad", "bengaluru", "bangalore"]
            )
        ]
        early = sum(
            any(
                eligible(row, Search(level=k))
                for k in ["Internship", "Entry level", "0–2 years"]
            )
            for row in india
        )
        print(
            f"{board} validated {len(rows)} listings, {len(india)} India location matches, {early} entry-level keyword matches"
        )
    except Exception as e:
        print(board, "unavailable", type(e).__name__)
