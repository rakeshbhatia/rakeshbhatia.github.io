---
title: "Counting an Event Once in PostgreSQL"
slug: counting-an-event-once-in-postgresql
description: "How a unique constraint and data-modifying CTEs keep daily and lifetime click counters consistent under concurrent requests."
deck: "A practical SQL pattern for deduplicating incoming events and updating counters in the same transaction."
date: 2026-12-13
type: Technical Note
minutes: 5
tags: [PostgreSQL, SQL, Concurrency, Data Engineering]
social_image: /assets/social-preview/counting-an-event-once-in-postgresql.png
cta_title: "Building reliable analytics or data pipelines?"
cta_body: "I work on Python and PostgreSQL systems with an emphasis on data correctness and maintainability."
cta_subject: "Data Engineering Project"
---

# Counting an Event Once in PostgreSQL

<figure class="article-diagram">
<img src="../../assets/social-preview/counting-an-event-once-in-postgresql.png" alt="Incoming requests sharing an event identity pass through a PostgreSQL unique constraint before a single daily and lifetime counter increment." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 1. A composite unique constraint determines whether an incoming event contributes to the daily and lifetime counters.</figcaption>
</figure>

While building click analytics for a news intelligence platform, I needed to count how many distinct visitors clicked an article each day. A visitor could click the same link several times, but I wanted those clicks to contribute only once to that day's count. I also wanted a running total for each article.

The difficult part was handling simultaneous requests. Two requests for the same visitor and article could arrive before either had finished updating the database. A check in Python followed by an increment would leave a gap between the two operations.

PostgreSQL already had the primitives I needed to close that gap.

## Define what counts as an event

The first decision was the identity of a counted click. In this implementation, it consists of the UTC calendar day, article ID and visitor identifier. The database migration enforces this with a composite unique constraint on the visitor table:

<pre style="background:#20242c;color:#f8f8f2"><code class="language-sql"><span style="color: #66D9EF">UNIQUE</span><span style="color: #F8F8F2"> (</span><span style="color: #66D9EF">day</span><span style="color: #F8F8F2">, article_id, visitor_hash)</span></code></pre>

All three columns are non-null. A separate daily counter table has a unique constraint on `(day, article_id)`. The article itself holds the running total.

The visitor identifier may come from a session or an IP-based fallback; it is not a verified person. The metric therefore counts distinct visitor identifiers per article per UTC day. A visitor who returns tomorrow can contribute another count.

## Let the insert decide whether to count

The query inserts the event identity and uses `ON CONFLICT DO NOTHING` to skip an existing key. `RETURNING 1` produces a row only when the insert succeeds. Both counter updates depend on that returned row.

Here is the query from the backend, reformatted for readability. The named parameters use SQLAlchemy bind syntax.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-sql"><span style="color: #66D9EF">WITH</span><span style="color: #F8F8F2"> new_click </span><span style="color: #66D9EF">AS</span><span style="color: #F8F8F2"> (</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">INSERT</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">INTO</span><span style="color: #F8F8F2"> article_click_visitors</span>
<span style="color: #F8F8F2">        (</span><span style="color: #66D9EF">day</span><span style="color: #F8F8F2">, article_id, visitor_hash)</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">VALUES</span><span style="color: #F8F8F2"> (:day, :article_id, :v_hash)</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">ON</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">CONFLICT</span><span style="color: #F8F8F2"> (</span><span style="color: #66D9EF">day</span><span style="color: #F8F8F2">, article_id, visitor_hash)</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">DO</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">NOTHING</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">RETURNING</span><span style="color: #F8F8F2"> </span><span style="color: #AE81FF">1</span>
<span style="color: #F8F8F2">),</span>
<span style="color: #F8F8F2">increment_daily </span><span style="color: #66D9EF">AS</span><span style="color: #F8F8F2"> (</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">INSERT</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">INTO</span><span style="color: #F8F8F2"> article_click_counts</span>
<span style="color: #F8F8F2">        (</span><span style="color: #66D9EF">day</span><span style="color: #F8F8F2">, article_id, clicks)</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">SELECT</span><span style="color: #F8F8F2"> :day, :article_id, </span><span style="color: #AE81FF">1</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">WHERE</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">EXISTS</span><span style="color: #F8F8F2"> (</span><span style="color: #66D9EF">SELECT</span><span style="color: #F8F8F2"> </span><span style="color: #AE81FF">1</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">FROM</span><span style="color: #F8F8F2"> new_click)</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">ON</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">CONFLICT</span><span style="color: #F8F8F2"> (</span><span style="color: #66D9EF">day</span><span style="color: #F8F8F2">, article_id) </span><span style="color: #66D9EF">DO</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">UPDATE</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">SET</span><span style="color: #F8F8F2"> clicks </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> article_click_counts</span><span style="color: #AE81FF">.</span><span style="color: #F8F8F2">clicks </span><span style="color: #FF4689">+</span><span style="color: #F8F8F2"> </span><span style="color: #AE81FF">1</span>
<span style="color: #F8F8F2">    </span><span style="color: #66D9EF">RETURNING</span><span style="color: #F8F8F2"> </span><span style="color: #AE81FF">1</span>
<span style="color: #F8F8F2">)</span>
<span style="color: #66D9EF">UPDATE</span><span style="color: #F8F8F2"> articles</span>
<span style="color: #66D9EF">SET</span><span style="color: #F8F8F2"> total_clicks </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> total_clicks </span><span style="color: #FF4689">+</span><span style="color: #F8F8F2"> </span><span style="color: #AE81FF">1</span>
<span style="color: #66D9EF">WHERE</span><span style="color: #F8F8F2"> id </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> :article_id</span>
<span style="color: #F8F8F2">  </span><span style="color: #66D9EF">AND</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">EXISTS</span><span style="color: #F8F8F2"> (</span><span style="color: #66D9EF">SELECT</span><span style="color: #F8F8F2"> </span><span style="color: #AE81FF">1</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">FROM</span><span style="color: #F8F8F2"> new_click);</span></code></pre>

The first common table expression (CTE), `new_click`, attempts to register the event. The second, `increment_daily`, creates the daily counter if needed or increments the existing value. The final `UPDATE` increments the article's lifetime counter.

PostgreSQL executes data-modifying CTEs once, even when their output is not consumed by the final query. Both counter operations use the output of `new_click`; neither needs to read the newly inserted identity from the underlying table. The writes affect separate tables, and their execution order relative to each other does not matter.

<figure class="article-diagram">
<img src="../../assets/diagrams/article13-atomic-click-flow.svg" alt="Two requests with the same event identity compete at a unique constraint. The successful insert returns a row and increments both counters; the conflicting insert returns no row and increments neither." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 2. Concurrent requests with the same event identity. The example assumes request A wins and commits.</figcaption>
</figure>

## What happens under concurrency?

At PostgreSQL's default Read Committed isolation level, two concurrent inserts of the same unique key cannot both succeed. A competing insert may wait for the first transaction to finish. If the first commits, the conflicting `DO NOTHING` insert returns no row. If it rolls back, the other request may insert the key instead.

Different visitors clicking the same article can both be counted. The counter expressions add one to the database's current value while updating the row, rather than writing a value calculated from an earlier application read. This avoids the usual lost-update race for a read-modify-write counter.

The Python helper executes the statement and flushes its SQLAlchemy session. The calling endpoint commits on success and rolls back on an exception. If the transaction fails, the event registration and counter updates roll back together. The insert alone is not proof of a durable count.

## A small example

Suppose article 42 starts with no recorded clicks and each request below commits successfully. All identifiers and counts in this table are illustrative.

| UTC day | Visitor | Daily count for that day | Lifetime count |
|---|---|---:|---:|
| Dec 12 | A | 1 | 1 |
| Dec 12 | A | 1 | 1 |
| Dec 12 | B | 2 | 2 |
| Dec 13 | A | 1 | 3 |

The second request contributes nothing because its key already exists. The fourth request has a different day, so it counts again. The lifetime total is the sum of counted daily events, not the number of distinct people who have ever visited the article.

## Where the guarantee ends

This pattern provides at most one committed increment per retained event identity, assuming the counters start in a consistent state and all writers follow the same rules. A successful transaction for a new identity produces one increment in each counter. It does not guarantee that every real-world click reaches the database.

The date is assigned when the helper processes the request, so a retry across midnight can be counted on a different day. Visitor identifiers can change or be shared. The endpoint also applies bot and rate-limit checks, and redirects even if analytics recording fails. These are separate decisions from database deduplication.

The identity table grows with the number of distinct daily events. Removing old keys while accepting replays for those dates would weaken deduplication. Popular articles can also become hot rows because each accepted event updates the same lifetime counter. Those costs matter if the traffic grows, but I would measure them before introducing more infrastructure.

For this use case, the unique constraint gives the application a clear definition of a counted event. Keeping registration and both counter updates in one transaction makes that definition enforceable even when requests overlap.

*Implementation note: Based on the click-tracking query in `app/utils/click_analytics.py`, the corresponding Alembic migration `aa6b2e9003cb`, and the article redirect endpoint. No new concurrency benchmarks or production incident claims are made.*

Further reading: [PostgreSQL INSERT](https://www.postgresql.org/docs/current/sql-insert.html), [data-modifying statements in WITH](https://www.postgresql.org/docs/current/queries-with.html#QUERIES-WITH-MODIFYING), and [transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html).
