---
title: "The Transaction Boundary Problem in AI Pipelines"
slug: the-transaction-boundary-problem-in-ai-pipelines
description: "How to keep database transactions short without writing stale model predictions."
deck: "Running inference outside a database transaction frees the row lock sooner. A separate write then needs to check whether the input is still current."
date: 2026-12-10
type: Technical Note
minutes: 5
tags: [PostgreSQL, Python, Concurrency, ML Infrastructure]
cta_title: "Building a dependable AI or data pipeline?"
cta_body: "I work on Python backend systems and ML pipelines with an emphasis on data correctness, reliability, and practical engineering tradeoffs."
cta_subject: "Backend and ML Infrastructure Project"
---

# The Transaction Boundary Problem in AI Pipelines

While building the named-entity recognition (NER) pipeline for [Axon Review](https://axonreview.com), I had to decide where the database transaction should end.

The job reads an article from PostgreSQL, runs GLiNER, normalizes the extracted entities, and saves the results. Model inference can be slow, and normalization may involve external requests. Holding a database lock throughout that work makes the duration of the lock depend on operations outside the database.

## Holding the lock during inference

One approach is to lock the article, run inference, and save the result in the same transaction. Here is a simplified SQLAlchemy example. The helper functions stand in for text preparation and persistence.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #66D9EF">with</span> <span style="color: #F8F8F2">engine</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">begin()</span> <span style="color: #66D9EF">as</span> <span style="color: #F8F8F2">conn:</span>
    <span style="color: #F8F8F2">article</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">conn</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">execute(text(</span><span style="color: #E6DB74">&quot;&quot;&quot;</span>
<span style="color: #E6DB74">        SELECT title, description</span>
<span style="color: #E6DB74">        FROM articles WHERE id = :id FOR UPDATE</span>
<span style="color: #E6DB74">    &quot;&quot;&quot;</span><span style="color: #F8F8F2">),</span> <span style="color: #F8F8F2">{</span><span style="color: #E6DB74">&quot;id&quot;</span><span style="color: #F8F8F2">:</span> <span style="color: #F8F8F2">article_id})</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">mappings()</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">one()</span>

    <span style="color: #959077"># The row stays locked during inference.</span>
    <span style="color: #F8F8F2">entities</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">model</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">predict_entities(article_text(article),</span> <span style="color: #F8F8F2">labels)</span>
    <span style="color: #F8F8F2">save_entities(conn,</span> <span style="color: #F8F8F2">article_id,</span> <span style="color: #F8F8F2">entities)</span></code></pre>

On a successful exit from `engine.begin()`, SQLAlchemy commits the transaction and PostgreSQL releases the row lock. If an exception escapes the block, the transaction rolls back. Until then, another transaction attempting to update or acquire a conflicting lock on the same row may have to wait. Ordinary non-locking reads can generally continue under PostgreSQL's multiversion concurrency control (MVCC).

If inference takes longer than expected, the lock remains held. A slow external normalization request can have the same effect. The database may be working normally while competing jobs wait for computation elsewhere.

## Separate computation from persistence

In our historical NER processor, the first transaction loaded the article with `SELECT ... FOR UPDATE` and checked whether it had already been processed. We copied the input text and released the lock before running GLiNER, recovering casing, and normalizing entities. A separate transaction saved the results.

<figure class="article-diagram">
<img src="../../assets/diagrams/article12-transaction-boundaries.svg" alt="A single transaction holds a row lock through inference; a split transaction releases the initial lock before inference and acquires a write lock later." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 1. Comparing transaction boundaries. Durations are illustrative; no latency measurements are shown.</figcaption>
</figure>

The following sketch captures the historical structure. The helpers abbreviate the actual queries, source-context normalization, and serialization.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #66D9EF">def</span><span style="color: #F8F8F2"> </span><span style="color: #A6E22E">process_article</span><span style="color: #F8F8F2">(engine,</span> <span style="color: #F8F8F2">article_id,</span> <span style="color: #F8F8F2">model,</span> <span style="color: #F8F8F2">labels):</span>
    <span style="color: #66D9EF">with</span> <span style="color: #F8F8F2">engine</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">begin()</span> <span style="color: #66D9EF">as</span> <span style="color: #F8F8F2">conn:</span>
        <span style="color: #F8F8F2">article</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">load_for_update(conn,</span> <span style="color: #F8F8F2">article_id)</span>
        <span style="color: #66D9EF">if</span> <span style="color: #F8F8F2">article</span> <span style="color: #FF4689">is</span> <span style="color: #66D9EF">None</span> <span style="color: #FF4689">or</span> <span style="color: #F8F8F2">article[</span><span style="color: #E6DB74">&quot;ner_processed_at&quot;</span><span style="color: #F8F8F2">]</span> <span style="color: #FF4689">is</span> <span style="color: #FF4689">not</span> <span style="color: #66D9EF">None</span><span style="color: #F8F8F2">:</span>
            <span style="color: #66D9EF">return</span> <span style="color: #AE81FF">0</span>
        <span style="color: #F8F8F2">input_text</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">article_text(article)</span>

    <span style="color: #959077"># The first transaction has ended.</span>
    <span style="color: #F8F8F2">entities</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">model</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">predict_entities(input_text,</span> <span style="color: #F8F8F2">labels)</span>
    <span style="color: #F8F8F2">entities</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">normalize(entities)</span>

    <span style="color: #959077"># Historical write: no input revision check.</span>
    <span style="color: #66D9EF">with</span> <span style="color: #F8F8F2">engine</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">begin()</span> <span style="color: #66D9EF">as</span> <span style="color: #F8F8F2">conn:</span>
        <span style="color: #F8F8F2">save_entities(conn,</span> <span style="color: #F8F8F2">article_id,</span> <span style="color: #F8F8F2">entities)</span>
    <span style="color: #66D9EF">return</span> <span style="color: #AE81FF">1</span></code></pre>

This keeps the original lock and database connection out of the inference path. It can reduce contention and connection occupancy, but the initial lock provides no reservation once its transaction ends.

## The race that remains

Suppose Worker A reads an unprocessed article, releases its lock, and starts inference. Worker B can then read the same article and see that it is still unprocessed. Both workers may spend time computing the same result.

There is a more serious possibility: the article changes while Worker A is running. A subsequent write could attach entities extracted from an earlier version of the text. It could also overwrite a result that another worker has already saved.

Our historical processor's final update matched only the article ID. The earlier processing check offered no protection against these later changes. I identified this as a possible race when reviewing the code; I have not established that it occurred in production.

Checking the processing timestamp again at write time would help prevent two workers from publishing results for the same unprocessed row. It would still leave open the question of whether the input changed.

## Make persistence conditional

A possible solution is optimistic concurrency control. The worker reads the input and its revision together, runs inference outside the transaction, and saves the result only if that revision is still current.

Imagine adding a non-null `input_revision` column. Any change to an inference-relevant input must increment the revision and invalidate the old result, including resetting `ner_processed_at`, in the same transaction. Changes to the model or processing policy also need an invalidation or versioning strategy. The worker retains the revision it observed at the initial read.

The final write can then use a conditional SQL statement. The named parameters below use SQLAlchemy's bind syntax; the two entity fields are derived from the same inference result.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-sql"><span style="color: #66D9EF">UPDATE</span><span style="color: #F8F8F2"> articles</span>
<span style="color: #66D9EF">SET</span><span style="color: #F8F8F2"> named_entities </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> :entity_names,</span>
<span style="color: #F8F8F2">    named_entities_typed </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">CAST</span><span style="color: #F8F8F2">(:entities </span><span style="color: #66D9EF">AS</span><span style="color: #F8F8F2"> jsonb),</span>
<span style="color: #F8F8F2">    ner_processed_at </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> NOW(),</span>
<span style="color: #F8F8F2">    updated_at </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> NOW()</span>
<span style="color: #66D9EF">WHERE</span><span style="color: #F8F8F2"> id </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> :id</span>
<span style="color: #F8F8F2">  </span><span style="color: #66D9EF">AND</span><span style="color: #F8F8F2"> input_revision </span><span style="color: #FF4689">=</span><span style="color: #F8F8F2"> :observed_revision</span>
<span style="color: #F8F8F2">  </span><span style="color: #66D9EF">AND</span><span style="color: #F8F8F2"> ner_processed_at </span><span style="color: #66D9EF">IS</span><span style="color: #F8F8F2"> </span><span style="color: #66D9EF">NULL</span>
<span style="color: #F8F8F2">RETURNING id;</span></code></pre>

At PostgreSQL's default Read Committed isolation level, an update encountering a concurrent update to the same row waits if necessary and rechecks its predicate against the updated row. If the revision no longer matches, or processing is already complete, `RETURNING id` yields no row. The application should treat that as a rejected write. A returned ID indicates a matched update, but the transaction must still commit successfully before the worker reports success.

<figure class="article-diagram">
<img src="../../assets/diagrams/article12-guarded-persistence.svg" alt="Worker A reads revision 7, another transaction commits revision 8 during inference, and Worker A's conditional update rejects the stale result. A matching revision and unprocessed row would permit the write." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 2. A proposed revision guard rejects a result computed from an older input.</figcaption>
</figure>

This is a proposed improvement, not a description of the existing schema. It relies on every relevant writer honoring the revision and invalidation rules. It also permits duplicate inference: two workers can still compute the same result even though only one can publish it for a given revision. If that waste becomes expensive, a durable job claim or lease may be worth adding, along with ownership checks and crash recovery.

## Choosing the transaction boundary

I prefer to keep expensive computation outside database transactions when the workflow permits it. Before saving a derived result, I want to know whether the input and processing assumptions still hold. Some workflows need stronger coordination; the choice depends on what concurrent operations are allowed to change.

A short transaction is useful only if the final write preserves the application's correctness requirements.

*Implementation note: Based on the historical, currently inactive NER subsystem in `app/ner_processor.py`. The examples are abbreviated, and the revision guard is a proposed improvement. No new performance measurements or observed race incidents are claimed.*

Further reading: [PostgreSQL explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html) and [transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html).
