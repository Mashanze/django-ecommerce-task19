"""Utilities for retrieving posts from Reddit."""

import logging

import requests


logger = logging.getLogger(__name__)


def get_reddit_posts(subreddit="Python", limit=10):
    """Fetch recent Reddit posts, returning an empty list on failure."""

    url = f"https://www.reddit.com/r/{subreddit}/new.json"
    headers = {"User-Agent": "DjangoEcommerceApp/1.0 (Reddit feed integration)"}

    try:
        response = requests.get(
            url, headers=headers, params={"limit": limit}, timeout=10
        )
        response.raise_for_status()
        data = response.json()

        posts = []
        children = data.get("data", {}).get("children", [])

        for child in children:
            post_data = child.get("data", {})
            permalink = post_data.get("permalink")

            if permalink:
                posts.append(
                    {
                        "title": post_data.get("title", "Untitled"),
                        "author": post_data.get("author", "Unknown"),
                        "permalink": f"https://www.reddit.com{permalink}",
                    }
                )

        return posts

    except (requests.RequestException, ValueError) as error:
        logger.warning("Could not retrieve Reddit posts: %s", error)
        return []
