---
title: "The Hidden Economics of AI Agents"
slug: the-hidden-economics-of-ai-agents
description: "When is a six-cent model call more expensive than an eight-cent one?"
deck: "My briefing generator gives a model up to three chances to produce a usable draft. What does that third attempt buy me?"
date: 2026-12-27
type: Technical Note
minutes: 5
tags: [AI Agents, Python, ML Infrastructure, Cost Analysis]
social_image: /assets/social-preview/the-hidden-economics-of-ai-agents.png
cta_title: "Where does your AI workflow spend its time and money?"
cta_body: "I help teams trace failed runs and measure what it costs to get a usable result."
cta_subject: "AI workflow cost review"
---

# The Hidden Economics of AI Agents

There's a line in my Python briefing generator that reads `validation_attempts = 3`. It gives the model a chance to correct a bad draft. Looking at it again, I had a question about the number three.

If the first two drafts fail the same check, how much am I willing to spend on a third?

I can read the retry policy straight out of the code. To put a price on it, I need to know how often that last attempt actually helps. I worked through a hypothetical batch of 100 briefings to see which numbers I'd need to collect.

<figure class="article-diagram">
<img src="../../assets/social-preview/the-hidden-economics-of-ai-agents.png" alt="Illustrative costs. Policy A costs 6 cents per call and 8.48 cents per accepted draft. Policy B costs 8 cents per call and 8.33 cents per accepted draft." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 1. The ranking reverses when I include the calls that produced rejected drafts. Both policies use invented prices and outcomes.</figcaption>
</figure>

## Two reasons the model gets called again

The briefing generator has two loops. If the generation function raises an exception, the inner loop tries once more. If it returns a draft and the validator rejects it, the outer loop can send the error back to the model with a request for a revision.

Here's the validation path for one model, shortened to show where the feedback goes. The generation function handles its own exception retry.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #66D9EF">def</span><span style="color: #F8F8F2"> </span><span style="color: #A6E22E">try_model</span><span style="color: #F8F8F2">(payload,</span> <span style="color: #F8F8F2">model):</span>
    <span style="color: #F8F8F2">feedback</span> <span style="color: #FF4689">=</span> <span style="color: #66D9EF">None</span>
    <span style="color: #66D9EF">for</span> <span style="color: #F8F8F2">_</span> <span style="color: #FF4689">in</span> <span style="color: #A6E22E">range</span><span style="color: #F8F8F2">(</span><span style="color: #AE81FF">3</span><span style="color: #F8F8F2">):</span>
        <span style="color: #F8F8F2">draft</span> <span style="color: #FF4689">=</span> <span style="color: #F8F8F2">generate_daily_insights(</span>
            <span style="color: #F8F8F2">payload,</span>
            <span style="color: #F8F8F2">model</span><span style="color: #FF4689">=</span><span style="color: #F8F8F2">model,</span>
            <span style="color: #F8F8F2">validation_feedback</span><span style="color: #FF4689">=</span><span style="color: #F8F8F2">feedback,</span>
        <span style="color: #F8F8F2">)</span>
        <span style="color: #66D9EF">try</span><span style="color: #F8F8F2">:</span>
            <span style="color: #66D9EF">return</span> <span style="color: #F8F8F2">validate_daily_insights(draft,</span> <span style="color: #F8F8F2">payload)</span>
        <span style="color: #66D9EF">except</span> <span style="color: #A6E22E">ValueError</span> <span style="color: #66D9EF">as</span> <span style="color: #F8F8F2">error:</span>
            <span style="color: #F8F8F2">feedback</span> <span style="color: #FF4689">=</span> <span style="color: #A6E22E">str</span><span style="color: #F8F8F2">(error)</span>
    <span style="color: #66D9EF">return</span> <span style="color: #66D9EF">None</span></code></pre>

If both generation attempts raise exceptions, the workflow moves on to the next configured model. It does the same after three rejected drafts. Each fallback model starts its own validation counter at one. A log entry that says “attempt 1” could belong to the fourth draft of the same briefing.

This is a bounded Python workflow. An agent that can choose when to call a drafting tool adds another decision. If it calls the tool again, the internal retry allowance starts over. I'd give the original assignment a single ID and carry it through every tool call.

## A batch of 100 briefings

For this example, a task succeeds when one draft passes the same automated checks by the cutoff. Each assignment can count once. In [my previous article](../why-ai-agents-need-postconditions/), I looked at how much more evidence I'd need to claim that a reader could see the published edition.

To isolate the cost of validation, suppose every call returns a draft. No calls time out and neither policy switches models. Policy A pays six cents per call. Of the first 100 drafts, 80 pass. The other 20 go back for a second attempt. Ten more pass. Of the ten that get a third try, two make it through.

<div class="comparison-table-wrap">
<table class="comparison-table">
<thead><tr><th scope="col">Policy A</th><th scope="col">Calls</th><th scope="col">New passes</th><th scope="col">Spend</th></tr></thead>
<tbody>
<tr><td>First draft</td><td>100</td><td>80</td><td>$6.00</td></tr>
<tr><td>Second draft</td><td>20</td><td>10</td><td>$1.20</td></tr>
<tr><td>Third draft</td><td>10</td><td>2</td><td>$0.60</td></tr>
<tr><td><strong>Total</strong></td><td>130</td><td>92</td><td>$7.80</td></tr>
</tbody>
</table>
</div>

Eight assignments failed all three rounds. They account for 24 of the 130 calls, or $1.44 of the $7.80. If I pulled charges only for assignments that passed, I’d report $6.36 divided by 92, or **6.91 cents per accepted draft**. I’d have left almost a fifth of the bill out of the calculation.

**Cost per accepted draft = total generation spend across the batch ÷ distinct assignments that passed.**

For Policy A, that's $7.80 divided by 92, or about **8.48 cents**.

Suppose Policy B gets one eight-cent call per assignment and 96 drafts pass. It costs $8.00 for the batch, or **8.33 cents per accepted draft**. I'd spend 20 cents more overall and get four more usable drafts.

Those numbers are close. Change just two of B's passes to failures and its cost rises to 8.51 cents per accepted draft. I'd want to run both policies on the same source material and review the outputs before making a decision on a margin that small.

## Would I keep the third attempt?

The last ten calls cost 60 cents and rescued two assignments. Each additional accepted draft cost **30 cents** at that stage. That's the number I'd use to decide whether to keep the third attempt.

<figure class="article-diagram">
<img src="../../assets/diagrams/article16-retry-cost.svg" alt="Each round's spend divided by its new passes is 7.5 cents for round one, 12 cents for round two and 30 cents for round three." />
<figcaption style="margin-top:8px;font-size:.84em;color:#65635e;line-height:1.5">Figure 2. Each bar divides one round’s spend by the extra drafts it recovered. Only the assignments that failed earlier checks reach the next round.</figcaption>
</figure>

The rise in the chart has a selection effect. The easy assignments have already left the queue. I can't conclude from these numbers that the model gets worse with each call.

My validator raises a `ValueError` for both a title with the wrong capitalization and a headline quoting a dollar amount the sources don’t support. Today both errors go through the same retry loop. Before changing the limit, I’d look at which errors the third attempt actually fixes. I’d try a local formatting rule for capitalization and check the source for the dollar amount before paying for another draft.

## What I'd log

I’d keep the assignment ID stable across retries and fallbacks, then give each outbound call its own ID. For each call I’d log the model, attempt number and charge. If the same billing event arrives twice, I’d count its provider event ID once. Two separately billed calls for the same assignment both count.

The inputs below cover the same batch. `charges` contains one reconciled `Decimal` amount per charge in a single currency, including spend on failed assignments. `outcomes` holds one final status per assignment ID.

<pre style="background:#20242c;color:#f8f8f2"><code class="language-python"><span style="color: #FF4689">from</span><span style="color: #F8F8F2"> decimal </span><span style="color: #FF4689">import</span> <span style="color: #F8F8F2">Decimal</span>

<span style="color: #66D9EF">def</span><span style="color: #F8F8F2"> </span><span style="color: #A6E22E">cost_per_pass</span><span style="color: #F8F8F2">(charges,</span> <span style="color: #F8F8F2">outcomes):</span>
    <span style="color: #F8F8F2">total</span> <span style="color: #FF4689">=</span> <span style="color: #A6E22E">sum</span><span style="color: #F8F8F2">(charges,</span> <span style="color: #F8F8F2">Decimal(</span><span style="color: #E6DB74">"0"</span><span style="color: #F8F8F2">))</span>
    <span style="color: #F8F8F2">passed</span> <span style="color: #FF4689">=</span> <span style="color: #A6E22E">sum</span><span style="color: #F8F8F2">(state</span> <span style="color: #FF4689">==</span> <span style="color: #E6DB74">"accepted"</span>
                 <span style="color: #66D9EF">for</span> <span style="color: #F8F8F2">state</span> <span style="color: #FF4689">in</span> <span style="color: #F8F8F2">outcomes</span><span style="color: #FF4689">.</span><span style="color: #F8F8F2">values())</span>
    <span style="color: #66D9EF">return</span> <span style="color: #F8F8F2">total</span> <span style="color: #FF4689">/</span> <span style="color: #F8F8F2">passed</span> <span style="color: #66D9EF">if</span> <span style="color: #F8F8F2">passed</span> <span style="color: #66D9EF">else</span> <span style="color: #66D9EF">None</span></code></pre>

If nothing passes, the unit cost is undefined. I’d still report how much I spent and the zero passes.

A worker can time out while the provider finishes the call. Until I can reconcile that request against usage records, I’d show the known spend and the number of unresolved calls. I’d wait to run the calculation above. Quietly dropping an unknown charge has the same effect on the total as pricing it at zero.

## What eight cents leaves out

The example isolates generation. If a reviewer spends a minute correcting each accepted draft at an assumed $30 an hour, that adds 50 cents per draft. Even one extra second of review costs about 0.83 cents, several times the gap between A and B.

A flat subscription raises a different question. If I already pay for it and another run fits within the plan, that run might add nothing to this month's invoice. To decide whether to renew, I'd allocate the share of the subscription used by this workflow across the results it delivered. Those two calculations answer different questions.

For my briefing generator, the first report I'd want is a list of the drafts that passed on the third attempt, grouped by the reason the second one failed. If the same missing source keeps showing up, I know where to spend the next hour of engineering time.
