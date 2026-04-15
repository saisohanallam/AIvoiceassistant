"""
NewsBriefing.py  –  Fetch top headlines or topic-based news via NewsAPI.

Setup:
  1. Get a free API key from https://newsapi.org  (free tier = 100 req/day)
  2. Add to your .env file:  NewsAPIKey=your_key_here
  3. Optionally set country:  NewsCountry=in   (ISO 3166 code, e.g. in/us/gb)

Supported queries (routed from Model.py):
  "news today"                →  top headlines for your country
  "news briefing"             →  same as above
  "latest news"               →  same as above
  "news about cricket"        →  topic-specific search
  "news on Elon Musk"         →  topic-specific search
  "technology news"           →  category news (if no specific topic found)
"""

import requests
from dotenv import dotenv_values
from datetime import datetime

env_vars       = dotenv_values(".env")
NEWS_API_KEY   = env_vars.get("NewsAPIKey", "")
NEWS_COUNTRY   = env_vars.get("NewsCountry", "in")    # default: India
Assistantname  = env_vars.get("Assistantname", "Assistant")

TOP_HEADLINES_URL = "https://newsapi.org/v2/top-headlines"
EVERYTHING_URL    = "https://newsapi.org/v2/everything"

# NewsAPI supported categories for /top-headlines
_CATEGORIES = {
    "business", "entertainment", "general", "health",
    "science", "sports", "technology"
}

# Keywords that mean "give me today's general headlines"
_GENERAL_TRIGGERS = {
    "today", "now", "latest", "current", "briefing",
    "headlines", "top", "morning", "evening", "daily"
}


def _extract_topic(query: str) -> tuple[str | None, str | None]:
    """
    Returns (topic, category) extracted from the query.
    topic    → free-text search term  (e.g. "cricket", "Elon Musk")
    category → one of NewsAPI's categories (e.g. "sports", "technology")
    Both can be None if it's a generic "top headlines" request.
    """
    q = query.lower().strip()

    # Strip leading noise words
    for prefix in ["news about", "news on", "news for", "news regarding",
                   "latest news on", "latest news about", "news briefing",
                   "news today", "latest news", "news"]:
        if q.startswith(prefix):
            q = q[len(prefix):].strip()
            break

    if not q or q in _GENERAL_TRIGGERS:
        return None, None

    # Check if the remaining word is a category
    if q in _CATEGORIES:
        return None, q

    # Otherwise treat it as a free-text topic
    return q, None


def _format_article(i: int, article: dict) -> str:
    title       = article.get("title", "No title").split(" - ")[0].strip()
    source      = article.get("source", {}).get("name", "Unknown source")
    description = article.get("description") or ""
    published   = article.get("publishedAt", "")

    # Shorten description to 120 chars
    if description and len(description) > 120:
        description = description[:117] + "..."

    # Format time nicely
    time_str = ""
    try:
        dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
        time_str = dt.strftime("%d %b, %I:%M %p")
    except Exception:
        pass

    lines = [f"{i}. {title}"]
    lines.append(f"   Source: {source}" + (f"  |  {time_str}" if time_str else ""))
    if description:
        lines.append(f"   {description}")
    return "\n".join(lines)


def GetNews(query: str) -> str:
    """
    Main entry-point called by Main.py.
    Returns a news briefing as a formatted string.
    """
    if not NEWS_API_KEY:
        return (
            "News feature is not configured. "
            "Please add NewsAPIKey to your .env file. "
            "Get a free key at newsapi.org."
        )

    topic, category = _extract_topic(query)

    try:
        if topic:
            # ── Topic search ──────────────────────────────────────────────────
            params = {
                "q":        topic,
                "apiKey":   NEWS_API_KEY,
                "pageSize": 5,
                "language": "en",
                "sortBy":   "publishedAt",
            }
            resp     = requests.get(EVERYTHING_URL, params=params, timeout=8)
            headline = f"📰 Latest news about '{topic.title()}':"

        else:
            # ── Top headlines ─────────────────────────────────────────────────
            params = {
                "country":  NEWS_COUNTRY,
                "apiKey":   NEWS_API_KEY,
                "pageSize": 5,
            }
            if category:
                params["category"] = category
                headline = f"📰 Top {category.capitalize()} Headlines:"
            else:
                headline = "📰 Today's Top Headlines:"

            resp = requests.get(TOP_HEADLINES_URL, params=params, timeout=8)

        # ── Handle API errors ─────────────────────────────────────────────────
        if resp.status_code == 401:
            return "Invalid NewsAPI key. Please check your .env file."

        if resp.status_code == 426:
            return (
                "Your NewsAPI free plan only supports top-headlines. "
                "Try asking for 'news today' or 'latest news' instead."
            )

        resp.raise_for_status()
        data     = resp.json()
        articles = data.get("articles", [])

        # Filter out "[Removed]" articles that NewsAPI sometimes returns
        articles = [
            a for a in articles
            if a.get("title") and "[Removed]" not in a.get("title", "")
        ][:5]

        if not articles:
            return (
                f"I couldn't find any recent news"
                + (f" about '{topic}'" if topic else "")
                + ". Please try a different topic."
            )

        # ── Build full display text ───────────────────────────────────────────
        lines = [headline, ""]
        for i, article in enumerate(articles, 1):
            lines.append(_format_article(i, article))
            lines.append("")

        display_text = "\n".join(lines).strip()

        # ── Build short spoken summary ────────────────────────────────────────
        titles = [
            a.get("title", "").split(" - ")[0].strip()
            for a in articles[:3]
        ]
        if topic:
            spoken = (
                f"Here are the latest news about {topic}. "
                + " Next, ".join(titles[:3])
                + ". The full briefing is on your screen."
            )
        else:
            spoken = (
                "Here are today's top headlines. "
                + " Next, ".join(titles[:3])
                + ". The full briefing is on your screen."
            )

        return f"{spoken}\n\n{display_text}"

    except requests.exceptions.ConnectionError:
        return "I couldn't connect to the news service. Please check your internet connection."
    except requests.exceptions.Timeout:
        return "The news service took too long to respond. Please try again."
    except Exception as e:
        print(f"[News] Unexpected error: {e}")
        return "Sorry, I encountered an error fetching the news."


if __name__ == "__main__":
    test_queries = [
        "news today",
        "news about cricket",
        "technology news",
        "news on Elon Musk",
    ]
    for q in test_queries:
        print(f"\nQuery: {q}")
        print(GetNews(q))
        print("=" * 70)
