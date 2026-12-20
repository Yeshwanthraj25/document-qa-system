from src.client.findmyjobss_client import parse_listings


def test_parse_listing_metadata_only():
    html = """
    <article class="post" id="post-123">
      <h2 class="entry-title"><a href="/example/">Python Developer | Chennai</a></h2>
      <span itemprop="datePublished"> December 20, 2026 </span>
      <div class="entry-content">Article body must not be copied.</div>
    </article>
    <article class="post" id="post-124">
      <h2 class="entry-title"><a href="https://example.org/">Other</a></h2>
      <span itemprop="datePublished">December 20, 2026</span>
    </article>
    """
    jobs = parse_listings(html, "https://findmyjobss.com")
    assert len(jobs) == 1
    assert jobs[0].id == 123
    assert jobs[0].source == "findmyjobss"
    assert jobs[0].link == "https://findmyjobss.com/example/"
    assert jobs[0].text == jobs[0].title == "Python Developer | Chennai"
    assert jobs[0].posted_at.isoformat() == "2026-12-19T18:30:00+00:00"
